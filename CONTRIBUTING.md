# Phát triển AI Reliability Platform

Đọc [kiến trúc](docs/architecture.md) và [mốc đang làm](docs/roadmap.md) trước khi chọn một ca trong [bộ nghiệm thu](docs/acceptance.md). Giữ một PR đủ nhỏ để người review kiểm tra được hành vi và bằng chứng đi kèm.

## Môi trường từ Phase 01.0

Chạy ở gốc repo với Git, GNU Make và uv. Dùng Python 3.13, uv có thể cài interpreter nếu máy chưa có. Dữ liệu giả là đủ cho các bài đầu.

| Lệnh | Khi dùng |
|---|---|
| `make setup` | Cài package và nhóm dev từ `uv.lock` vào `.venv`. |
| `make dev` | Chạy FastAPI tại `127.0.0.1:8000` và tự tải lại khi sửa mã nguồn. |
| `make demo` | Chạy [A01–A04](docs/phases/01-core/evidence-a01-a04.md) qua HTTP trên cổng tạm của máy và in kết quả từng ca. Tự dừng sau khi thử. Các ca này cũng chạy trong `make check`. |
| `make format` | Áp dụng định dạng Ruff cho source và test. |
| `make lint` | Kiểm tra quy tắc Ruff. |
| `make typecheck` | Chạy mypy strict. |
| `make test` | Chạy toàn bộ pytest. Dùng `uv run --locked pytest -k tên_test` để chọn một nhóm khi phát triển. |
| `make export-contracts` | Sinh lại [JSON Schema v1](contracts/events/v1/event.schema.json) sau khi thay đổi model đầu vào. Review và commit schema cùng code. |
| `make check` | Kiểm tra định dạng, lint, kiểu dữ liệu và test, không sửa source. |
| `make build` | Tạo wheel tại `dist/` và kiểm tra import từ bản đã đóng gói. |

Khi thêm thư viện, dùng `uv add` cho runtime hoặc `uv add --dev` cho công cụ phát triển. Nếu sửa trực tiếp khai báo dependency, chạy `uv lock`. Review cả `pyproject.toml` và `uv.lock`. Khi `make setup` báo lockfile cũ, kiểm tra lại thay đổi dependency trước khi cập nhật.

Khi sửa [Event Contract v1](contracts/events/v1/README.md), chạy `uv run --locked pytest tests/unit/ingest tests/contract`. Test kiểm tra cả ví dụ hợp lệ, dữ liệu sai và sự đồng bộ của schema đã commit. CI chỉ kiểm tra, không tự ghi lại schema.

## Thêm tính năng theo từng bước

Ví dụ cho [01.1 · nhận sự kiện](docs/phases/01-core/specification.md), triển khai theo [ADR-0001](docs/adr/0001-modular-monolith.md).

1. Chọn một hành vi có thể kiểm chứng. Ví dụ, gửi lại cùng sự kiện phải giữ nguyên số bản ghi. Viết test tái hiện bằng dữ liệu giả.
2. Đặt quy tắc trong `src/reliability/ingest/domain.py`. Viết use case trong `application.py`, mô tả thao tác lưu cần dùng trong `ports.py`.
3. Thêm repository trong `ingest/adapters/memory.py`. Chuyển đổi dữ liệu HTTP tại `ingest/schemas.py` và `ingest/api.py`. Kết nối chúng ở `reliability.api.app.create_app`.
4. Kiểm tra lại cả nhánh lỗi. Với cùng ID nhưng nội dung khác, API cần từ chối xung đột và giữ nguyên bản ghi cũ.
5. Cập nhật tài liệu sử dụng, ví dụ và ca nghiệm thu liên quan. Tạo thư mục khi có mã hoặc dữ liệu cần đặt vào đó.

Đặt kiểm thử logic thuần trong `tests/unit/`, kiểm thử nhiều thành phần trong `tests/integration/`, hợp đồng công khai trong `tests/contract/` và diễn tập xuyên dịch vụ trong `tests/scenarios/`. `tests/architecture/` dành cho kiểm thử ranh giới phụ thuộc khi các module xuất hiện.

## Trước khi mở pull request

- Chạy `make check` và `make build` cho thay đổi Python. Nêu rõ ca đã chạy, kết quả và phần chưa kiểm chứng. Với tài liệu, kiểm tra liên kết tương đối, hình và sơ đồ bị ảnh hưởng.
- Dùng tiếng Anh cho identifier, docstring, thông báo lỗi trong code và commit. Viết tài liệu thiết kế và giải thích nghiệp vụ bằng tiếng Việt.
- Dùng Conventional Commits, ví dụ `feat(ingest): accept versioned events`. Mô tả PR nêu hành vi, cách kiểm tra và giới hạn của thay đổi.
- Với quyết định kiến trúc quan trọng, thêm ADR đánh số tiếp theo trong `docs/adr/`, ghi bối cảnh, quyết định và hệ quả. Liên kết từ tài liệu kiến trúc.
- Chỉ đưa dữ liệu giả hoặc đã lọc vào ví dụ, log và bằng chứng. Giữ thông tin xác thực, dữ liệu cá nhân và tệp môi trường ở ngoài Git.
