# Quy ước cho coding agent

- Đọc `docs/roadmap.md`, đặc tả của phase đang làm và `CONTRIBUTING.md`. Giữ thay đổi trong phạm vi tính năng được giao. Phân biệt kế hoạch với kết quả đã chạy.
- Đặt mã Python trong `src/reliability/` theo tính năng. Xem `docs/adr/0001-modular-monolith.md`. Domain dùng Python thuần. Use case nhận port qua tham số. Kết nối router và adapter tại `reliability.api.app.create_app`.
- Gọi module khác qua giao diện công khai. Không import từ `tests/`, `examples/` hoặc `adapters/` ở gốc vào package. Chỉ tạo thư mục khi có nội dung.
- Một task có thể có nhiều run. Retry tạo run mới, gửi lại cùng event không tăng số tác vụ. Giữ riêng trạng thái kỹ thuật, chất lượng và kết quả nghiệp vụ. Thiếu nhãn thì ghi chờ hoặc chưa rõ.
- Dùng dữ liệu giả khi phát triển. Không ghi secret, thông tin cá nhân hay prompt thô vào log hoặc repo. Giữ agent điều tra ở chế độ chỉ đọc.
- Viết test cho hành vi thay đổi. Từ Phase 01.0 dùng `make setup`, `make check` và `make build` ở gốc repo để kiểm tra thay đổi Python. Báo rõ bước nào chưa xác minh. Khi đổi dependency, cập nhật cả `uv.lock`.
