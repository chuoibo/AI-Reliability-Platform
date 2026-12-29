# Phase 01 · Lõi nền tảng và hợp đồng tích hợp

![Kiểm tra và đối chiếu thông tin từ hai nguồn](../../figures/investigation.webp)

**Mục tiêu** · Một nhóm tích hợp gửi kết quả từ các hệ thống AI rất khác nhau đến cùng một Reliability API. Người vận hành tìm lại được lần chạy, phiên bản, kết quả, nguồn đánh giá và dữ liệu còn thiếu.

**Đọc trước khi code** · [Đặc tả bản đầu](specification.md) · [Các nghiệp vụ tham chiếu](../../workloads.md) · [Ca nghiệm thu A01–A04](../../acceptance.md)

## 01.0 · Nền móng ứng dụng

[Application factory](../../../src/reliability/api/app.py) khởi tạo FastAPI riêng cho từng server hoặc test. [Các kiểm thử tích hợp](../../../tests/integration/test_app.py) kiểm tra phiên bản trong OpenAPI, liên kết từ Swagger UI và việc cách ly trạng thái giữa hai app. Xem [hướng dẫn phát triển](../../../CONTRIBUTING.md) để chạy hoặc đóng gói.

Mốc 01.0 kiểm tra khả năng chạy ứng dụng. Các ca A01–A04 cần đường ghi, đọc và dữ liệu mẫu từ những mốc tiếp theo.

## 01.1 · Hợp đồng và tiếp nhận sự kiện

[Event Contract v1](../../../contracts/events/v1/README.md) mô tả ba loại sự kiện, các trường bắt buộc và cách thử với bảy JSON mẫu. [Domain](../../../src/reliability/ingest/domain.py) kiểm tra quy tắc cho một sự kiện. [Pydantic](../../../src/reliability/ingest/schemas.py) kiểm tra dữ liệu đầu vào và chuyển sang domain với danh tính do bên nhận cung cấp.

[Router HTTP](../../../src/reliability/ingest/api.py) gọi [hai hàm Python](../../../src/reliability/ingest/application.py) để ghi sự kiện và đọc bản tổng hợp. Mỗi lần gọi `create_app()` tạo một [kho RAM](../../../src/reliability/ingest/adapters/memory.py) riêng. Khởi động lại server hoặc để `make dev` tự tải lại mã sẽ làm mất dữ liệu.

### Diễn tập qua HTTP

Chạy `make setup` rồi `make demo` ở gốc repo. [Bốn ca tự động](../../../tests/scenarios/test_ingest_demo.py) dùng HTTPX2 gọi Uvicorn qua TCP trên `127.0.0.1`. Mỗi ca tự chọn một cổng trống, dùng kho RAM mới và dừng server khi kết thúc. Có thể chạy cùng lúc với `make dev`. Tất cả dữ liệu đều giả lập, kể cả agent đặt lịch.

| Ca | Điều cần quan sát |
|---|---|
| A01 | Cùng một tác vụ agent có hai lần chạy. Lần sau chạy thành công, kết quả đặt lịch vẫn chờ xác nhận. Sự kiện thiếu phiên bản bị từ chối. |
| A02 | Hai lượt gửi cùng lúc chỉ tạo một bản ghi. Gửi lại lần nữa vẫn giữ giờ nhận ban đầu. |
| A03 | Cùng ID sự kiện nhưng đổi nội dung trả `409`. Cùng mã run ở RAG và batch vẫn đọc được hai lịch sử riêng. |
| A04 | Kết thúc đến trước bắt đầu vẫn ghép đúng run. RAG chạy thành công nhưng bị chấm `fail`. Nhãn batch đến sau chỉ cập nhật kết quả nghiệp vụ của batch. |

Khi cả bốn ca đạt, pytest in `4 passed`. Nếu có lỗi, `make demo` trả mã thoát khác 0. Để chạy riêng một ca, dùng `uv run --locked pytest -q -s tests/scenarios -k a04`. Xem [biên bản đã chạy](evidence-a01-a04.md) và [tiêu chí nghiệm thu](../../acceptance.md).

### Thử API trên máy

Chạy `make setup` và `make dev` ở gốc repo. Chỉ dùng dữ liệu giả trên `127.0.0.1:8000`. Server dùng chung danh tính `support` / `local-dev` cho mọi người gọi. Chưa có xác thực, phân quyền theo người dùng, giới hạn tần suất hay HTTPS. Lệnh `make dev` tắt access log của Uvicorn để tránh ghi đường dẫn và tham số truy vấn.

1. Mở [Swagger UI](http://127.0.0.1:8000/docs), chọn `POST /v1/events` → **Try it out** → **Execute** với mẫu có sẵn. Lần đầu nhận `201`. Gửi lại nhận `200`.
2. Ở `GET /v1/workloads/{workload_id}/runs/{run_id}`, nhập `rag-chatbot` và `run-001`. Kết quả kỹ thuật là `success`, cả hai nhóm đánh giá đang `pending`.
3. Dán [JSON đánh giá RAG](../../../contracts/events/v1/examples/rag-evaluated.json) vào POST rồi gọi lại GET. Tiêu chí `groundedness` có nhãn `fail` và điểm `0.25`. Mục `events` giữ cả hai sự kiện.

Để thử bằng `curl`, mở terminal thứ hai ở gốc repo. Dùng một server vừa khởi động nếu muốn kiểm tra đúng các mã bên dưới.

```bash
base=http://127.0.0.1:8000/v1
for name in rag-completed batch-completed rag-completed rag-evaluated rag-started; do
    curl -sS -w '\nHTTP %{http_code}\n' -H 'Content-Type: application/json' \
        --data-binary "@contracts/events/v1/examples/$name.json" "$base/events"
done
curl -sS "$base/workloads/rag-chatbot/runs/run-001" | uv run --locked python -m json.tool
curl -sS "$base/workloads/ticket-batch/runs/run-001" | uv run --locked python -m json.tool
```

Năm lượt ghi trả `201`, `201`, `200`, `201`, `201`. RAG có ba sự kiện dù bản kết thúc đến trước bản bắt đầu. Batch có một sự kiện và đang chờ đánh giá. Xem [đặc tả HTTP](specification.md#4-giao-diện-http) và [kiểm thử tích hợp](../../../tests/integration/test_ingest_http.py) để tra trường trả về và các mã lỗi.

### Thử ghi sự kiện vào RAM

Kho triển khai [`EventRepository`](../../../src/reliability/ingest/ports.py). `get_by_key(EventKey)` trả về bản ghi đầu tiên được chấp nhận hoặc `None`. `list_by_run(RunKey)` trả về một tuple theo thứ tự ghi thành công, hoặc `()` nếu chưa có dữ liệu.

Chạy ở gốc repo sau `make setup`. Ví dụ gửi cùng sự kiện hai lần rồi thử thay đổi nội dung nhưng giữ nguyên khóa.

```bash
uv run --locked python - <<'PY'
import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from reliability.ingest.adapters.memory import InMemoryEventRepository
from reliability.ingest.domain import SourceContext
from reliability.ingest.schemas import EventV1


async def main():
    repo = InMemoryEventRepository(max_events=1)
    path = Path("contracts/events/v1/examples/rag-completed.json")
    event = EventV1.model_validate_json(path.read_bytes()).to_domain(SourceContext("support", "lab"))
    for item in (event, event, replace(event, release_id="v2")):
        print(await repo.save(item, received_at=datetime.now(UTC)))
    print(len(await repo.list_by_run(event.run_key)))


asyncio.run(main())
PY
```

Kết quả lần lượt là `created`, `duplicate`, `event_conflict` và `1`. Mỗi lần gọi `save` cần giờ nhận có múi giờ. Kho lưu `received_at` theo UTC và giữ nguyên giờ nhận đầu tiên khi gửi lại.

| Kết quả ghi | Điều kiện |
|---|---|
| `duplicate` | Cùng `EventKey` và cùng nội dung đã chuẩn hóa. Bỏ qua giờ nhận khi so sánh. |
| `event_conflict` | Cùng `EventKey` nhưng nội dung khác. Giữ nguyên bản gốc. |
| `run_conflict` | Khóa sự kiện mới nhưng `task_id` hoặc `release_id` khác sự kiện đầu tiên của cùng `RunKey`, kể cả khi nguồn gửi khác. |
| `capacity_exceeded` | Sự kiện mới hợp lệ nhưng kho đã đủ `max_events`. Mọi bản ghi cũ vẫn còn. |
| `created` | Qua các bước kiểm tra trên. Kho ghi thêm đúng một sự kiện. |

`max_events` giới hạn tổng số sự kiện trong một kho. Mặc định `None` nghĩa là không đặt giới hạn, khi đặt cần dùng số nguyên dương. Các coroutine dùng chung một kho trên cùng vòng lặp `asyncio` có thể ghi đồng thời. Mỗi kho có dữ liệu riêng, các worker không chia sẻ RAM và dữ liệu mất khi khởi động lại tiến trình.

### Tổng hợp một lần chạy

Sau `make setup`, chạy ví dụ sau ở gốc repo. Đọc kết quả ngay khi chatbot trả lời, sau đó đọc lại khi người chấm đã gửi đánh giá.

```bash
uv run --locked python - <<'PY'
import asyncio
from pathlib import Path

from reliability.ingest.adapters.memory import InMemoryEventRepository
from reliability.ingest.application import get_run, ingest_event
from reliability.ingest.domain import SourceContext
from reliability.ingest.schemas import EventV1


async def main():
    repo = InMemoryEventRepository()
    context = SourceContext("support", "lab")
    examples = Path("contracts/events/v1/examples")
    for name in ("rag-completed", "rag-evaluated"):
        body = (examples / f"{name}.json").read_bytes()
        event = EventV1.model_validate_json(body).to_domain(context)
        await ingest_event(repo, event)
        run = await get_run(repo, event.run_key)
        print(run.execution.status, run.ai_quality.status, run.business_outcome.status)
        for metric in run.ai_quality.metrics:
            print(metric.metric_name, metric.label, metric.score)


asyncio.run(main())
PY
```

```text
success pending pending
success recorded pending
groundedness fail 0.25
```

Chatbot thực thi thành công. Người chấm đánh giá câu trả lời thiếu căn cứ. Kết quả nghiệp vụ vẫn đang chờ. [Kiểm thử tích hợp](../../../tests/integration/test_ingest.py) chạy năm JSON của RAG và batch để kiểm tra thêm trường hợp dùng cùng mã run.

`ingest_event(repo, event)` ghi giờ nhận theo UTC và trả kết quả của kho. `get_run(repo, run_key)` trả `None` khi chưa có sự kiện. Mỗi lần đọc, [`aggregate_run`](../../../src/reliability/ingest/aggregation.py) tính lại `RunSummary` từ các bản ghi hiện có. `events` giữ nguyên thứ tự ghi, nguồn, nội dung và giờ nhận để tra lại bằng chứng.

| Thành phần | Cách đọc |
|---|---|
| `execution` | Có bắt đầu và chưa kết thúc thì `running`. Chỉ có đánh giá thì `unknown`. Có kết thúc thì dùng trạng thái và `duration_ms` do nguồn gửi, kể cả khi thiếu sự kiện bắt đầu. |
| `ai_quality` và `business_outcome` | Mỗi nhóm có trạng thái `pending` khi chưa có đánh giá và `recorded` khi đã có bằng chứng. Xem từng phần tử trong `metrics` để biết kết quả. |
| `metrics` | Tách theo tên tiêu chí và phiên bản chấm. Giữ `known`, `unknown` hoặc `not_applicable` cùng dữ liệu tương ứng. Điểm `0` hợp lệ. Chỉ hiển thị nhãn do nguồn cung cấp. |

Thời điểm bắt đầu và kết thúc lấy từ `occurred_at`. Khi nhiều sự kiện nhất quán, dùng giờ bắt đầu sớm nhất và giờ kết thúc muộn nhất. Nếu các sự kiện kết thúc khác trạng thái hoặc thời lượng, `execution.status` là `unknown`, để trống giờ kết thúc và thời lượng.

Với cùng tiêu chí và phiên bản, một nguồn có thể cung cấp điểm và nguồn khác bổ sung nhãn. Nếu có trạng thái, nhãn, điểm hoặc đơn vị mâu thuẫn, chỉ tiêu chí đó chuyển thành `unknown` kèm lý do. Lịch sử vẫn giữ đủ các bản ghi.

## 01.2 · Kết nối PostgreSQL

Chạy `make test-postgres` với Docker để kiểm tra kết nối thật, tái sử dụng kết nối, thay kết nối đã ngắt, giới hạn pool và đóng kết nối cả khi có lỗi. [Hướng dẫn phát triển](../../../CONTRIBUTING.md#kết-nối-postgresql) mô tả cách cấu hình thủ công. Xem [ADR-0004](../../adr/0004-postgresql-connections.md) về vòng đời của engine.

[Migration 0001](../../../migrations/versions/0001_create_ingest_schema.py) tạo `ingest.runs` và `ingest.events`. Cùng lệnh `make test-postgres` kiểm tra nâng cấp lặp, hạ phiên bản, nâng lại và các ràng buộc trên database tạm. Xem [cách chạy Alembic](../../../CONTRIBUTING.md#migration-postgresql) và [ADR-0005](../../adr/0005-ingest-schema.md) về ID, lịch sử và ngày thực thi.

[Adapter PostgreSQL](../../../src/reliability/ingest/adapters/postgres.py) đã dùng chung hợp đồng với kho RAM. Xem [quy tắc ghi đồng thời](../../adr/0006-postgres-event-repository.md) và [số liệu kiểm thử PR11](evidence-pr11-postgres.md). API vẫn ghi vào RAM. Bước tiếp theo là kết nối FastAPI và kiểm thử dữ liệu sau khi khởi động lại.

## Mẫu thiết kế · Ports and Adapters

```mermaid
flowchart TD
    A["Trợ lý hỏi đáp RAG"] --> X["Adapter bằng chứng"]
    B["Mô hình phân loại theo lô"] --> Y["Adapter kết quả theo mẫu"]
    C["Agent gọi công cụ"] --> Z["Adapter trạng thái tác vụ"]
    X --> P["Giao diện nhận sự kiện"]
    Y --> P
    Z --> P
    P --> V["Xác thực, kiểm tra phiên bản, loại trùng"]
    V --> R["Lõi lưu lần chạy và kết quả"]
    R --> Q["Tra cứu theo ứng dụng và release"]
```

Mỗi adapter biết cách lấy bằng chứng của ứng dụng mình. Lõi chung biết cách nhận, kiểm tra và truy vấn. Khi bỏ toàn bộ adapter đơn hàng, chức năng cốt lõi và hai bộ ví dụ còn lại vẫn phải hoạt động.

## Phạm vi công việc

| Thứ tự | Việc sẽ làm | Xem xét độc lập khi |
|---|---|---|
| 01.0 | Thiết lập Python, application factory, kiểm thử cơ bản và CI | Cài từ lockfile, mở Swagger và chạy ứng dụng từ wheel trong môi trường sạch |
| 01.1 | Định nghĩa một sự kiện có phiên bản và API nhận, đọc theo mã lần chạy. Dùng dữ liệu giả và bộ nhớ tạm | Cùng giao diện nhận được RAG và phân loại batch. Không bắt buộc công cụ, HTTP của workload hoặc giao dịch |
| 01.2 | Thêm PostgreSQL, migration, quy tắc ghi lặp, sự kiện đến muộn và lịch sử nhãn | Khởi động lại vẫn truy ra đúng dữ liệu và không đếm trùng |
| 01.3 | Lập ba bộ dữ liệu mẫu cho RAG, phân loại và agent. Xác định kết quả theo chính sách từng tác vụ | Cùng lõi truy vấn được cả ba, kể cả khi chỉ có điểm số hoặc chưa có nhãn |
| 01.4 | Thêm health, readiness, mã yêu cầu, log tối thiểu, Docker và Compose | Phân biệt mất kho dữ liệu với tiến trình ngừng chạy |
| 01.5 | Kiểm thử hợp đồng, dữ liệu sai, cách ly ứng dụng và image trên CI | Chạy lặp ở môi trường sạch. Có image Reliability API cho Phase 02 |

**Giới hạn** · Phase 01 dùng kết quả mẫu đã biết để chốt hợp đồng và tính toàn vẹn dữ liệu. Phase 04 mới đánh giá bằng model thật. Chưa cần xây hệ thống bán hàng, bắt buộc cài SDK vào ứng dụng khách, chạy GPU hay cấp quyền AWS.

## Bàn giao và nghiệm thu

- [x] Có hợp đồng sự kiện phiên bản đầu, từ điển trường, quy tắc từ chối và ví dụ hợp lệ cho ba loại workload.
- [x] Tách sự kiện của từng ứng dụng ngay cả khi dùng trùng mã lần chạy. Tách trạng thái thực thi, điểm số và kết quả nghiệp vụ.
- [ ] Gửi lại cùng sự kiện không tăng mẫu số. Nhãn đến sau vẫn liên kết đúng phiên bản, không ghi đè mất lịch sử.
- [ ] Không có tên ngành, trạng thái đơn, một nhà cung cấp model hoặc một framework agent bắt buộc trong API.
- [ ] Reliability API có thể đóng gói và kiểm tra độc lập với workload nguồn.

---

[← Phase 00](../00-scope/README.md) · [Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md) · [Phase 02 →](../02-aws/README.md)
