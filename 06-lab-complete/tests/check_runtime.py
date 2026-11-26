import concurrent.futures
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

base = Path(__file__).resolve().parents[1]
os.chdir(base)
name = 'cp5-extra-' + secrets.token_hex(4)
key = secrets.token_hex(24)
def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]
port, redis_port = free_port(), free_port()
proc = None

def call(path, data=None, api_key=key):
    headers = {'Content-Type': 'application/json'}
    if api_key is not None:
        headers['X-API-Key'] = api_key
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}',
        data=json.dumps(data).encode() if data is not None else None, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, response.read().decode(), response.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(), exc.headers

try:
    subprocess.run(['docker', 'run', '-d', '--rm', '--name', name,
        '-p', f'127.0.0.1:{redis_port}:6379', 'redis:7-alpine'], check=True, capture_output=True)
    import redis
    client = redis.Redis(host='127.0.0.1', port=redis_port)
    for _ in range(100):
        try:
            if client.ping():
                break
        except redis.RedisError:
            time.sleep(.1)
    env = {**os.environ, 'AGENT_API_KEY': key, 'REDIS_URL': f'redis://127.0.0.1:{redis_port}/0',
        'RATE_LIMIT_PER_MINUTE': '5', 'DAILY_BUDGET_USD': '1000', 'ENVIRONMENT': 'staging',
        'PYTHONDONTWRITEBYTECODE': '1'}
    with open(os.devnull, 'w') as log:
        proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host',
            '127.0.0.1', '--port', str(port), '--workers', '2'], env=env, stdout=log, stderr=log)
        for _ in range(100):
            try:
                if call('/ready')[0] == 200:
                    break
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(.1)
        assert call('/ready')[0] == 200
        for data in ({}, {'question': ''}, {'question': 'x' * 2001}, {'question': []}):
            status, body, _ = call('/ask', data)
            assert status == 422 and 'Traceback' not in body, (status, body)
        assert call('/ask', {'question': 'Hello'}, None)[0] == 401
        assert call('/ask', {'question': 'Hello'}, 'incorrect')[0] == 401
        print('PASS: 4 invalid inputs -> 422; missing/wrong API key -> 401')
        with concurrent.futures.ThreadPoolExecutor(max_workers=40) as pool:
            replies = list(pool.map(lambda _: call('/ask', {'question': 'Hello'}), range(40)))
        codes = [reply[0] for reply in replies]
        assert codes.count(200) == 5 and codes.count(429) == 35, codes
        assert all(int(headers['Retry-After']) > 0 for status, _, headers in replies if status == 429)
        print('PASS: 40 concurrent requests, 2 workers -> exactly 5 HTTP 200 + 35 HTTP 429; Retry-After present')
        subprocess.run(['docker', 'stop', name], check=True, capture_output=True)
        assert call('/health')[0] == 200
        assert call('/ready')[0] == 503
        assert call('/ask', {'question': 'Hello'})[0] == 503
        print('PASS: Redis down -> /health 200, /ready 503, authenticated /ask 503')
finally:
    if proc is not None:
        proc.terminate()
        proc.wait(timeout=15)
    subprocess.run(['docker', 'rm', '-f', name], capture_output=True)
