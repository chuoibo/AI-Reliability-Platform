# Phase 01 · Lõi nền tảng và hợp đồng tích hợp

![Kiểm tra và đối chiếu thông tin từ hai nguồn](../../figures/investigation.webp)

**Mục tiêu** · Một nhóm tích hợp gửi kết quả từ các hệ thống AI rất khác nhau đến cùng một Reliability API. Người vận hành tìm lại được lần chạy, phiên bản, kết quả, nguồn đánh giá và dữ liệu còn thiếu.

**Đọc trước khi code** · [Đặc tả bản đầu](specification.md) · [Các nghiệp vụ tham chiếu](../../workloads.md) · [Ca nghiệm thu A01–A04](../../acceptance.md)

## 01.0 · Nền móng ứng dụng

[Application factory](../../../src/reliability/api/app.py) khởi tạo FastAPI riêng cho từng server hoặc test. [Các kiểm thử tích hợp](../../../tests/integration/test_app.py) kiểm tra phiên bản trong OpenAPI, liên kết từ Swagger UI và việc cách ly trạng thái giữa hai app. Xem [hướng dẫn phát triển](../../../CONTRIBUTING.md) để chạy hoặc đóng gói.

Mốc 01.0 kiểm tra khả năng chạy ứng dụng. Các ca A01–A04 cần đường ghi, đọc và dữ liệu mẫu từ những mốc tiếp theo.

## 01.1 · Hợp đồng và tiếp nhận sự kiện

[Event Contract v1](../../../contracts/events/v1/README.md) mô tả ba loại sự kiện, các trường bắt buộc và cách thử với năm JSON mẫu. [Domain](../../../src/reliability/ingest/domain.py) kiểm tra quy tắc cho một sự kiện. [Pydantic](../../../src/reliability/ingest/schemas.py) kiểm tra dữ liệu đầu vào và chuyển sang domain với danh tính do bên nhận cung cấp.

[Kho RAM](../../../src/reliability/ingest/adapters/memory.py) triển khai [`EventRepository`](../../../src/reliability/ingest/ports.py). `get_by_key(EventKey)` trả về bản ghi đầu tiên được chấp nhận hoặc `None`. `list_by_run(RunKey)` trả về một tuple theo thứ tự ghi thành công, kể cả khi sự kiện kết thúc đến trước sự kiện bắt đầu. Nếu chưa có dữ liệu, kết quả là `()`. Bước tổng hợp trạng thái lần chạy và các endpoint HTTP sẽ được bổ sung sau.

### Thử ghi sự kiện vào RAM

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

- [ ] Có hợp đồng sự kiện phiên bản đầu, từ điển trường, quy tắc từ chối và ví dụ hợp lệ cho ba loại workload.
- [ ] Tách sự kiện của từng ứng dụng ngay cả khi dùng trùng mã lần chạy. Tách trạng thái thực thi, điểm số và kết quả nghiệp vụ.
- [ ] Gửi lại cùng sự kiện không tăng mẫu số. Nhãn đến sau vẫn liên kết đúng phiên bản, không ghi đè mất lịch sử.
- [ ] Không có tên ngành, trạng thái đơn, một nhà cung cấp model hoặc một framework agent bắt buộc trong API.
- [ ] Reliability API có thể đóng gói và kiểm tra độc lập với workload nguồn.

---

[← Phase 00](../00-scope/README.md) · [Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md) · [Phase 02 →](../02-aws/README.md)
