"""Reconcile CP8 report strictly from measured JSON/CSV artifacts."""
import csv,json,shutil
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
REPO=BASE.parents[2]
PROOF=REPO/'reports/cp8'
def read(name):return json.loads((PROOF/name).read_text())
def spans(kind):return [s for r in read(f'jaeger-{kind}-trace.json')['result']['resourceSpans'] for scope in r['scopeSpans'] for s in scope['spans']]
def ms(span):return (int(span['endTimeUnixNano'])-int(span['startTimeUnixNano']))/1e6
def metric(snapshot,name):return snapshot['queries'][name]['response']['data']['result']
slow=spans('slow');error=spans('error')
root=next(s for s in slow if not s.get('parentSpanId'))
chat=next(s for s in slow if s['name'].startswith('chat '))
retrieval=next(s for s in slow if s['name']=='agent.retrieve_context')
err_chat=next(s for s in error if s['name'].startswith('chat '))
assert any(e['name']=='exception' for e in err_chat['events'])
slowlog=next(json.loads(s) for s in (PROOF/'slow-trace-logs.jsonl').read_text().splitlines() if json.loads(s)['event']=='llm_call')
errorlog=next(json.loads(s) for s in (PROOF/'error-trace-logs.jsonl').read_text().splitlines() if json.loads(s)['event']=='llm_error')
assert slowlog['trace_id']==root['traceId'] and errorlog['trace_id']==err_chat['traceId']
A=read('A_errors.json');B=read('B_errors_and_slow.json')
a_time=A['first_observed_firing_seconds']['AgentHighErrorRate'];b_time=B['first_observed_firing_seconds']['AgentHighLatencyP95']
alerts=read('alerts-both-firing.json')
firing={x['labels']['alertname'] for x in alerts['response']['data']['alerts'] if x['state']=='firing'}
assert {'AgentHighErrorRate','AgentHighLatencyP95'}<=firing
s1=read('scale_1_metrics.json');s3=read('scale_3_metrics.json')
rows={}
for n in (1,3):
    p=BASE/f'benchmark-results/scale_{n}_stats.csv'
    rows[n]={r['Name']:r for r in csv.DictReader(p.open())}
    for f in (BASE/'benchmark-results').glob(f'scale_{n}*.csv'):
        shutil.copy2(f,REPO/'benchmark-results'/f.name)
lines=['## 4. Observability stack — CP8','',
'### 4.1 Stack, ảnh và dữ liệu','',
'Chạy project Compose riêng `k5-day14-observability`: Nginx, agent instrumented, Prometheus, Grafana, Jaeger và Locust. Docker Desktop có 16 vCPU, khoảng 3,45 GiB RAM; mỗi agent giới hạn 0,5 CPU và 256 MB, một Uvicorn worker/container. Host AMD Ryzen 7 5700U; các client và Chrome headless dùng chung máy.', '',
'Đã sửa Dockerfile mẫu: dùng `pip --prefix=/install` và copy sang `/usr/local`. Bản cũ cài thư viện ở `/home/agent/.local` nhưng user có home `/app`, khiến Uvicorn không import được. Không dùng lượt đo khởi động lỗi làm benchmark.', '',
'- [Grafana đang có tải](screenshots/grafana-dashboard.png): Golden Signals, latency, traffic và token/cost.',
'- [Trace chậm](screenshots/jaeger-slow-trace.png).',
'- [Trace lỗi và event exception](screenshots/jaeger-error-trace.png).',
'- [Prometheus Alerts: hai alert cùng firing](screenshots/prometheus-alert-firing.png).',
'', 'Ảnh là ảnh giao diện thật, chụp bằng Chrome headless theo yêu cầu rõ của học viên. Không vẽ lại hay sửa số trên ảnh. Grafana dùng SwiftShader để render biểu đồ trong headless.', '',
'### 4.2 Đọc dashboard — Exercise 7.4','',
'Ảnh Grafana trong lượt tải 1 instance hiển thị: **59,4 req/s**, **1,07% lỗi**, **p95 299,00 ms**, **11 in-flight**, **1 instance up**. Đây là thời điểm chụp, khác thời điểm các snapshot JSON; không thay số CSV bằng số tức thời trên dashboard.', '',
f"Snapshot Prometheus 1 instance lúc `{s1['captured_at']}` có avg **{float(metric(s1,'avg_seconds')[0]['value'][1])*1000:.2f} ms**, p95 **{float(metric(s1,'p95_seconds')[0]['value'][1])*1000:.2f} ms**. Khoảng cách cho thấy phần đuôi chậm mà avg không diễn tả đầy đủ. `histogram_quantile` nội suy từ bucket nên p95 có thể khác percentile Locust tính từ request.", '',
'Snapshot 3 instance có RPS `/ask` theo target:', '',
'| Target | Request/giây |','| --- | ---: |']
for x in metric(s3,'rps_by_instance'):lines.append(f"| `{x['metric']['instance']}` | {float(x['value'][1]):.2f} |")
lines+=['', 'Các target nhận lưu lượng gần đều nhau, phù hợp round-robin của Nginx; không yêu cầu số request từng instance giống hệt.', '',
'Input token/s lớn hơn output vì prompt gồm system prompt + context retrieval + câu hỏi, còn output là câu trả lời ngắn. Snapshot 3 instance:', '',
'| Loại token | Token/giây |','| --- | ---: |']
for x in metric(s3,'tokens_by_type'):lines.append(f"| {x['metric']['type']} | {float(x['value'][1]):.2f} |")
lines+=['', '`GET http://localhost:8080/metrics` đã kiểm tra trả **404**. Nginx chặn endpoint này; Prometheus scrape trực tiếp agent trong mạng Docker. Cách này hạn chế lộ metric nội bộ và tránh scrape nhầm endpoint load-balanced.', '',
'### 4.3 Trace và log — Exercise 7.5','',
f"Trace chậm: **`{root['traceId']}`**, root `POST /ask` dài **{ms(root):.3f} ms**. Span `{chat['name']}` dài **{ms(chat):.3f} ms**, chiếm **{ms(chat)/ms(root)*100:.2f}%** tổng trace; retrieval chỉ **{ms(retrieval):.3f} ms**. LLM mock là bước chậm nhất. Đây là trace có `llm_ms` lớn nhất tìm được trong log còn giữ ở thời điểm thu, không phải cam kết trace lớn nhất toàn bộ lịch sử.", '',
'Log JSON cùng trace_id:', '', '```json',json.dumps(slowlog,ensure_ascii=False),'```', '',
f"Trace lỗi: **`{err_chat['traceId']}`**, span `{err_chat['name']}` có status ERROR và event `exception`, loại `utils.mock_llm.LLMError`, message upstream 503. Ảnh mở phần Details → Events để thấy exception.", '',
'```json',json.dumps(errorlog,ensure_ascii=False),'```','',
'Bản gốc API Jaeger v3 (OTLP JSON) và các dòng log đầy đủ ở [reports/cp8/](reports/cp8/). Jaeger 2.23 dùng `/api/v3/traces/{trace_id}`; không dùng endpoint legacy `/api/traces`. [Schema API chính thức](https://github.com/jaegertracing/jaeger-idl/blob/main/swagger/api_v3/query_service.openapi.yaml).', '',
'### 4.4 Chaos và alerts — Exercise 7.6','',
'Đã chạy hai thí nghiệm A/B, mỗi lần 3 agent với Locust 30 users, spawn 5/s. Giữ nguyên alert rules: error rate > 5% trong 1 phút và p95 > 1 giây trong 2 phút. Poll trạng thái mỗi 5 giây, ghi timestamp/elapsed thật từ lúc bắt đầu apply cấu hình, bao gồm thời gian recreate/startup/scrape. Số đo là lần đầu quan sát firing, không phải thời điểm chính xác tuyệt đối của chuyển trạng thái.', '',
'| Thí nghiệm | Cấu hình | Alert và thời gian | Panel phản ánh |','| --- | --- | --- | --- |',
f'| A | `MOCK_ERROR_RATE=0.2`, slow rate 0.03 | `AgentHighErrorRate`: **{a_time:.2f} giây** | Error rate, calls error |',
f'| B | Giữ error rate 0.2, thêm `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95`: **{b_time:.2f} giây**; error alert tiếp tục firing từ A | p95/p99 và Error rate |',
'| C/D | Đổi model / pause instance | Không chạy trong phiên; không có số đo để khai báo | Không áp dụng |','',
f"Tại `{alerts['captured_at']}`, Prometheus xác nhận cả `AgentHighErrorRate` và `AgentHighLatencyP95` đang firing; [snapshot API](reports/cp8/alerts-both-firing.json) và ảnh Alerts đối chiếu được. B giữ lỗi cao của A để có hai alert cùng firing; không diễn giải đây là phép thử độc lập chỉ thay một biến.", '',
'`LLMCostBurnRateHigh` đã firing trước A do cửa sổ 5 phút còn chứa tải benchmark; lần quan sát nó ở đầu A không phải thời gian kích hoạt mới do thí nghiệm A và không được tính thay cho hai alert trên. Cost là chi phí mock, không phải hóa đơn LLM.', '',
'Alert rules đã pass `promtool test rules`, xem [output](reports/cp8/alert-rules-test.txt). JSON A/B chứa cả trạng thái trước injection và chuỗi pending/firing, không sửa thời gian `for` để đạt bài.', '',
'**Thí nghiệm E (giải thích, không khai báo đã đo):** đổi sang v1 có thể làm mất retrieval và accuracy giảm mà latency/error rate hạ tầng vẫn tốt. Cần eval định kỳ/canary trên golden dataset, so với baseline, thêm chỉ số chất lượng và phản hồi người dùng. CP7 đã kiểm chứng v1 bị quality gate chặn; không dùng màu xanh dashboard để suy ra chất lượng câu trả lời.', '',
'**Nếu pause instance:** container vẫn nằm trong DNS nhưng scrape fail nên `up==0` có thể kích hoạt InstanceDown; stop container có thể làm target biến mất khỏi discovery. Lỗi 504 do Nginx chờ upstream không nằm trong counter request hoàn tất của agent, nên cần metric/alert ở Nginx hoặc synthetic check từ ngoài. Đây là phân tích kiến trúc, không phải kết quả thí nghiệm D đã đo.', '',
'## 5. Benchmark scaling — Locust headless','',
'100 users, spawn 10/s, 2 phút/lượt; wait time mỗi user 0,5–2 giây. Model small, slow rate 0.03, error rate 0.01. Hai lượt chính thức mới chạy cùng phiên Docker sau khi khôi phục; thứ tự đo 3 instance rồi 1 instance. Các kết quả trước gián đoạn được giữ riêng, không trộn vào bảng này.', '',
'Dùng `docker compose -p k5-day14-observability run --rm --no-deps locust ...`. `--no-deps` tránh Compose áp dụng lại `deploy.replicas: 2` của dependency, làm sai số agent; trước/sau mỗi lượt đều xác minh container count và target Prometheus. [Metadata số instance/thời gian](reports/cp8/scale-metadata.json).', '',
'Bảng sau dùng dòng **Aggregated** của CSV, gồm `/ask` và `/health`:', '',
'| Instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures / requests |','| --- | ---: | ---: | ---: | ---: | ---: |']
for n in (1,3):
    r=rows[n]['Aggregated'];lines.append(f"| {n} | {float(r['Requests/s']):.2f} | {r['50%']} | {r['95%']} | {r['99%']} | {r['Failure Count']} / {r['Request Count']} |")
lines+=['', 'Riêng endpoint `/ask`:', '',
'| Instance | RPS | p95 (ms) | Error rate |','| --- | ---: | ---: | ---: |']
for n in (1,3):
    r=rows[n]['/ask'];lines.append(f"| {n} | {float(r['Requests/s']):.2f} | {r['95%']} | {int(r['Failure Count'])/int(r['Request Count']):.2%} |")
lines+=['',
'Tăng 1 → 3 instance cải thiện p95 nhưng throughput gần như không tăng. Với mô hình tải đóng 100 users có think time và mock LLM delay gần cố định, tăng replica không làm mọi thành phần tăng tốc; p99 vẫn bị slow injection khoảng 1,7 giây chi phối. Chưa profile CPU nên không kết luận CPU hoặc Nginx là nút thắt. Đây là hai lượt đo, chưa đủ cho suy luận thống kê hoặc capacity planning thật.', '',
'CSV gốc nằm ở `production/benchmark-results/`, bản nộp đã copy nguyên vẹn ra [benchmark-results/](benchmark-results/), bao gồm stats/history/failures/exceptions. Locust exit 1 vì có request lỗi mock, không đồng nghĩa script benchmark bị hỏng.', '',
'## 6. Kết luận','',
'1. Cần đo cả hiệu năng, chất lượng và chi phí/câu đúng; dashboard xanh không thay eval.',
'2. Traces phân biệt thời gian retrieval với thời gian LLM và liên kết được với log bằng trace_id.',
'3. Alert cần điều kiện kéo dài để tránh spike, và cần quan sát cả tầng proxy lẫn ứng dụng.', '',
'Khi vận hành thật: bổ sung synthetic availability, metric 504 ở proxy và quality gate/quality alert. Alertmanager routing, sampling và retention phải thiết kế theo lưu lượng thực; lab này chỉ dùng mock và stack local.', '',
'Đã lưu đủ ảnh và artifact trước khi dọn stack. Trạng thái cleanup được lưu riêng trong `reports/cp8/cleanup.json` sau khi dừng stack.', '',
'### Tái lập CP8','',
'```bash','cd 06-lab-complete/benchmark-observability/production',
'npm install --prefix /tmp/day14-cp8-browser playwright-core',
'docker compose -p k5-day14-observability up -d --build --scale agent=1',
'python3 scripts/measure_cp8.py scale 1',
'python3 scripts/measure_cp8.py scale 3',
'python3 scripts/measure_cp8.py chaos','```','',
'Script cần Docker và Google Chrome ở `/usr/bin/google-chrome`; chỉ chạy sau khi chủ máy cho phép Chrome headless. Khi tái lập nên sao lưu artifact trước vì cùng tên file sẽ được cập nhật bằng lượt đo mới. Sau khi đã lưu đầy đủ bằng chứng: `docker compose -p k5-day14-observability down -v`.', '']
p=REPO/'BENCHMARK_REPORT.md';text=p.read_text();a=text.index('## 4.');b=text.index('## 7.',a)
text=text[:a]+'\n'.join(lines)+'\n'+text[b:]
text=text.replace('**Trạng thái:** CP7 đã hoàn thành. Các phần 4–5 thuộc CP8 chưa thực hiện; chưa có số đo Docker/Locust, trace hoặc alert.','**Trạng thái:** CP7 và CP8 hoàn thành; có số đo JSON/CSV, bốn ảnh observability, trace/log liên kết và hai alert cùng firing.')
p.write_text(text)
print('CP8 report updated from raw artifacts.')
