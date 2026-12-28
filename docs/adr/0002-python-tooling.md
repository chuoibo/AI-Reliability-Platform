# ADR-0002 · Môi trường Python và quy trình kiểm tra

**Trạng thái** · Đã chọn cho Phase 01.0

## Bối cảnh

Một repo sẽ chứa backend, ví dụ tích hợp, hạ tầng và giao diện web. Cần phát hiện sớm trường hợp test chạy được trong thư mục làm việc nhưng package cài từ wheel lại thiếu mã.

## Quyết định

- Dùng Python 3.13 và một project uv ở gốc repo. `.python-version` chọn phiên bản cho môi trường phát triển. `pyproject.toml` khai báo phiên bản Python hỗ trợ, dependency và cấu hình công cụ.
- Hatchling đóng gói `src/reliability/` thành wheel của distribution `ai-reliability-platform`. Test import `reliability` qua package đã cài. Giữ `src/` ngoài đường dẫn import thủ công.
- Tách thư viện chạy ứng dụng khỏi nhóm `dev`. Commit `uv.lock` cùng mọi thay đổi dependency. Dùng `uv sync --locked` để phát hiện cấu hình và lockfile lệch nhau.
- Make cung cấp cùng lệnh cho máy phát triển và GitHub Actions. Ruff kiểm tra format và lint, mypy chạy ở chế độ strict, pytest và HTTPX kiểm tra API. Bước build kiểm tra wheel trong môi trường riêng.

## Hệ quả

Người đóng góp cần uv và GNU Make. Khi đổi dòng Python, cập nhật ràng buộc package, phiên bản môi trường, lockfile và chạy lại toàn bộ kiểm tra. CI cho pull request chỉ cần quyền đọc mã nguồn. Build image và quyền triển khai được xử lý ở các mốc sau trong [kế hoạch delivery](../delivery.md).
