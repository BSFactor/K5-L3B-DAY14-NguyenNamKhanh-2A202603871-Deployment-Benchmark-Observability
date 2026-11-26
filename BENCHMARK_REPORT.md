# Benchmark & Observability Report — Day 14

**Họ tên:** Nguyễn Nam Khánh  
**Ngày chạy:** 26/11/2026  
**Môi trường:** Linux x86_64, AMD Ryzen 7 5700U, 16 logical CPU, khoảng 14 GiB RAM hệ thống; Python 3.14.4, agent và client chạy local cùng máy. Đây là tài nguyên máy, không phải CPU/RAM được cấp riêng cho benchmark.

**Trạng thái:** CP7 và CP8 hoàn thành; có số đo JSON/CSV, bốn ảnh observability, trace/log liên kết và hai alert cùng firing.

## 1. SLO của agent

| SLI | SLO | Lý do chọn |
| --- | --- | --- |
| p95 latency `/ask` | ≤ 500 ms | Theo ngưỡng mặc định của script, giới hạn độ trễ phần lớn request |
| Error rate `/ask` | ≤ 2% | Theo ngưỡng script, cho phép một tỷ lệ lỗi upstream nhỏ |
| Accuracy golden dataset | ≥ 85% trong CI; 100% cho bản sửa cuối CP7 | Chặn chất lượng thấp và bắt regression so với baseline |

Accuracy được tính bằng keyword matching: mỗi câu PASS khi đạt ≥ 60% keyword theo mặc định của `run_eval.py`. 23/23 là kết quả theo bộ chấm này, không chứng minh mọi câu trả lời thực tế đều đúng.

## 2. Benchmark hiệu năng

Chạy bản v2 **trước khi sửa KB**, mỗi kịch bản 300 request. Model `mock-llm-small`, base latency 120 ms, jitter 60 ms, retrieval 20 ms, slow delay 1500 ms và `MOCK_ERROR_RATE=0.01`. Bảng concurrency giữ `MOCK_SLOW_RATE=0.03`; bảng tail giữ concurrency 20. Không cố định random seed, không retry hoặc chọn lại lần chạy để đổi kết quả SLO. Mỗi hàng là một lần chạy; không có CI thống kê hay đo tài nguyên riêng.

### 2.1 Concurrency vs latency

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 4.8 | 188.5 | 217.8 | 1659.1 | 0.00% | PASS |
| 10 | 35.92 | 190.4 | 218.9 | 1694.1 | 2.33% | FAIL |
| 50 | 107.97 | 192.9 | 240.9 | 1693.3 | 0.67% | PASS |
| 100 | 110.56 | 286.3 | 2117.4 | 2354.8 | 0.67% | FAIL |

RPS tăng từ 4.8 lên 107.97 khi tăng concurrency 1 → 50, nhưng chỉ đạt 110.56 ở mức 100; p95 tăng lên 2117.4 ms. Kết quả cho thấy throughput không tăng tuyến tính. Có thể do contention, hàng đợi và overhead client/server trên cùng máy; chưa đo CPU hoặc trace nên chưa xác định chính xác nút thắt. Mỗi test chỉ 300 request nên thời gian đo ở concurrency cao ngắn.

Concurrency 10 FAIL do 7/300 request lỗi (2,33%); concurrency 100 FAIL do p95 vượt 500 ms. Đây là kết quả thực, không phải lý do bỏ file report.

### 2.2 Tail latency

| MOCK_SLOW_RATE | avg (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
| --- | --- | --- | --- | --- | --- |
| 0 | 189.8 | 218.8 | 225.5 | 2.33% | FAIL |
| 0.03 | 235.6 | 220.8 | 1702.5 | 1.00% | PASS |
| 0.1 | 345.5 | 1690.4 | 1713.9 | 0.67% | FAIL |

Từ slow rate 0 → 0.03, avg tăng 189.8 → 235.6 ms nhưng p99 tăng 225.5 → 1702.5 ms: p99 nhạy với nhóm request chậm dù p95 vẫn thấp. Ở slow rate 0.1, cả p95 lẫn p99 đều xấp xỉ 1,7 giây. Average làm loãng đuôi chậm; nên dùng p95/p99 kết hợp error rate để đặt SLO.

Bản slow rate 0 vẫn có 7/300 lỗi vì chỉ tắt slow, không tắt lỗi upstream ngẫu nhiên. Latency trong JSON chỉ tính request HTTP 200; error rate tính mọi request. Không diễn giải latency thấp là thành công khi error rate FAIL.

## 3. Benchmark chất lượng

Các eval local giữ error rate 0.01, slow rate 0.03, retries mặc định 1. Chạy baseline trước khi sửa KB, sau đó tắt/bật lại v2. CI tắt lỗi upstream giả lập để quality gate tập trung vào chất lượng nội dung.

| Chỉ số | Agent v1 | Agent v2 | Agent v2 sau sửa KB |
| --- | --- | --- | --- |
| Accuracy | 1/23 (4.35%) | 21/23 (91.30%) | 23/23 (100.00%) |
| Avg tokens / câu | 57.6 | 108.8 | 113.5 |
| Tổng cost (USD) | 0.000411 | 0.000758 | 0.000789 |
| Cost / câu đúng (USD) | 0.00041055 | 0.00003607 | 0.00003430 |
| p95 eval (ms) | 1498.4 | 218.5 | 216.5 |
| Quality gate | FAIL | PASS | PASS |

Cost và token là số mô phỏng do mock trả về, không phải chi phí cloud hay hóa đơn LLM. Tổng cost được JSON làm tròn 6 chữ số, cost/câu đúng làm tròn 8 chữ số từ tổng trước khi làm tròn, nên phép chia các số đã hiển thị có thể chênh nhỏ.

### Lỗi KB và cách sửa

| ID | Keyword thiếu trước sửa | Sửa KB |
| --- | --- | --- |
| security-02 | token, hết hạn, chữ ký | Thêm tài liệu JWT: token có chữ ký và thời điểm hết hạn; so sánh với API key cố định |
| scaling-03 | cpu, memory, custom metrics | Thêm tài liệu Kubernetes HPA với CPU, memory và custom metrics |

Chỉ thêm hai entry trong `develop/utils/mock_llm.py`, đồng bộ chúng sang `production/utils/mock_llm.py` để chuẩn bị CP8. Golden dataset và script chấm giữ nguyên. V2 sau sửa đạt **23/23**, quality gate `--min-accuracy 1.0` **PASS**, không regression so với `eval_v2.json`.

V2 dùng retrieval nên input dài và số token trung bình tăng từ 57.6 lên 108.8; tuy tổng cost tăng, cost/câu đúng giảm từ $0.00041055 xuống $0.00003607. Sửa KB làm chất lượng tăng thêm. Các p95 eval chịu jitter, slow request và retry; một lượt trên 23 câu không đủ để kết luận v2 nhanh hơn v1.

### CI và kiểm chứng chặn regression

Job [CP7 quality gate](.github/workflows/eval.yml) khởi động v2, đợi `/health`, rồi chạy:

```bash
python eval/run_eval.py --url http://127.0.0.1:8002 --min-accuracy 0.85 \
  --baseline reports/eval_v2_fixed.json --out reports/eval_ci.json
```

`run_eval.py` exit 1 nếu accuracy dưới ngưỡng hoặc có câu baseline đúng nay sai. Baseline fixed đạt 23/23 nên một câu regression cũng làm job fail dù accuracy còn trên 85%. Không dùng `continue-on-error` hoặc lệnh che exit code. Để ngăn merge trên GitHub, cần chọn job `eval` làm required status check trong branch protection/ruleset; chưa cấu hình phần đó trong phiên này. Workflow đã tạo, chưa chạy trên GitHub.

Đã chạy thực tế v1 với baseline v2 chưa sửa: `reports/eval_v1_regression.json`, exit code **1**, xác nhận quality gate chặn bản chất lượng kém. Eval cuối v2 exit code **0**.

### Exercise 7.1 — Metrics

- Counter: `http_requests_total` đếm request theo method/route/status, chỉ tăng trong vòng đời process.
- Gauge: `agent_in_flight_requests` tăng/giảm theo số request đang xử lý.
- Histogram: `http_request_duration_seconds` chia độ trễ theo bucket.
- Đã thêm histogram `agent_question_length_chars`, bucket 20/50/100/200/500/1000/2000 ký tự, observe trước retrieval trong `/ask`. Không dùng độ dài hoặc nội dung câu hỏi làm label.
- Snapshot thật sau eval: [metrics_v2.prom](reports/metrics_v2.prom), question histogram count = 23 (bao gồm các lần thử lại nếu có lỗi upstream).
- Dùng `route.path` làm label giữ số giá trị hữu hạn; mọi URL bot quét không khớp route gom vào `unmatched`. Dùng URL thật có thể tạo hàng nghìn time series và tăng RAM Prometheus.

## 4. Observability stack — CP8

### 4.1 Stack, ảnh và dữ liệu

Chạy project Compose riêng `k5-day14-observability`: Nginx, agent instrumented, Prometheus, Grafana, Jaeger và Locust. Docker Desktop có 16 vCPU, khoảng 3,45 GiB RAM; mỗi agent giới hạn 0,5 CPU và 256 MB, một Uvicorn worker/container. Host AMD Ryzen 7 5700U; các client và Chrome headless dùng chung máy.

Đã sửa Dockerfile mẫu: dùng `pip --prefix=/install` và copy sang `/usr/local`. Bản cũ cài thư viện ở `/home/agent/.local` nhưng user có home `/app`, khiến Uvicorn không import được. Không dùng lượt đo khởi động lỗi làm benchmark.

- [Grafana đang có tải](screenshots/grafana-dashboard.png): Golden Signals, latency, traffic và token/cost.
- [Trace chậm](screenshots/jaeger-slow-trace.png).
- [Trace lỗi và event exception](screenshots/jaeger-error-trace.png).
- [Prometheus Alerts: hai alert cùng firing](screenshots/prometheus-alert-firing.png).

Ảnh là ảnh giao diện thật, chụp bằng Chrome headless theo yêu cầu rõ của học viên. Không vẽ lại hay sửa số trên ảnh. Grafana dùng SwiftShader để render biểu đồ trong headless.

### 4.2 Đọc dashboard — Exercise 7.4

Ảnh Grafana trong lượt tải 1 instance hiển thị: **59,4 req/s**, **1,07% lỗi**, **p95 299,00 ms**, **11 in-flight**, **1 instance up**. Đây là thời điểm chụp, khác thời điểm các snapshot JSON; không thay số CSV bằng số tức thời trên dashboard.

Snapshot Prometheus 1 instance lúc `2026-11-26T14:32:36.621719+00:00` có avg **238.30 ms**, p95 **299.88 ms**. Khoảng cách cho thấy phần đuôi chậm mà avg không diễn tả đầy đủ. `histogram_quantile` nội suy từ bucket nên p95 có thể khác percentile Locust tính từ request.

Snapshot 3 instance có RPS `/ask` theo target:

| Target | Request/giây |
| --- | ---: |
| `172.19.0.4:8000` | 20.76 |
| `172.19.0.3:8000` | 20.29 |
| `172.19.0.2:8000` | 20.72 |

Các target nhận lưu lượng gần đều nhau, phù hợp round-robin của Nginx; không yêu cầu số request từng instance giống hệt.

Input token/s lớn hơn output vì prompt gồm system prompt + context retrieval + câu hỏi, còn output là câu trả lời ngắn. Snapshot 3 instance:

| Loại token | Token/giây |
| --- | ---: |
| input | 4734.72 |
| output | 2470.78 |

`GET http://localhost:8080/metrics` đã kiểm tra trả **404**. Nginx chặn endpoint này; Prometheus scrape trực tiếp agent trong mạng Docker. Cách này hạn chế lộ metric nội bộ và tránh scrape nhầm endpoint load-balanced.

### 4.3 Trace và log — Exercise 7.5

Trace chậm: **`1802914bcb8686e60435086882a0c5f6`**, root `POST /ask` dài **1721.733 ms**. Span `chat mock-llm-small` dài **1693.965 ms**, chiếm **98.39%** tổng trace; retrieval chỉ **24.945 ms**. LLM mock là bước chậm nhất. Đây là trace có `llm_ms` lớn nhất tìm được trong log còn giữ ở thời điểm thu, không phải cam kết trace lớn nhất toàn bộ lịch sử.

Log JSON cùng trace_id:

```json
{"ts": "2026-11-26T14:36:53.834596+00:00", "level": "INFO", "service": "observable-agent", "instance": "c755ac8bfe1f", "event": "llm_call", "trace_id": "1802914bcb8686e60435086882a0c5f6", "span_id": "ad51af26c2876e49", "request_id": "269e330c156e", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 95, "output_tokens": 55, "cost_usd": 4.7e-05, "llm_ms": 1694.3}
```

Trace lỗi: **`0cc8dbbabd7d544c342af923bc68f37a`**, span `chat mock-llm-small` có status ERROR và event `exception`, loại `utils.mock_llm.LLMError`, message upstream 503. Ảnh mở phần Details → Events để thấy exception.

```json
{"ts": "2026-11-26T14:38:18.007941+00:00", "level": "INFO", "service": "observable-agent", "instance": "479e8186ab36", "event": "llm_error", "trace_id": "0cc8dbbabd7d544c342af923bc68f37a", "span_id": "4718b25d03370302", "request_id": "f0f4a1c953b3", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

Bản gốc API Jaeger v3 (OTLP JSON) và các dòng log đầy đủ ở [reports/cp8/](reports/cp8/). Jaeger 2.23 dùng `/api/v3/traces/{trace_id}`; không dùng endpoint legacy `/api/traces`. [Schema API chính thức](https://github.com/jaegertracing/jaeger-idl/blob/main/swagger/api_v3/query_service.openapi.yaml).

### 4.4 Chaos và alerts — Exercise 7.6

Đã chạy hai thí nghiệm A/B, mỗi lần 3 agent với Locust 30 users, spawn 5/s. Giữ nguyên alert rules: error rate > 5% trong 1 phút và p95 > 1 giây trong 2 phút. Poll trạng thái mỗi 5 giây, ghi timestamp/elapsed thật từ lúc bắt đầu apply cấu hình, bao gồm thời gian recreate/startup/scrape. Số đo là lần đầu quan sát firing, không phải thời điểm chính xác tuyệt đối của chuyển trạng thái.

| Thí nghiệm | Cấu hình | Alert và thời gian | Panel phản ánh |
| --- | --- | --- | --- |
| A | `MOCK_ERROR_RATE=0.2`, slow rate 0.03 | `AgentHighErrorRate`: **72.05 giây** | Error rate, calls error |
| B | Giữ error rate 0.2, thêm `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95`: **142.59 giây**; error alert tiếp tục firing từ A | p95/p99 và Error rate |
| C/D | Đổi model / pause instance | Không chạy trong phiên; không có số đo để khai báo | Không áp dụng |

Tại `2026-11-26T14:41:04.452948+00:00`, Prometheus xác nhận cả `AgentHighErrorRate` và `AgentHighLatencyP95` đang firing; [snapshot API](reports/cp8/alerts-both-firing.json) và ảnh Alerts đối chiếu được. B giữ lỗi cao của A để có hai alert cùng firing; không diễn giải đây là phép thử độc lập chỉ thay một biến.

`LLMCostBurnRateHigh` đã firing trước A do cửa sổ 5 phút còn chứa tải benchmark; lần quan sát nó ở đầu A không phải thời gian kích hoạt mới do thí nghiệm A và không được tính thay cho hai alert trên. Cost là chi phí mock, không phải hóa đơn LLM.

Alert rules đã pass `promtool test rules`, xem [output](reports/cp8/alert-rules-test.txt). Sau chaos đã khôi phục cấu hình v2 bình thường và eval production qua Nginx đạt **23/23**, không regression: [production-eval.json](reports/cp8/production-eval.json). JSON A/B chứa cả trạng thái trước injection và chuỗi pending/firing, không sửa thời gian `for` để đạt bài.

**Thí nghiệm E (giải thích, không khai báo đã đo):** đổi sang v1 có thể làm mất retrieval và accuracy giảm mà latency/error rate hạ tầng vẫn tốt. Cần eval định kỳ/canary trên golden dataset, so với baseline, thêm chỉ số chất lượng và phản hồi người dùng. CP7 đã kiểm chứng v1 bị quality gate chặn; không dùng màu xanh dashboard để suy ra chất lượng câu trả lời.

**Nếu pause instance:** container vẫn nằm trong DNS nhưng scrape fail nên `up==0` có thể kích hoạt InstanceDown; stop container có thể làm target biến mất khỏi discovery. Lỗi 504 do Nginx chờ upstream không nằm trong counter request hoàn tất của agent, nên cần metric/alert ở Nginx hoặc synthetic check từ ngoài. Đây là phân tích kiến trúc, không phải kết quả thí nghiệm D đã đo.

## 5. Benchmark scaling — Locust headless

100 users, spawn 10/s, 2 phút/lượt; wait time mỗi user 0,5–2 giây. Model small, slow rate 0.03, error rate 0.01. Hai lượt chính thức mới chạy cùng phiên Docker sau khi khôi phục; thứ tự đo 3 instance rồi 1 instance. Các kết quả trước gián đoạn được giữ riêng, không trộn vào bảng này.

Dùng `docker compose -p k5-day14-observability run --rm --no-deps locust ...`. `--no-deps` tránh Compose áp dụng lại `deploy.replicas: 2` của dependency, làm sai số agent; trước/sau mỗi lượt đều xác minh container count và target Prometheus. [Metadata số instance/thời gian](reports/cp8/scale-metadata.json).

Bảng sau dùng dòng **Aggregated** của CSV, gồm `/ask` và `/health`:

| Instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures / requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 65.53 | 190 | 310 | 1700 | 65 / 7822 |
| 3 | 65.90 | 190 | 230 | 1700 | 74 / 7869 |

Riêng endpoint `/ask`:

| Instance | RPS | p95 (ms) | Error rate |
| --- | ---: | ---: | ---: |
| 1 | 59.41 | 330 | 0.92% |
| 3 | 59.76 | 230 | 1.04% |

Tăng 1 → 3 instance cải thiện p95 nhưng throughput gần như không tăng. Với mô hình tải đóng 100 users có think time và mock LLM delay gần cố định, tăng replica không làm mọi thành phần tăng tốc; p99 vẫn bị slow injection khoảng 1,7 giây chi phối. Chưa profile CPU nên không kết luận CPU hoặc Nginx là nút thắt. Đây là hai lượt đo, chưa đủ cho suy luận thống kê hoặc capacity planning thật.

CSV gốc nằm ở `production/benchmark-results/`, bản nộp đã copy nguyên vẹn ra [benchmark-results/](benchmark-results/), bao gồm stats/history/failures/exceptions. Locust exit 1 vì có request lỗi mock, không đồng nghĩa script benchmark bị hỏng.

## 6. Kết luận

1. Cần đo cả hiệu năng, chất lượng và chi phí/câu đúng; dashboard xanh không thay eval.
2. Traces phân biệt thời gian retrieval với thời gian LLM và liên kết được với log bằng trace_id.
3. Alert cần điều kiện kéo dài để tránh spike, và cần quan sát cả tầng proxy lẫn ứng dụng.

Khi vận hành thật: bổ sung synthetic availability, metric 504 ở proxy và quality gate/quality alert. Alertmanager routing, sampling và retention phải thiết kế theo lưu lượng thực; lab này chỉ dùng mock và stack local.

Đã lưu đủ ảnh và artifact trước khi dọn stack. Trạng thái cleanup được lưu riêng trong `reports/cp8/cleanup.json` sau khi dừng stack.

### Tái lập CP8

```bash
cd 06-lab-complete/benchmark-observability/production
npm install --prefix /tmp/day14-cp8-browser playwright-core
docker compose -p k5-day14-observability up -d --build --scale agent=1
python3 scripts/measure_cp8.py scale 1
python3 scripts/measure_cp8.py scale 3
python3 scripts/measure_cp8.py chaos
```

Script cần Docker và Google Chrome ở `/usr/bin/google-chrome`; chỉ chạy sau khi chủ máy cho phép Chrome headless. Khi tái lập nên sao lưu artifact trước vì cùng tên file sẽ được cập nhật bằng lượt đo mới. Sau khi đã lưu đầy đủ bằng chứng: `docker compose -p k5-day14-observability down -v`.

## 7. Bằng chứng và tái lập

JSON nộp ở [reports/](reports/), bản gốc và console log ở `06-lab-complete/benchmark-observability/develop/reports/`. Metadata gồm thời điểm, cấu hình mock, command, exit code và hash KB trước/sau tại [cp7-run-metadata.json](reports/cp7-run-metadata.json).

```bash
cd 06-lab-complete/benchmark-observability/develop
# Khi v2 đang chạy với đúng MOCK_SLOW_RATE:
python load_test.py --url http://localhost:8002 --requests 300 --concurrency 50 --out reports/load_v2_c50.json
# Sau khi sửa KB, restart v2 rồi chạy:
python eval/run_eval.py --url http://localhost:8002 --min-accuracy 1.0 --baseline reports/eval_v2.json --out reports/eval_v2_fixed.json
```

Không chạy lại đè baseline nếu cần giữ bằng chứng trước sửa. Khi tái lập, dùng tên file mới; kết quả sẽ dao động do randomness và tài nguyên máy.
