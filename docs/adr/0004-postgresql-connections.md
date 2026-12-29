# ADR-0004 · Quản lý kết nối PostgreSQL

**Trạng thái** · Đã chọn cho Phase 01.2

## Bối cảnh

Kho RAM ở 01.1 chỉ tồn tại trong một tiến trình. Để nhiều worker có thể đọc cùng lịch sử sau khi khởi động lại, nền tảng cần kho lưu bền vững. Bước đầu là quản lý kết nối độc lập với hợp đồng sự kiện và các quy tắc của `ingest`.

## Quyết định

- Dùng PostgreSQL 16, SQLAlchemy Core bất đồng bộ và driver `asyncpg`. Các adapter dùng chung [cách tạo engine](../../src/reliability/database/engine.py). SQL và cách ánh xạ bản ghi thuộc module sở hữu dữ liệu. Domain và use case tiếp tục dùng [port lưu trữ](../../src/reliability/ingest/ports.py).
- [DatabaseSettings](../../src/reliability/config.py) đọc cấu hình khi được khởi tạo. URL được che trong biểu diễn và lỗi cấu hình. Tắt SQL echo và ẩn tham số truy vấn.
- Mỗi engine sở hữu một pool. Tạo engine khi bắt đầu vòng đời sử dụng, mượn kết nối cho từng thao tác rồi trả lại bằng `async with`. Kiểm tra kết nối cũ trước khi cấp lại. Đặt riêng thời gian chờ mượn kết nối và thời gian mở kết nối mới.
- Ưu tiên `async with database_engine(settings)` để thu hồi pool cả khi xảy ra lỗi. Nếu dùng trực tiếp `create_database_engine(settings)`, bên gọi đóng các kết nối đã mượn rồi gọi `await engine.dispose()`.

## Hệ quả và cách kiểm chứng

Khởi tạo engine chưa mở kết nối. Lỗi mạng có thể xuất hiện ở lần mượn đầu tiên. Việc kiểm tra trước khi cấp lại kết nối cũ tốn thêm một lượt trao đổi và không đảm bảo một transaction đang chạy sẽ thành công. Dung lượng tối đa tính cho từng engine, nên cần cộng giới hạn của tất cả worker khi triển khai.

Chạy `make check` cho cấu hình và các trường hợp kết nối bị từ chối hoặc quá hạn. Chạy `make test-postgres` để kiểm tra [vòng đời pool](../../tests/integration/test_database.py) trên máy chủ tạm. Xem [hướng dẫn cấu hình](../../CONTRIBUTING.md#kết-nối-postgresql).

PR9 chỉ cung cấp kết nối. Migration, adapter lưu sự kiện và việc cấp engine cho FastAPI thuộc các bước tiếp theo của 01.2. Khi đó mới có thể kiểm chứng dữ liệu sau khi khởi động lại.
