# Event Contract v1

[Đặc tả 01.1](../../../docs/phases/01-core/specification.md) · [JSON Schema](event.schema.json) · [Mã kiểm tra đầu vào](../../../src/reliability/ingest/schemas.py) · [Domain](../../../src/reliability/ingest/domain.py)

Mỗi JSON mô tả **một sự kiện của một lần chạy**. Một tác vụ có thể phải chạy lại nhiều lần. Khi retry, giữ `task_id` và cấp `run_id` mới. Khi gửi lại cùng sự kiện, giữ nguyên `event_id` và nội dung.

## Chạy thử ở gốc repo

```bash
make setup
uv run --locked python - <<'PY'
from pathlib import Path
from reliability.ingest.domain import SourceContext
from reliability.ingest.schemas import EventV1

context = SourceContext(project_id="support", source_id="lab")
for path in sorted(Path("contracts/events/v1/examples").glob("*.json")):
    event = EventV1.model_validate_json(path.read_bytes()).to_domain(context)
    print(path.name, event.run_key, event.execution, event.evaluation)
PY
```

`EventV1.model_validate_json` kiểm tra JSON và báo `pydantic.ValidationError` nếu dữ liệu sai. Với dictionary đã đọc, dùng `EventV1.model_validate`. Phương thức `to_domain(context)` gắn danh tính do nơi nhận cung cấp và tạo một `Event` bất biến. Khi khởi tạo trực tiếp đối tượng domain, dữ liệu vi phạm quy tắc nghiệp vụ gây `ValueError`.

## Đọc ba ví dụ

| Workload | Các sự kiện theo thứ tự xảy ra | Ý nghĩa |
|---|---|---|
| RAG | [Bắt đầu](examples/rag-started.json) → [Kết thúc](examples/rag-completed.json) → [Đánh giá](examples/rag-evaluated.json) | Chạy thành công trong 1.250 ms. Sau đó người chấm đánh giá câu trả lời thiếu căn cứ, điểm 0,25 và nhãn `fail`. |
| Batch | [Kết thúc](examples/batch-completed.json) → [Đánh giá](examples/batch-evaluated.json) | Một ticket được xử lý trong 8 ms. Ngày hôm sau, hệ thống bên ngoài xác nhận ticket đã được chuyển đúng hạn. |
| Agent đặt lịch | [Hết thời gian chờ](examples/agent-timeout.json) → [Lần thử lại](examples/agent-retry-completed.json) | Tác vụ `appointment-017` có hai lần chạy. Lần sau thành công kỹ thuật. Việc đặt lịch vẫn cần xác nhận riêng. Các sự kiện đều giả lập. |

Ba workload dùng chung `run-001`. Khóa lần chạy `(project_id, workload_id, run_id)` phân biệt chúng. Khóa sự kiện `(project_id, source_id, event_id)` phân biệt các nguồn gửi. Khi agent thử lại, `run_id` đổi thành `run-002` và `event_id` cũng đổi. Khi chỉ gửi lại cùng một sự kiện, giữ cả hai ID. Dùng `make demo` để [kiểm tra hai tình huống qua HTTP](../../../docs/phases/01-core/README.md#diễn-tập-qua-http).

## Các trường chung bắt buộc

| Trường | Ý nghĩa |
|---|---|
| `schema_version` | Số nguyên `1`, phiên bản hợp đồng. |
| `event_id` | Mã sự kiện duy nhất trong phạm vi project và nguồn gửi. |
| `event_type` | Một trong ba loại ở bảng dưới. |
| `workload_id` | Loại công việc được đo, chẳng hạn `rag-chatbot`. |
| `release_id` | Phiên bản hệ thống thực thi tác vụ. |
| `task_id` | Mã tác vụ nghiệp vụ, ví dụ một câu hỏi hoặc một mẫu trong lô. |
| `run_id` | Mã của một lần thực thi. |
| `occurred_at` | Thời điểm sự kiện xảy ra, độc lập với thời điểm nhận. |

Các ID là chuỗi có ít nhất một ký tự khác khoảng trắng. Thời điểm dùng chuỗi RFC 3339 có `Z` hoặc độ lệch như `+07:00`, tối đa sáu chữ số phần giây để giữ nguyên độ chính xác của `datetime`. Giá trị được chuẩn hóa về UTC.

JSON chỉ nhận các trường đã khai báo, kể cả trong đối tượng lồng nhau. `project_id`, `source_id` và `received_at` thuộc phía tiếp nhận. Định danh nguồn trong ví dụ là dữ liệu giả. Phần xác thực và ghi thời điểm nhận nằm ngoài hợp đồng đầu vào.

## Dữ liệu riêng của từng loại

| `event_type` | Trường bổ sung |
|---|---|
| `run.started` | Chỉ có các trường chung. |
| `run.completed` | Bắt buộc có `execution` với `status` thuộc `success`, `error`, `timeout`, `cancelled` và `duration_ms` là số nguyên không âm. |
| `evaluation.recorded` | Bắt buộc có `evaluation` mô tả một tiêu chí đánh giá. |

### Nội dung của `evaluation`

| Trường bắt buộc | Ý nghĩa |
|---|---|
| `kind` | `ai_quality` đo chất lượng đầu ra AI. `business_outcome` đo kết quả nghiệp vụ. |
| `metric_name` | Tên tiêu chí do đội tích hợp khai báo. |
| `evaluator_version` | Phiên bản cách chấm áp dụng cho lần đánh giá này. |
| `source` | Nguồn đối chiếu gồm `ground_truth`, `rule`, `external`, `human` hoặc `model`. Phân biệt với `source_id` của bên gửi. |
| `evaluated_at` | Thời điểm đánh giá, cùng quy ước thời gian với `occurred_at`. |
| `status` | Tình trạng bằng chứng, quyết định các trường kết quả bên dưới. |

| `status` | Dữ liệu kết quả |
|---|---|
| `known` | Có `label`, cặp `score` và `unit`, hoặc cả hai cách biểu diễn. Điểm phải hữu hạn. `0` là điểm hợp lệ. Từng tiêu chí tự quy định thang điểm. |
| `unknown` | Bắt buộc có `reason` giải thích vì sao chưa thể kết luận. Bỏ `score`, `unit` và `label`. |
| `not_applicable` | Tiêu chí không áp dụng. Bỏ `score`, `unit` và `label`. |

`reason` là tùy chọn với hai trạng thái còn lại. Các trường mô tả dạng chuỗi phải có nội dung. Khi chưa có đánh giá, chỉ gửi sự kiện thực thi. Bước [tổng hợp lần chạy](../../../docs/phases/01-core/README.md#tổng-hợp-một-lần-chạy) suy ra `pending` cho nhóm chưa có đánh giá. Trường `evaluation.status` trong JSON đầu vào chỉ nhận ba giá trị trong bảng.

## Ví dụ dữ liệu bị từ chối

Các đoạn sau minh họa phần thay đổi trên một JSON hợp lệ.

| Thay đổi | Lý do |
|---|---|
| `"schema_version": true` | Boolean không phải số nguyên phiên bản. |
| `"occurred_at": "2026-12-29T10:00:00"` | Thiếu múi giờ. |
| `"execution": {"status": "success", "duration_ms": -1}` | Thời lượng âm. |
| Thêm `"score": 0` vào đánh giá batch mẫu | Thiếu `unit` dù đã có nhãn. |
| Thay `"status": "known"` bằng `"status": "unknown"` trong đánh giá RAG mẫu | Thiếu lý do và còn chứa kết quả. |

## Duy trì hợp đồng

Chạy `make export-contracts` để sinh lại `event.schema.json` từ Pydantic. Khi dùng công cụ bên ngoài, chọn JSON Schema Draft 2020-12 và bật kiểm tra định dạng `date-time`. Python còn kiểm tra kiểu số nguyên đầu vào và khả năng biểu diễn thời điểm trong UTC.

Chạy `make check` để đối chiếu schema đã lưu với model và thử các payload bằng cả Pydantic lẫn trình kiểm tra JSON Schema. Thêm ví dụ khi mở rộng hợp đồng. Thay đổi kiểu dữ liệu, đơn vị hoặc ý nghĩa của trường cần phiên bản mới.
