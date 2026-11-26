# Deployment Information — CP6

## Trạng thái

**Đã deploy agent và Redis thành công trên Railway**, kiểm tra URL public đủ
**200 / 200 / 401 / 200** ngày 26/11/2026. Đã bổ sung đủ ba ảnh chụp thực tế do học viên cung cấp; CP6 đã đủ hồ sơ và bằng chứng theo checkpoint.

Nền tảng chính đã chọn: **Railway**. Source deploy: `06-lab-complete/`.
CP5 đã đạt `PASS 12/12` local; xem [output gốc](06-lab-complete/verification/cp5-production-ready.txt).

## Public URL

https://agent-production-cb2de33a.up.railway.app

- [Dashboard project](https://railway.com/project/0491c1c0-350e-4397-82b1-a1bf7b7707c8)
- Project: `day14-production-agent` — environment `production`.
- Agent deployment: `23ae9616-87e9-4e0f-a372-e1d6b79ec5bc`.
- Agent và Redis dùng trial của tài khoản, không đăng ký gói trả phí trong phiên.

## Cấu hình dịch vụ

Agent FastAPI và Redis chạy trong cùng project/environment. Agent dùng
`06-lab-complete/Dockerfile`, cấu hình `railway.toml`, lắng nghe `0.0.0.0:$PORT`.
Redis lưu rate limit và chi phí, dùng kết nối nội bộ.

| Biến | Cấu hình trên Railway | Trạng thái cloud |
| --- | --- | --- |
| `AGENT_API_KEY` | Secret ngẫu nhiên riêng, không ghi vào repo | Đã đặt |
| `REDIS_URL` | Reference tới `REDIS_URL` của Redis service trong project | Đã đặt |
| `ENVIRONMENT` | `production` | Đã đặt |
| `RATE_LIMIT_PER_MINUTE` | `10` | Đã đặt |
| `DAILY_BUDGET_USD` | `1.0` | Đã đặt |
| `PORT` | Railway cấp `8080`; domain target port `8080` | Đã xác minh |

## Triển khai đã thực hiện

1. Đăng nhập Railway CLI 5.75.0, tạo project `day14-production-agent`.
2. Tạo Redis service (template Railway, volume `/data`) và service `agent`.
3. Đặt `AGENT_API_KEY` qua stdin; đặt `REDIS_URL=${{Redis.REDIS_URL}}` cùng các biến production.
4. Chạy từ `06-lab-complete/`: `railway up . --path-as-root --service agent --detach --json`.
5. Tạo domain; log Uvicorn xác nhận lắng nghe cổng `8080` do Railway cấp, cấu hình domain target port cùng `8080`.
6. Kiểm tra public HTTP bằng `tests/check_public_deployment.py`, exit code **0**.

Bằng chứng máy đọc được:

- [Kết quả HTTP](06-lab-complete/verification/cp6-public-http.json)
- [Trạng thái Railway](06-lab-complete/verification/cp6-railway-deployment.json)

API key được giữ trong `06-lab-complete/.env.cp6` local (mode 600, Git ignore),
không ghi vào bài nộp. CLI tạm nằm tại `/tmp/day14-cp6-cli/node_modules/.bin/railway`.
Source upload trực tiếp từ máy; service chưa cấu hình GitHub auto-deploy.

## Test commands

Đặt `BASE` thành URL HTTPS thực. Nhập API key qua prompt ẩn, không dán key vào
file nộp hoặc bật shell tracing (`set -x`):

```bash
export BASE='https://agent-production-cb2de33a.up.railway.app'
read -rs -p 'Agent API key: ' AGENT_API_KEY
echo
export AGENT_API_KEY

curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' -d '{"question":"Hello"}'
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" \
  -d '{"question":"Hello"}'
```

Kết quả đo thực tế lúc **17:34:06 (GMT+7), 26/11/2026**:

| Kiểm tra | HTTP thực tế | Kết quả |
| --- | ---: | --- |
| `GET /health` | 200 | PASS |
| `GET /ready` | 200 | PASS |
| `POST /ask` thiếu key | 401 | PASS |
| `POST /ask` đúng key | 200 | PASS |

Script tự kiểm tương đương, từ `06-lab-complete/`:

```bash
../.venv/bin/python tests/check_public_deployment.py \
  --out verification/cp6-public-http.json
```

Script chỉ ghi URL, thời gian và mã HTTP thực, không lưu API key hoặc response
body. Exit code 0 khi đủ bốn kết quả đúng, 1 nếu có bước fail.

## Screenshots

- [dashboard.png](screenshots/dashboard.png): project và cả agent/Redis Online.
- [running.png](screenshots/running.png): deployment agent Active, Redis Online và log `/health` trả 200.
- [test.png](screenshots/test.png): bốn kiểm tra HTTP đều PASS, không lộ API key.

Ảnh do học viên chụp và cung cấp ngày 26/11/2026, được lưu nguyên bản. Log 404 tại `/`, `/favicon.ico` và 405 khi dùng GET `/ask` không ảnh hưởng kết quả POST `/ask` đã kiểm chứng.

## Render dự phòng

Nếu chuyển sang Render, dùng Blueprint path `06-lab-complete/render.yaml`.
File đã đặt `rootDir: 06-lab-complete`, khai báo web + Key Value cùng Singapore,
plan `free`, `REDIS_URL` lấy qua service reference và API key tự sinh. Redis chặn
kết nối public bằng `ipAllowList: []`. Cần push code lên GitHub trước khi tạo Blueprint.

## Tài liệu tham khảo

- [Railway CLI deploy](https://docs.railway.com/cli/deploying)
- [Railway Redis](https://docs.railway.com/databases/redis)
- [Render Blueprint reference](https://render.com/docs/blueprint-spec)
- So sánh cấu hình và bài Cloud Run: [MISSION_ANSWERS.md](MISSION_ANSWERS.md).
