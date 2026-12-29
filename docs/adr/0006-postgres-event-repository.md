# ADR-0006 · Ghi sự kiện đồng thời trên PostgreSQL

**Trạng thái** · Đã áp dụng ở lớp lưu trữ của 01.2. FastAPI vẫn dùng RAM.

## Phạm vi

[PostgresEventRepository](../../src/reliability/ingest/adapters/postgres.py) triển khai [EventRepository](../../src/reliability/ingest/ports.py) trên [schema 0001](0005-ingest-schema.md). Bên gọi truyền engine đã tạo với `for_ingest=True`, dùng chung pool và chịu trách nhiệm đóng pool. Domain, use case và quy tắc tổng hợp giữ nguyên.

## Một lần ghi

Ví dụ hai worker đồng thời nhận sự kiện X. Worker thứ nhất gắn X vào run A, worker thứ hai gắn X vào run B. Cả hai có thể đọc thấy X chưa tồn tại. Khóa chính trên sự kiện quyết định bên thắng. Bên còn lại phải hoàn tác cả run vừa tạo rồi đọc lại X để trả kết quả xung đột.

1. Chuẩn hóa giờ nhận trước khi mượn kết nối. Trong transaction, tìm theo project, nguồn và ID sự kiện. Nếu đã có, so toàn bộ `Event` đã chuẩn hóa. Cùng nội dung trả `duplicate`, khác nội dung trả `event_conflict`. Cả hai giữ nguyên giờ nhận đầu tiên.
2. Thử thêm run. Một [câu lệnh WITH](https://www.postgresql.org/docs/16/queries-with.html#QUERIES-WITH-MODIFYING) chuyển khóa do `INSERT ... RETURNING` tạo ra cho lệnh ghi event thứ nhất. Chỉ run mới tạo mới sinh ra bản ghi đầu vào cho lệnh này. Kết quả phân biệt được ba trường hợp, gồm run đã có, run mới có event và run mới thua tranh chấp event.
3. Khi run đã có, khóa dòng bằng `SELECT ... FOR UPDATE`. Đối chiếu các ID gốc, task và release. Nếu task hoặc release khác, kiểm tra lại khóa sự kiện để ưu tiên xung đột event vừa xuất hiện trong lúc chờ. Nếu vẫn chưa có event thì trả `run_conflict`.
4. Sau khi lấy khóa, dùng **câu lệnh mới** để thêm event. Truy vấn con đọc ngược chỉ mục lấy `write_sequence` cuối và cộng một. Ở [READ COMMITTED](https://www.postgresql.org/docs/16/transaction-iso.html#XACT-READ-COMMITTED), câu lệnh này nhìn thấy dữ liệu đã commit trong lúc chờ khóa. Chỉ cập nhật thời điểm bắt đầu sớm nhất hoặc kết thúc muộn nhất khi có thay đổi. Nhãn đến sau không làm dịch ngày chạy.
5. Hai lệnh ghi event chỉ bỏ qua tranh chấp trên `pk_events`. Nếu thua, rollback trước khi mượn kết nối để đọc bên thắng. Lỗi ràng buộc thứ tự ghi vẫn là lỗi lưu trữ. Chỉ trả `created` khi đã commit.

Hai run khác nhau có thể ghi độc lập. Nhiều người ghi cùng một run phải lần lượt lấy khóa dòng. Không có khóa toàn tiến trình hay bộ đếm thứ tự trong bộ nhớ.

## Đọc và an toàn dữ liệu

- [SQLAlchemy Core](../../src/reliability/ingest/adapters/queries.py) cố định bảng, cột, phép so sánh, thứ tự và đích xử lý xung đột. ID và JSONB đi qua tham số theo [hướng dẫn của OWASP](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html). Chuỗi do người gửi cung cấp không quyết định cú pháp SQL, đường dẫn JSON hoặc biểu thức lọc.
- Project và nguồn đến từ `SourceContext` do phía nhận cung cấp. Khóa tra cứu event luôn có project và nguồn. Khóa run luôn có project và workload. Đối chiếu ID gốc sau khi tìm theo khóa băm. Khi dữ liệu không khớp, từ chối thao tác. Việc xác thực nguồn và phân quyền tại HTTP vẫn cần triển khai riêng.
- Mỗi lần tra event hoặc đọc lịch sử dùng một câu `JOIN`. Các dòng của lịch sử cùng tham chiếu một bản ghi run. Sắp theo `write_sequence`, kể cả khi sự kiện đến muộn. [Mapper](../../src/reliability/ingest/adapters/mappers.py) dựng lại đối tượng domain, kiểm tra dữ liệu và chuẩn hóa UTC. Đọc toàn bộ lịch sử vẫn tốn bộ nhớ theo số sự kiện của run.

## Khi gặp lỗi

[Giới hạn chờ khóa và câu lệnh](https://www.postgresql.org/docs/16/runtime-config-client.html#RUNTIME-CONFIG-CLIENT-STATEMENT) áp dụng cho kết nối ingest. Chờ pool và mở kết nối có giới hạn riêng. Những giới hạn này không đặt thời hạn cho toàn bộ request.

| Tình huống | Kết quả |
|---|---|
| PostgreSQL trả `53100` khi ghi | `capacity_exceeded`. Kho PostgreSQL không áp hạn mức số event của kho RAM. |
| Hết thời gian, deadlock, lỗi tuần tự hóa hoặc mất kết nối | `RepositoryUnavailable`. Khi mất xác nhận commit, bên gửi có thể gửi lại đúng event và giữ ID. |
| Dữ liệu lưu sai, khóa bất nhất hoặc lỗi ràng buộc khác | `RepositoryError` không kèm giá trị đầu vào hay lỗi chi tiết của driver. |
| Tác vụ Python bị hủy | Truyền tiếp tín hiệu hủy và thoát khỏi phạm vi transaction. |

Adapter không tự thử lại hoặc chuyển sang RAM khi lỗi. Xem [kiểm thử đồng thời và rollback](../../tests/integration/test_postgres_repository.py), [hợp đồng dùng chung](../../tests/contract/test_event_repository.py) và [báo cáo đo tải](../phases/01-core/evidence-pr11-postgres.md).
