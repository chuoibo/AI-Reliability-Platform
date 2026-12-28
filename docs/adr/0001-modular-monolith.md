# ADR-0001 · Một ứng dụng, chia module theo tính năng

**Trạng thái** · Đã chọn cho Phase 01.0

## Bối cảnh

RAG, phân loại batch và agent cần dùng chung đường nhận sự kiện. Khi chuyển từ bộ nhớ sang PostgreSQL ở 01.2, cách xác định một sự kiện trùng phải giữ nguyên. Đội phát triển cũng cần có thể chạy kiểm thử nghiệp vụ mà không cần khởi động database.

## Quyết định

Dùng **modular monolith**. Một ứng dụng FastAPI triển khai các tính năng trong cùng package `reliability`. Tổ chức theo tính năng (vertical slice), áp dụng Ports and Adapters bên trong từng module. Chỉ thêm thành phần khi có hành vi cần triển khai.

Ví dụ dưới đây mô tả chiều phụ thuộc của `ingest` từ 01.1. Mũi tên liền chỉ chiều import. Mũi tên nét đứt chỉ quan hệ triển khai giao diện.

```mermaid
flowchart LR
    F["api/app.py · create_app"] --> H["ingest/api.py · HTTP"]
    F --> A["ingest/adapters/memory.py"]
    F --> U["ingest/application.py"]
    H --> S["ingest/schemas.py · Pydantic"]
    H --> U
    U --> D["ingest/domain.py"]
    U --> P["ingest/ports.py · Protocol"]
    P --> D
    A -.-> P
    B["ingest/adapters/postgres.py · 01.2"] -.-> P
```

| Thành phần | Trách nhiệm |
|---|---|
| Domain | Kiểu dữ liệu và quy tắc nghiệp vụ dùng Python thuần. Độc lập với HTTP, ORM và SDK nhà cung cấp. |
| Application | Điều phối use case. Nhận dependency qua tham số, trả kết quả nghiệp vụ để adapter chuyển sang HTTP hoặc giao thức khác. |
| Ports | Dùng `typing.Protocol` mô tả thao tác mà use case cần. Ví dụ, lưu sự kiện một cách nguyên tử và trả về kết quả mới, trùng hoặc xung đột. |
| Adapters | Router chuyển đổi request và response. Repository hiện thực thao tác lưu trữ. Kiểu dữ liệu của framework dừng tại adapter. |
| Application factory | `create_app()` chọn implementation, truyền dependency và gắn router. Mỗi lần tạo ứng dụng có trạng thái riêng. |

Module khác chỉ sử dụng giao diện công khai của tính năng, không truy cập bảng hay adapter nội bộ. Tách adapter tích hợp ứng dụng ngoài ở `adapters/` khỏi adapter lưu trữ bên trong từng module. Package `reliability` không import từ `examples/`, `tests/` hoặc `adapters/` ở gốc repo.

## Hệ quả và cách kiểm chứng

- Một PR tính năng có thể thay đổi router, use case và test cùng nhau. Việc giữ ranh giới phụ thuộc cần được kiểm tra khi review.
- Khi có nhiều cách chấm điểm hoặc tính chi phí, chọn chiến lược (Strategy) qua một giao diện nhỏ. Tránh tạo lớp cơ sở chung cho các nghiệp vụ chưa có điểm chung.
- Với `ingest`, chạy cùng ca kiểm thử lưu trữ trên bộ nhớ và PostgreSQL khi có cả hai adapter. Thay kho lưu phải giữ nguyên kết quả của [các ca A01–A04](../acceptance.md).
- Chỉ tách dịch vụ khi có số liệu về tải, yêu cầu cô lập lỗi hoặc phân quyền riêng. Trước đó, các module dùng chung vòng đời phát hành.
