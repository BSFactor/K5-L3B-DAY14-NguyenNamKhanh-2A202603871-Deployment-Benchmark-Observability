"""CP6: kiểm tra 4 mã HTTP; chỉ ghi bằng chứng thật, không ghi API key.

Chạy từ 06-lab-complete/ với BASE và AGENT_API_KEY đã đặt trong environment:
    ../.venv/bin/python tests/check_public_deployment.py --out verification/cp6-public-http.json
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Không chuyển API key sang host khác nếu URL bị redirect.
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default=os.getenv('BASE', ''))
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    base = args.url.rstrip('/')
    parsed = urllib.parse.urlsplit(base)
    if (not parsed.hostname or parsed.username or parsed.password or parsed.query
            or parsed.fragment or parsed.path not in ('', '/')
            or parsed.scheme not in ('http', 'https')):
        parser.error('BASE phải là origin của agent, không có credentials/query/path.')
    if parsed.scheme != 'https' and parsed.hostname not in ('localhost', '127.0.0.1', '::1'):
        parser.error('URL public phải dùng HTTPS.')
    key = os.getenv('AGENT_API_KEY', '')
    if not key:
        parser.error('Cần đặt AGENT_API_KEY trong environment; không truyền key qua tham số.')

    opener = urllib.request.build_opener(NoRedirect())
    checks = [
        ('health', 'GET', '/health', False, 200),
        ('ready', 'GET', '/ready', False, 200),
        ('ask_without_key', 'POST', '/ask', False, 401),
        ('ask_with_key', 'POST', '/ask', True, 200),
    ]
    results = []
    for name, method, path, authenticated, expected in checks:
        headers = {'Content-Type': 'application/json'}
        if authenticated:
            headers['X-API-Key'] = key
        request = urllib.request.Request(
            base + path, method=method, headers=headers,
            data=json.dumps({'question': 'Hello'}).encode() if method == 'POST' else None,
        )
        try:
            with opener.open(request, timeout=90) as response:
                status = response.status
        except urllib.error.HTTPError as exc:
            status = exc.code
            exc.close()
        except (urllib.error.URLError, TimeoutError, OSError):
            status = 0
        passed = status == expected
        results.append({'name': name, 'method': method, 'path': path,
                        'expected': expected, 'actual': status, 'passed': passed})
        print(f'{name}: HTTP {status} (expected {expected}) -> {"PASS" if passed else "FAIL"}')

    report = {'checked_at': datetime.now(timezone.utc).isoformat(),
              'base_url': base, 'passed': all(row['passed'] for row in results),
              'checks': results}
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
