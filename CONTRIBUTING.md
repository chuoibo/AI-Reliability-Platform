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
| `make test` | Chạy các ca pytest không cần Docker. Dùng `uv run --locked pytest -k tên_test` để chọn một nhóm khi phát triển. |
| `make test-postgres` | Kiểm tra pool, migration, schema, hợp đồng repository, ghi đồng thời và số câu SQL trên PostgreSQL 16 tạm. Cần Docker đang chạy. |
| `make explain-postgres` | Xem kế hoạch thực thi ba truy vấn trên 100.000 sự kiện giả. Cần Docker. |
| `make benchmark-postgres` | Đo tải repository trên database tạm và kiểm tra dữ liệu sau từng lượt. Dành vài phút trên máy ít tải, cần Docker. |
| `make db-history` | Xem lịch sử các revision trong repo, dùng được khi chưa cấu hình database. |
| `make db-current` | Xem revision hiện tại của database đã cấu hình. |
| `make db-upgrade` | Áp dụng các migration còn thiếu đến `head` trên database đã cấu hình. |
| `make db-check` | So sánh schema `ingest` với metadata hiện tại bằng Alembic. |
| `make export-contracts` | Sinh lại [JSON Schema v1](contracts/events/v1/event.schema.json) sau khi thay đổi model đầu vào. Review và commit schema cùng code. |
| `make check` | Kiểm tra định dạng, lint, kiểu dữ liệu và `make test`. Không cần Docker. |
| `make build` | Tạo wheel tại `dist/` và kiểm tra import từ bản đã đóng gói. |

Khi thêm thư viện, dùng `uv add` cho runtime hoặc `uv add --dev` cho công cụ phát triển. Nếu sửa trực tiếp khai báo dependency, chạy `uv lock`. Review cả `pyproject.toml` và `uv.lock`. Khi `make setup` báo lockfile cũ, kiểm tra lại thay đổi dependency trước khi cập nhật.

Khi sửa [Event Contract v1](contracts/events/v1/README.md), chạy `uv run --locked pytest tests/unit/ingest tests/contract`. Test kiểm tra cả ví dụ hợp lệ, dữ liệu sai và sự đồng bộ của schema đã commit. CI chỉ kiểm tra, không tự ghi lại schema.

## Kết nối PostgreSQL

Sau `make setup`, chạy `make test-postgres` để thử kết nối thật. Lệnh dùng Docker CLI chạy `postgres:16-alpine` trên cổng trống của `127.0.0.1`, tạo mật khẩu tạm, đợi PostgreSQL sẵn sàng rồi chạy test. Khi kết thúc, pytest xóa container và volume của lần thử. Không cần tạo `.env` hay cài PostgreSQL trên máy. Lần đầu Docker có thể cần tải image.

Để dùng [engine](src/reliability/database/engine.py) với PostgreSQL riêng trên máy, đặt các biến sau trong môi trường hoặc tệp `.env` ở gốc repo theo [mẫu](.env.example). Biến môi trường được ưu tiên. Giữ `.env` ngoài Git, mã hóa các ký tự đặc biệt trong mật khẩu theo cú pháp URL và đặt mật khẩu ở phần thông tin đăng nhập.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `RELIABILITY_DATABASE_URL` | Bắt buộc khi tạo `DatabaseSettings` | URL `postgresql+asyncpg://user:password@host:port/database` |
| `RELIABILITY_DB_POOL_SIZE` | 5 | Số kết nối tối đa giữ lại để tái sử dụng |
| `RELIABILITY_DB_MAX_OVERFLOW` | 5 | Số kết nối bổ sung khi pool bận. Đặt 0 để tắt |
| `RELIABILITY_DB_POOL_TIMEOUT` | 10 giây | Thời gian chờ khi đã dùng hết số kết nối cho phép |
| `RELIABILITY_DB_CONNECT_TIMEOUT` | 5 giây | Thời gian chờ mở một kết nối mới |
| `RELIABILITY_DB_STATEMENT_TIMEOUT` | 5 giây | Giới hạn mỗi câu lệnh PostgreSQL của ingest |
| `RELIABILITY_DB_LOCK_TIMEOUT` | 1 giây | Giới hạn mỗi lần chờ khóa của ingest |

Hai giới hạn cuối được đổi sang mili giây nguyên, tối thiểu 1 ms. Giới hạn chờ khóa phải nhỏ hơn giới hạn câu lệnh sau khi đổi. Tạo engine bằng `database_engine(settings, for_ingest=True)` và truyền engine cho `PostgresEventRepository(engine)`. Tái sử dụng pool trong suốt vòng đời ứng dụng. Alembic và engine mặc định giữ cấu hình timeout của máy chủ.

`make explain-postgres` và `make benchmark-postgres` dùng fixture Docker riêng, chạy migration và tạo dữ liệu giả. Hai lệnh nằm ngoài CI và độc lập với URL trong `.env`. Xem [cách đọc số liệu](docs/phases/01-core/evidence-pr11-postgres.md) khi thay đổi truy vấn.

Ví dụ kiểm tra một database đã cấu hình bằng truy vấn chỉ đọc.

```bash
uv run --locked python - <<'PY'
import asyncio
from sqlalchemy import text
from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine

async def main():
    async with database_engine(DatabaseSettings()) as engine:
        async with engine.connect() as connection:
            print(await connection.scalar(text("SELECT 1")))

asyncio.run(main())
PY
```

Kết quả mong đợi là `1`. `make dev` và `make demo` vẫn dùng RAM ngay cả khi có `.env`. Xem [ADR-0004](docs/adr/0004-postgresql-connections.md) về giới hạn pool và vòng đời kết nối.

## Migration PostgreSQL

Alembic nằm trong nhóm dependency phát triển. Chạy các lệnh từ gốc repo sau `make setup`. Để thử trọn chu trình trên database tạm, chỉ cần `make test-postgres`. Các bài thử tạo và xóa database riêng trong container, độc lập với cấu hình của người phát triển.

Để áp dụng migration thủ công, chọn một database PostgreSQL 16 riêng cho dự án và cấu hình [kết nối](#kết-nối-postgresql). Tài khoản cần quyền tạo schema và tạo bảng phiên bản trong `public`. Kiểm tra đích kết nối trước khi chạy `make db-upgrade` vì lệnh sẽ sửa database đó.

```bash
make db-history
make db-current
make db-upgrade
make db-current
make db-check
```

Trên database mới, lần xem đầu có thể chưa hiện revision. Sau nâng cấp, `db-current` hiển thị `0001 (head)` và `db-check` báo `No new upgrade operations detected.` Chạy lại `db-upgrade` ở cùng revision giữ nguyên dữ liệu. Xem DDL trước khi áp dụng bằng `uv run --locked alembic upgrade head --sql`.

**Hạ về `base` sẽ xóa cả hai bảng và dữ liệu của chúng.** Chỉ thử trên database có thể bỏ đi. `make test-postgres` tự chạy bước này. Không có migration tự động khi mở FastAPI.

Khi đổi [định nghĩa bảng](src/reliability/ingest/adapters/tables.py), thêm revision mới trong `migrations/versions/`. Giữ DDL của mỗi revision độc lập với code ứng dụng. Review cả hai chiều nâng và hạ, bổ sung test trực tiếp cho ràng buộc `CHECK` và cột tính toán vì `db-check` chỉ kiểm tra các khác biệt Alembic phát hiện được. Xem [ADR-0005](docs/adr/0005-ingest-schema.md) về khóa và thứ tự ghi.

## Thêm tính năng theo từng bước

Ví dụ cho [01.1 · nhận sự kiện](docs/phases/01-core/specification.md), triển khai theo [ADR-0001](docs/adr/0001-modular-monolith.md).

1. Chọn một hành vi có thể kiểm chứng. Ví dụ, gửi lại cùng sự kiện phải giữ nguyên số bản ghi. Viết test tái hiện bằng dữ liệu giả.
2. Đặt quy tắc trong `src/reliability/ingest/domain.py`. Viết use case trong `application.py`, mô tả thao tác lưu cần dùng trong `ports.py`.
3. Thêm repository trong `ingest/adapters/memory.py`. Chuyển đổi dữ liệu HTTP tại `ingest/schemas.py` và `ingest/api.py`. Kết nối chúng ở `reliability.api.app.create_app`.
4. Kiểm tra lại cả nhánh lỗi. Với cùng ID nhưng nội dung khác, API cần từ chối xung đột và giữ nguyên bản ghi cũ.
5. Cập nhật tài liệu sử dụng, ví dụ và ca nghiệm thu liên quan. Tạo thư mục khi có mã hoặc dữ liệu cần đặt vào đó.

Đặt kiểm thử logic thuần trong `tests/unit/`, kiểm thử nhiều thành phần trong `tests/integration/`, hợp đồng công khai trong `tests/contract/` và diễn tập xuyên dịch vụ trong `tests/scenarios/`. `tests/architecture/` dành cho kiểm thử ranh giới phụ thuộc khi các module xuất hiện.

## Trước khi mở pull request

- Chạy `make check` và `make build` cho thay đổi Python. Chạy thêm `make test-postgres` khi sửa phần liên quan đến database. Nêu rõ ca đã chạy, kết quả và phần chưa kiểm chứng. Với tài liệu, kiểm tra liên kết tương đối, hình và sơ đồ bị ảnh hưởng.
- Dùng tiếng Anh cho identifier, docstring, thông báo lỗi trong code và commit. Viết tài liệu thiết kế và giải thích nghiệp vụ bằng tiếng Việt.
- Dùng Conventional Commits, ví dụ `feat(ingest): accept versioned events`. Mô tả PR nêu hành vi, cách kiểm tra và giới hạn của thay đổi.
- Với quyết định kiến trúc quan trọng, thêm ADR đánh số tiếp theo trong `docs/adr/`, ghi bối cảnh, quyết định và hệ quả. Liên kết từ tài liệu kiến trúc.
- Chỉ đưa dữ liệu giả hoặc đã lọc vào ví dụ, log và bằng chứng. Giữ thông tin xác thực, dữ liệu cá nhân và tệp môi trường ở ngoài Git.
