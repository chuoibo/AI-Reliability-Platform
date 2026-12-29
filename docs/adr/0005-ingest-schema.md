# ADR-0005 · Lưu lần chạy và lịch sử sự kiện trong PostgreSQL

**Trạng thái** · Đã áp dụng cho schema của Phase 01.2. API vẫn dùng RAM.

## Bối cảnh

[Event Contract v1](../../contracts/events/v1/README.md) cho phép một tác vụ có nhiều lần chạy, nhiều nguồn cùng gửi bằng chứng cho một lần chạy và sự kiện đến sai thứ tự. Hệ thống cần tra đúng lịch sử dù nguồn gửi lại cùng sự kiện hoặc bổ sung nhãn vào ngày hôm sau.

## Quyết định

Module `ingest` sở hữu hai [bảng SQLAlchemy Core](../../src/reliability/ingest/adapters/tables.py) trong schema cùng tên. [Revision 0001](../../migrations/versions/0001_create_ingest_schema.py) định nghĩa DDL độc lập với mã bảng đang phát triển.

| Bảng | Định danh nghiệp vụ | Dữ liệu lưu một lần |
|---|---|---|
| `ingest.runs` | `project_id`, `workload_id`, `run_id` | `task_id`, `release_id` và các mốc thực thi |
| `ingest.events` | `project_id`, `source_id`, `event_id` | Phiên bản hợp đồng, loại sự kiện, thứ tự ghi, giờ xảy ra, giờ nhận và payload |

Một run có thể giữ nhiều event. Khóa ngoại `(project_key, workload_key, run_key)` tham chiếu khóa chính của `runs`. PostgreSQL từ chối sự kiện thiếu run tương ứng và chặn xóa run đang có sự kiện. Các ID project, workload và run gốc được đọc qua quan hệ này. Khóa sự kiện vẫn duy nhất trong từng nguồn của project, kể cả khi bên gửi đổi run.

### Định danh và chỉ mục

ID v1 có thể dài hơn [giới hạn một phần tử B-tree](https://www.postgresql.org/docs/16/btree-intro.html). [StorageID](../../src/reliability/ingest/adapters/types.py) giữ nguyên byte UTF-8 trong `BYTEA`, kể cả NUL và các cách biểu diễn Unicode khác nhau. PostgreSQL tạo từng cột `*_key` bằng [`sha256`](https://www.postgresql.org/docs/16/functions-binarystring.html) trên byte tương ứng. Mỗi khóa dài 32 byte, độc lập với độ dài ID. Các ID gốc vẫn là căn cứ đối chiếu.

[Repository](0006-postgres-event-repository.md) so khớp ID gốc sau khi tra khóa, kể cả lúc kiểm tra bản ghi trùng. Nếu hai ID khác nhau cho cùng khóa, dừng thao tác và báo lỗi lưu trữ, tránh trả dữ liệu của ID khác. Chi phí của lựa chọn này là thêm dung lượng cho các cột khóa và thêm bước giải mã khi đọc ID bằng SQL trực tiếp.

### Thời gian và lịch sử

`occurred_at` ghi lúc sự kiện xảy ra, `received_at` ghi lần nhận đầu tiên. Các mốc dùng `TIMESTAMPTZ` và được trao đổi theo UTC. `write_sequence` là số nguyên dương duy nhất trong từng run. Đọc lịch sử theo thứ tự này kể cả khi hai thời điểm nhận trùng nhau hoặc đồng hồ lệch.

`run_at` được PostgreSQL tính bằng `COALESCE(first_started_at, last_completed_at)`. Ví dụ một run bắt đầu lúc 23 giờ 59 ngày 28, kết thúc ngày 29 và được chấm ngày 30 theo UTC.

| Thông tin đã nhận | Ngày dùng để lọc |
|---|---|
| Chỉ có đánh giá | `NULL`, chưa biết ngày chạy |
| Có thêm sự kiện kết thúc | Ngày 29 |
| Sự kiện bắt đầu đến muộn | Ngày 28 |
| Bổ sung một đánh giá nữa | Vẫn là ngày 28 |

Hai chỉ mục trên `runs` bắt đầu bằng project và workload. Một chỉ mục thêm release trước cặp `(run_at, run_key)`. Cặp này cho thứ tự xác định khi nhiều lần chạy có cùng giờ. Ràng buộc duy nhất trên khóa run và `write_sequence` cũng hỗ trợ đọc lịch sử.

### Payload và tính toàn vẹn

`payload` là JSONB. `run.started` lưu `{}`. Hai loại còn lại chứa đúng một object `execution` hoặc `evaluation`. Ràng buộc SQL kiểm tra phiên bản, loại sự kiện, cấu trúc ngoài, độ dài ID khác 0 và thứ tự ghi hợp lệ. Domain và Pydantic kiểm tra chuỗi trắng, trường bên trong, điểm, đơn vị, nhãn và thời gian.

Vì [JSONB loại ký tự NUL](https://www.postgresql.org/docs/16/datatype-json.html), `EventPayload` đổi `~` thành `~0` trước khi đổi NUL thành `~1` trong khóa và giá trị chuỗi. Khi đọc, giải mã theo thứ tự ngược lại. Truy vấn SQL thô thấy dạng lưu trữ này. Trạng thái thực thi, chất lượng AI và kết quả nghiệp vụ vẫn được [tổng hợp riêng](../../src/reliability/ingest/aggregation.py).

## Trách nhiệm khi tích hợp

- Repository khóa dòng run có sẵn trong transaction, kiểm tra task và release, cấp thứ tự ghi, thêm sự kiện và cập nhật giờ bắt đầu sớm nhất, giờ kết thúc muộn nhất. Chỉ hai cột này quyết định `run_at`. Việc ghi event riêng lẻ bằng SQL không tự cập nhật chúng.
- Repository giữ lịch sử bằng cách chỉ thêm event. Dữ liệu gửi lại cùng khóa cần so nội dung chuẩn hóa để phân biệt bản lặp và xung đột. Một nhãn mới có ID mới. Ràng buộc khóa duy nhất tự nó chưa thực hiện các quy tắc này.
- API chưa kết nối hai bảng. Cần kiểm chứng lọc theo thời gian và phục hồi sau restart ở các bước tiếp theo.

## Kiểm chứng

Chạy `make test-postgres` theo [hướng dẫn migration](../../CONTRIBUTING.md#migration-postgresql). [Kiểm thử Alembic](../../tests/integration/test_migrations.py) chạy nâng cấp lặp, phát hiện index bị xóa, hạ về base và nâng lại. [Kiểm thử schema](../../tests/integration/test_ingest_schema.py) kiểm tra trực tiếp kiểu cột, khóa, dữ liệu hợp lệ và các trường hợp PostgreSQL phải từ chối.
