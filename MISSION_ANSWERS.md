# MISSION ANSWERS — Day 14 (Lớp K5)

## Part 1 — Localhost vs Production (CP1)

### 1. Ít nhất 5 anti-pattern trong `01-localhost-vs-production/develop/app.py`

1. **Hardcode API key & database URL trong code** (`develop/app.py` dòng 17–18):
   ```python
   OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"
   DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"
   ```
   *Rủi ro:* Push lên GitHub là lộ secret ngay lập tức, không thể xoay vòng key theo môi trường.
2. **Không có config management, hardcode `DEBUG = True`** (`develop/app.py` dòng 21–22):
   ```python
   DEBUG = True
   MAX_TOKENS = 500
   ```
   *Rủi ro:* Không tách biệt cấu hình dev/staging/prod qua biến môi trường.
3. **Dùng `print()` và log thẳng secret ra stdout** (`develop/app.py` dòng 33–34):
   ```python
   print(f"[DEBUG] Got question: {question}")
   print(f"[DEBUG] Using key: {OPENAI_API_KEY}")
   ```
   *Rủi ro:* Log không có cấu trúc (khó parse trong Datadog/Loki) và làm rò rỉ API key vào log.
4. **Không có health check endpoint (`/health`, `/ready`)** (`develop/app.py` dòng 42–43):
   *Rủi ro:* Nền tảng cloud (Railway, Render, Kubernetes) không biết app sống hay chết để tự restart hoặc định tuyến traffic.
5. **Hardcode `host="localhost"`, `port=8000`, `reload=True`** (`develop/app.py` dòng 49–54):
   ```python
   uvicorn.run("app:app", host="localhost", port=8000, reload=True)
   ```
   *Rủi ro:* `localhost` không nhận traffic từ ngoài container; `port=8000` không đọc `PORT` do cloud inject; `reload=True` gây tốn CPU và không ổn định trên production.

### 2. Kết quả gọi bản `develop` và `production`

- **Bản `develop`** (`POST /ask?question=Hello`):
  ```json
  {"answer": "Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
  ```
- **Bản `production`** (`GET /health` và `POST /ask` với JSON `{"question":"Hello"}`):
  - `GET /health` → `200 OK`:
    ```json
    {"status":"ok","uptime_seconds":1277.3,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:54:03.542628+00:00"}
    ```
  - `POST /ask` → `200 OK`:
    ```json
    {"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.","model":"gpt-4o-mini"}
    ```

### 3. Bảng so sánh `develop` vs `production`

| Tiêu chí | `develop/app.py` | `production/app.py` | Giải thích |
| --- | --- | --- | --- |
| **Quản lý cấu hình & Secret** | Hardcode `OPENAI_API_KEY`, `DEBUG = True` | Đọc từ `config.settings` (biến môi trường) | Tuân thủ 12-Factor App, không lộ secret trên Git, đổi cấu hình không cần sửa code. |
| **Logging** | `print("[DEBUG] ...")`, in cả API key | `logging` xuất JSON có cấu trúc, không log secret | Dễ lọc/giám sát trên hệ thống log tập trung và đảm bảo an toàn thông tin. |
| **Health Check** | Không có | Có `/health` (liveness) và `/ready` (readiness) | Giúp load balancer / cloud biết khi nào container sẵn sàng nhận request hoặc cần restart. |
| **Lifecycle & Shutdown** | Không có | `lifespan` context manager (`is_ready = False`, đợi request xong) | Tránh cắt ngang request đang xử lý khi deploy lại hoặc tắt container (graceful shutdown). |
| **Network & Port** | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, đọc `PORT` từ env, tắt reload | Bắt buộc để chạy được bên trong Docker container và nhận port động từ Railway/Render. |

---

## Part 2 — Docker (CP2)

### Exercise 2.1 — Dockerfile cơ bản (`02-docker/develop/Dockerfile`)

1. **Base image là gì?**
   `python:3.11` (`FROM python:3.11`).
2. **Working directory là gì?**
   `/app` (`WORKDIR /app`).
3. **Tại sao `COPY requirements.txt` trước?**
   Để tận dụng Docker layer cache: khi `requirements.txt` không đổi, layer `RUN pip install` được tái sử dụng từ cache; khi sửa code (`app.py`), Docker không phải cài lại toàn bộ thư viện.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?**
   - `CMD` định nghĩa lệnh/tham số mặc định khi chạy container và **dễ bị ghi đè** khi truyền lệnh lúc `docker run` (ví dụ `docker run ... sh`).
   - `ENTRYPOINT` định nghĩa file thực thi cố định của container; các tham số truyền thêm ở `docker run` sẽ được nối vào sau `ENTRYPOINT` chứ không ghi đè nó.

### Exercise 2.2 — Build &amp; Chạy container `my-agent:develop`

- **Kích thước image `my-agent:develop`** (`docker images my-agent:develop`):
  - Disk Usage: `1.67GB` (Content Size: `426MB`)
- **Kết quả test container `agent-dev`**:
  - `GET /health`:
    ```json
    {"status":"ok","uptime_seconds":50.4,"container":true}
    ```
  - `POST /ask?question=Hello`:
    ```json
    {"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
    ```

### Exercise 2.3 — So sánh kích thước image (`develop` vs `advanced`)

- `my-agent:develop`: **1.67 GB** Disk Usage (Content Size: **426 MB**)
- `my-agent:advanced` (multi-stage `python:3.11-slim`): **240 MB** Disk Usage (Content Size: **57.4 MB**)
- **% giảm:**
  - Theo Disk Usage: `(1670 - 240) / 1670 × 100% ≈ 85.6%`
  - Theo Content Size: `(426 - 57.4) / 426 × 100% ≈ 86.5%`

### Exercise 2.4 — Docker Compose Stack (`nginx` + `agent` + `redis` + `qdrant`)

**Sơ đồ các service:**
```text
Client (curl :80) ──▶ Nginx (Reverse Proxy, port 80) ──▶ Agent (FastAPI :8000, network: internal)
                                                            ├──▶ Redis (:6379, session/cache)
                                                            └──▶ Qdrant (:6333, vector DB)
```

**Kết quả test qua Nginx:**
- `GET http://localhost/health` → `200 OK` (`Server: nginx`):
  ```json
  {"status":"ok","uptime_seconds":4.2,"version":"2.0.0","timestamp":"2026-11-26T09:26:22.512667"}
  ```
- `POST http://localhost/ask` (`{"question":"Hello"}`) → `200 OK` (`Server: nginx`):
  ```json
  {"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
  ```

---

## Part 3 — Cloud Deployment (CP6)

### Exercise 3.1 — Railway deployment

- Nền tảng chính đã chọn: **Railway**, deploy agent trong `06-lab-complete/` với Redis dùng chung.
- URL public: https://agent-production-cb2de33a.up.railway.app
- Project: `day14-production-agent`, service `agent` và `Redis`, environment `production`; deploy trực tiếp từ source Part 6 bằng Railway CLI.
- Kết quả thực tế 26/11/2026: `/health` **200**, `/ready` **200**, `POST /ask` thiếu key **401**, có key **200**. [Bằng chứng HTTP](06-lab-complete/verification/cp6-public-http.json).
- API key đặt qua Variables; `REDIS_URL` reference Redis nội bộ. Domain trỏ cổng **8080** theo `PORT` Railway cấp.
- Đã có đủ ảnh học viên cung cấp: [dashboard](screenshots/dashboard.png), [running](screenshots/running.png), [test](screenshots/test.png). CP6 hoàn thành về triển khai, tài liệu và bằng chứng.
- Hồ sơ và lệnh kiểm tra: [DEPLOYMENT.md](DEPLOYMENT.md). CP5 local đã `PASS 12/12`; kết quả đó không thay thế bằng chứng deploy cloud.

### Exercise 3.2 — So sánh Railway và Render

| Hạng mục | `06-lab-complete/railway.toml` | `06-lab-complete/render.yaml` |
| --- | --- | --- |
| Định dạng | TOML, cấu hình build/deploy của service đã tạo trên Railway | YAML Blueprint, khai báo web service và Key Value service |
| Build đúng Part 6 | Upload từ `06-lab-complete/` bằng CLI | `rootDir: 06-lab-complete`, Dockerfile và build context trong thư mục này |
| Health check | `healthcheckPath = "/health"` | `healthCheckPath: /health` |
| Secret API key | Đặt `AGENT_API_KEY` trong Variables của service, không ghi vào TOML | `generateValue: true`, không hardcode secret |
| Redis | Tạo Redis service trong cùng project; đặt reference `REDIS_URL` trong Variables của agent | Blueprint khai báo `day14-redis`, nối `REDIS_URL` qua `fromService.connectionString` |
| Network Redis | Dùng URL nội bộ của Redis, không đưa secret vào repo | `ipAllowList: []`, truy cập nội bộ; web và Redis cùng region |
| Port | Docker CMD đọc `PORT` do nền tảng cấp | Cùng Docker CMD đọc `PORT` |

Railway tách việc tạo resource và đặt biến khỏi file TOML hiện tại; Render Blueprint mô tả cả hai service trong một file. Cả hai vẫn cần kiểm `/ready` để xác nhận Redis hoạt động, vì `/health` chỉ cho biết process sống.

Tham khảo: [Railway Redis](https://docs.railway.com/databases/redis), [Render Blueprint](https://render.com/docs/blueprint-spec).

### Exercise 3.3 — Cloud Run CI/CD (đọc cấu hình, không deploy GCP)

1. `cloudbuild.yaml` cài requirements và pytest rồi chạy `pytest tests/` ở bước test.
2. Bước build đợi test, build Docker image với tag `$COMMIT_SHA` và `latest`, dùng image trước làm cache.
3. Bước push đợi build, đẩy các tag lên Container Registry; bước deploy đợi push rồi gọi `gcloud run deploy` tại `asia-southeast1`, đặt tài nguyên, scale 1–10 và secret từ Secret Manager.
4. `service.yaml` mô tả service `ai-agent`, port 8000, concurrency 80, timeout 60 giây, env/secret, liveness `/health` và startup `/ready`; có thể áp dụng riêng bằng `gcloud run services replace`.
5. Pipeline đang deploy bằng cờ CLI, không tự áp dụng `service.yaml`; trigger push main cần cấu hình trên GCP. Lệnh `echo` sau pytest có thể che exit code test, nên cần `set -e` hoặc `pytest ... && echo ...` để chặn deploy khi test lỗi.

---

## Part 4 — API Security (CP3)

### Exercise 4.1 — API Key Authentication

**API key được check ở đâu?**
Hàm `verify_api_key()` trong `04-api-gateway/develop/app.py` (dùng `APIKeyHeader` của FastAPI, inject vào `POST /ask` qua `Depends(verify_api_key)`).

**Điều gì xảy ra nếu sai key?**
Trả về `HTTPException(status_code=401)` nếu thiếu key, hoặc `403` nếu sai key.

**Làm sao rotate key?**
Đổi giá trị biến môi trường `AGENT_API_KEY` rồi restart server — không cần sửa code.

**Kết quả test:**

Không có key → **401 Unauthorized**:
```
HTTP/1.1 401 Unauthorized
{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

Có key đúng → **200 OK**:
```
HTTP/1.1 200 OK
{"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

---

### Exercise 4.2 — JWT Authentication

**Lấy JWT token** (`POST /auth/token` với `student / demo123`):
```
HTTP/1.1 200 OK
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJzdHVkZW50...[MASKED]",
  "token_type": "bearer",
  "expires_in_minutes": 60
}
```

**Gọi `/ask` có token → 200 OK:**
```
HTTP/1.1 200 OK
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"question":"What is JWT?","answer":"Tôi là AI agent được deploy lên cloud...","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}
```

**Gọi `/ask` không có token → 401 Unauthorized:**
```
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer
{"detail":"Authentication required. Include: Authorization: Bearer <token>"}
```

---

### Exercise 4.3 — Rate Limiting

**Algorithm:** Sliding Window Counter (`rate_limiter.py` dòng 7–10).

**Limit:** User: **10 req/phút** (`rate_limiter_user`). Admin: **100 req/phút** (`rate_limiter_admin`).

**Admin bypass:** Khi JWT có `role=admin`, endpoint dùng `rate_limiter_admin` thay vì `rate_limiter_user` (dòng 141 `production/app.py`).

**Kết quả vòng lặp 15 request:**
```
Request 1–9:  200 OK
Request 10:   429 Too Many Requests  ← vượt rate limit (đã dùng 1 request ở 4.2)
Request 11–15: 429 Too Many Requests
```

**Output request bị 429:**
```
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 28

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":28}}
```

---

### Exercise 4.4 — Cost Guard

**Cách cost guard hoạt động (`production/cost_guard.py`):**
- Trước mỗi request tới LLM, `check_budget(username)` kiểm tra tổng chi phí token đã dùng trong ngày.
- Chi phí tính theo giá GPT-4o-mini: `$0.15/1M input tokens`, `$0.60/1M output tokens`.
- Vượt `$1.0/ngày/user` → trả `402 Payment Required`. Vượt `$10/ngày global` → trả `503`.
- Budget tự reset mỗi ngày (theo trường `day` trong `UsageRecord`).
- **Vì sao cần cả rate limit lẫn cost guard?** Rate limit bảo vệ *tốc độ* (1000 request rác gây lag dù từng request ngắn), cost guard bảo vệ *tiền* (1 request dài với nhiều token vẫn tốn kém dù rate limit chưa vượt).

**Usage sau 10 request:**
```json
{
    "user_id": "student",
    "date": "2026-11-26",
    "requests": 10,
    "input_tokens": 42,
    "output_tokens": 304,
    "cost_usd": 0.000189,
    "budget_usd": 1.0,
    "budget_remaining_usd": 0.999811,
    "budget_used_pct": 0.0
}
```

---

## Part 5 — Scaling & Reliability (CP4)

### Exercise 5.1 — Health Check (`/health` vs `/ready`)

- **Kết quả test `develop/app.py`:**
  - `GET /health`:
    ```json
    {"status":"ok","uptime_seconds":7.3,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T09:30:37.900408+00:00","checks":{"memory":{"status":"ok","used_percent":70.8}}}
    ```
  - `GET /ready`:
    ```json
    {"ready":true,"in_flight_requests":1}
    ```
- **Phân biệt `/health` (Liveness) và `/ready` (Readiness):**
  - `/health` kiểm tra process còn sống không; nếu fail thì platform **restart** container. Nên luôn trả `200` khi app còn chạy (kể cả khi mất Redis).
  - `/ready` kiểm tra instance có sẵn sàng nhận traffic chưa; nếu trả `503` (đang startup, đang shutdown, hoặc mất kết nối Redis) thì load balancer **ngừng route traffic** vào instance đó.

### Exercise 5.2 — Graceful Shutdown (`SIGTERM`)

- Đã test gửi `kill -SIGTERM 103213` tới process `python app.py`.
- Khi nhận `SIGTERM`, app chuyển `_is_ready = False` để load balancer ngừng gửi request mới, chờ các `_in_flight_requests` hoàn thành rồi mới thoát an toàn (exit code 0), khác với `SIGKILL` cắt ngang ngay lập tức.

### Exercise 5.3 — Stateless Design

- **Vì sao state trong RAM hỏng khi chạy nhiều instance?**
  Mỗi instance có bộ nhớ RAM riêng. Nếu session/history lưu trong RAM của `instance-1`, khi Nginx route request tiếp theo của cùng user sang `instance-2`, `instance-2` sẽ không có dữ liệu session đó → mất ngữ cảnh trò chuyện.
- **Giải pháp:** Lưu toàn bộ session/history vào **Redis** dùng chung để mọi instance đều đọc/ghi được.

### Exercise 5.4 & 5.5 — Scale 3 Instance + Redis + Nginx (`test_stateless.py`)

- Đã chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` (3 container `agent`, 1 `redis`, 1 `nginx` cổng `8080`) và dọn bằng `docker compose -p k5-day14-scaling down`.
- **Kết quả `python test_stateless.py`:**
  - Session ID: `ddb01705-d37d-4404-9b3a-cb1d3977fd50`
  - 5 request liên tiếp được Nginx phân phối qua cả **3 instance**: `{'instance-596157', 'instance-9c3c6b', 'instance-96723a'}`:
    - Request 1: `[instance-596157]`
    - Request 2: `[instance-96723a]`
    - Request 3: `[instance-9c3c6b]`
    - Request 4: `[instance-596157]`
    - Request 5: `[instance-96723a]`
  - `GET /chat/{session_id}/history`: giữ nguyên đủ **10 messages** (5 turns) nhờ lưu tập trung trên Redis.

---

## Part 6 — Final Project (CP5)

### Triển khai

- Code đặt trong `06-lab-complete/`, đọc cấu hình từ environment; `.env.example` không chứa key thật.
- `/health` là liveness, không phụ thuộc Redis; `/ready` kiểm tra Redis và trả 503 khi mất kết nối.
- `POST /ask` nhận JSON, kiểm tra `X-API-Key` (thiếu/sai → 401), validate input (422), áp dụng rate limit (429, có `Retry-After`) và cost guard (402).
- Rate limit dùng Redis sorted set và Lua để đếm/thêm request nguyên tử giữa các worker; tên key dùng SHA-256 của API key. Counter vẫn còn sau khi restart agent.
- Chi phí mock được ước lượng từ số từ, quy đổi token và cộng vào counter Redis theo ngày UTC. Đây là chi phí mô phỏng, không phải usage thực của nhà cung cấp LLM.
- Redis không khả dụng → từ chối `/ask` bằng 503 để không bỏ qua rate limit/cost guard.
- Log ứng dụng là JSON; Uvicorn xử lý SIGTERM và hoàn tất request đang chạy, lifespan ghi log/dọn lifecycle.
- Dockerfile multi-stage, runtime slim, user non-root, HEALTHCHECK, `exec uvicorn` nhận `PORT`. Compose có agent + Redis; có cả cấu hình Railway và Render.

### Kết quả kiểm tra thực tế — 26/11/2026

Chạy từ `06-lab-complete/` bằng Python của `.venv` ở gốc repo, sau khi cài dependency `redis==5.1.0` còn thiếu trong môi trường local:

```bash
../.venv/bin/python check_production_ready.py
```

Đây là lần chạy đầy đủ có Docker, không dùng `--static-only` hoặc `--skip-docker`. Script chấm và golden dataset giữ nguyên.

```text
📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

- Docker image: **56 MB** theo script chấm (dưới 500 MB).
- SIGTERM khi có request: request trả **200**, process thoát **exit code 0**.
- `docker stop`: **exit code 0**, **0,6 giây**.
- Output đầy đủ: [cp5-production-ready.txt](06-lab-complete/verification/cp5-production-ready.txt).
- Mục “Public URL ready” ở trên xác nhận file cấu hình deploy; URL public và Redis cloud thuộc CP6, chưa được kiểm tra trong lần chạy này.

Kiểm tra bổ sung bằng Redis tạm và Uvicorn 2 workers:

```bash
../.venv/bin/python tests/check_runtime.py
```

- 4 input không hợp lệ → **422**, không trả traceback; thiếu/sai API key → **401**.
- 40 request đồng thời, giới hạn 5/phút → đúng **5 phản hồi 200 + 35 phản hồi 429**, có `Retry-After`.
- Redis dừng → `/health` **200**, `/ready` **503**, `/ask` có key đúng **503**.
- [Kết quả kiểm tra bổ sung](06-lab-complete/verification/cp5-extra-checks.txt). Script tạo và tự dọn Redis container riêng, không dùng dữ liệu của stack lab.

---

## Part 7 — Benchmark local (CP7)

- Báo cáo số đo: [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md), phần 1–3 và câu trả lời Exercise 7.1–7.3.
- Đã chạy 7 load test, mỗi lần 300 request: concurrency 1/10/50/100 và slow rate 0/0.03/0.1 tại concurrency 20. Kết quả FAIL SLO được giữ nguyên.
- Eval thực tế: v1 **1/23**, v2 trước sửa **21/23**, v2 sau sửa **23/23**, không regression, quality gate cuối exit **0**.
- Sửa hai entry KB JWT và Kubernetes HPA; đồng bộ sang production, giữ nguyên golden dataset.
- Thêm histogram `agent_question_length_chars`, lưu snapshot [metrics_v2.prom](reports/metrics_v2.prom).
- Chạy v1 với baseline v2 để kiểm chứng regression gate, exit **1**. Đã tạo [workflow quality gate](.github/workflows/eval.yml) với min accuracy 85% và baseline fixed; chưa chạy trên GitHub hoặc đặt required status check.
- Đủ 10 JSON bắt buộc tại `develop/reports/`, đã copy ra `reports/` ở gốc theo SUBMISSION.md; có thêm metadata, regression report và logs gốc để đối chiếu.
- CP7 hoàn thành; CP8 đã bổ sung đầy đủ số đo và bằng chứng ở mục bên dưới.

---

## Part 7 — Observability stack và nộp bài (CP8)

- Dựng stack project `k5-day14-observability`, sửa Dockerfile mẫu sai vị trí site-packages để agent non-root khởi động được.
- Đo Locust headless 100 users, spawn 10/s, 2 phút/lượt cho **1 và 3 instance**; dùng `--no-deps` để giữ đúng replica count. CSV chính thức đã copy nguyên vẹn ra `benchmark-results/` ở gốc.
- RPS Aggregated: **65,53 → 65,90**; p95 **310 → 230 ms**. Phân tích `/ask` riêng và giới hạn phép đo trong [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md).
- [Grafana có tải](screenshots/grafana-dashboard.png), [Jaeger trace chậm](screenshots/jaeger-slow-trace.png), [Jaeger trace lỗi/exception](screenshots/jaeger-error-trace.png), [Prometheus hai alert cùng firing](screenshots/prometheus-alert-firing.png).
- Trace chậm `1802914bcb8686e60435086882a0c5f6`: **1721,733 ms**, span LLM **1693,965 ms**, có log JSON cùng trace_id trong `reports/cp8/`.
- Thí nghiệm A: error rate mock 20%, `AgentHighErrorRate` firing sau **72,05 giây**. B giữ error rate này và thêm slow rate 30%, `AgentHighLatencyP95` firing sau **142,59 giây**; cả hai cùng firing trong một ảnh. Giữ nguyên rule/for của đề.
- Đã trả lời Exercise 7.4–7.6: avg/p95, cân bằng tải, input/output token, chặn `/metrics`, phát hiện lỗi chất lượng v1 qua eval và giới hạn metric agent khi proxy trả 504.
- `promtool test rules` PASS. Sau khôi phục cấu hình bình thường, production eval qua Nginx đạt **23/23**, không regression. Script tái lập, metadata, timeline alert và API Jaeger v3 được lưu để đối chiếu; không khai báo C/D/E đã đo khi chưa thực hiện.
- Bằng chứng được xuất trước khi dọn stack; trạng thái cleanup tại `reports/cp8/cleanup.json`.

---

## AI Log

- Dùng AI hỗ trợ tổng hợp lộ trình Day 14 (`DAY14_GUIDE.html`) và kiểm tra/ghi chép kết quả Part 1 vào `MISSION_ANSWERS.md` dựa trên mã nguồn `01-localhost-vs-production/develop/app.py` và `production/app.py`.

- CP5 (26/11/2026): yêu cầu Codex hoàn thành Final Project và kiểm tra tới `PASS 12/12`. AI hỗ trợ cài dependency Redis còn thiếu, sửa rate limiter dùng Lua nguyên tử và hash API key, trả 503 khi Redis không khả dụng, dọn chú thích TODO đã hoàn thành, lưu bằng chứng và viết kiểm tra runtime bổ sung. Codex đã chạy bộ chấm gốc đầy đủ có Docker (43/43 checks), cùng kiểm tra 40 request đồng thời, validation và Redis down; kết quả nằm trong `06-lab-complete/verification/`. Phần tự đọc, tự sửa và tự kiểm tra lại của học viên chưa được xác nhận trong phiên này.

- CP6 (26/11/2026): yêu cầu Codex tiếp tục Cloud Deployment, chọn kết nối plugin Railway. AI hỗ trợ kiểm tra quyền truy cập, chuẩn bị hồ sơ deploy và script kiểm 4 mã HTTP, bổ sung Redis/rootDir cho Render Blueprint dự phòng, so sánh cấu hình hai nền tảng và đọc pipeline Cloud Run. Sau khi học viên đăng nhập CLI, Codex tạo project cùng agent/Redis trên Railway trial, đặt secret qua stdin và Redis reference, upload Part 6, sửa domain target port 8080, xác nhận bốn mã HTTP 200/200/401/200; không lưu secret vào tài liệu. Học viên đã cung cấp ba ảnh dashboard/deployment/test; Codex kiểm tra nội dung và lưu nguyên bản vào `screenshots/`; học viên cần tự đọc và kiểm chứng nội dung trước khi nộp.

- CP7 (26/11/2026): yêu cầu Codex tiếp tục benchmark local. AI hỗ trợ đọc yêu cầu, cài httpx/prometheus-client, chạy các script load/eval gốc trên agent local, ghi đủ JSON/metadata/log thật, thêm histogram độ dài câu hỏi, sửa KB JWT/HPA sau khi xem baseline 21/23, restart và xác minh 23/23 không regression. AI viết báo cáo từ JSON và workflow quality gate; giữ nguyên cả các lần FAIL SLO, không sửa golden dataset/script chấm. Các process agent benchmark đã dừng sau khi đo; phần tự đọc và kiểm tra lại của học viên cần được thực hiện trước khi nộp.

- CP8 (26/11/2026): yêu cầu Codex hoàn thành observability; học viên cho phép rõ dùng Chrome headless qua CLI để chụp ảnh thật. AI hỗ trợ sửa Dockerfile mẫu, khôi phục Docker sau gián đoạn, đo lại cả hai mức replica trong cùng phiên mới, chạy hai chaos test với rule gốc, lưu timeline firing, export trace qua Jaeger API v3 và ghép log bằng trace_id. AI chụp/kiểm tra bốn ảnh UI thực và điền báo cáo từ CSV/JSON, phân biệt alert cost đã có sẵn với alert mới do injection. Kết quả trước gián đoạn lưu riêng, không trộn vào bảng chính thức; học viên cần tự đọc và kiểm tra lại trước khi nộp.

- CP6 — Kiểm tra thủ công theo hướng dẫn AI: AI hướng dẫn lưu ảnh dashboard, deployment và chạy `tests/check_public_deployment.py`. Học viên đã tự chạy script trên terminal và gửi ba ảnh thật; ảnh test thể hiện đủ bốn kết quả 200/200/401/200, không hiển thị API key.

- Rà soát trước commit (26/11/2026): hỏi AI đối chiếu toàn bộ tiến độ với `CHECKPOINTS.md` và `SUBMISSION.md`. AI chạy lại bộ chấm đầy đủ có Docker và URL public (12/12 tiêu chí, 44/44 checks), đối chiếu bảng báo cáo với JSON/CSV, kiểm tra đủ bảy ảnh và phát hiện bài làm chưa được commit/push. Output kiểm tra cuối lưu tại `06-lab-complete/verification/submission-production-ready.txt`; không sửa script chấm hoặc golden dataset.
