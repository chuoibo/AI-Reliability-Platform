# PR11 · Đo kho sự kiện PostgreSQL trên máy phát triển

Ngày 29/12/2026 · [Quyết định thiết kế](../../adr/0006-postgres-event-repository.md) · [Mã đo tải](../../../tests/performance/test_benchmark.py) · [Kế hoạch truy vấn](../../../tests/performance/test_explain.py)

**Kết quả chính** · Gộp tạo run và event đầu giúp giảm 2.000 lượt gọi SQL cho mỗi 5.000 thao tác hỗn hợp, từ 12.750 xuống 10.750 (15,7%). Ở 100 tác vụ đồng thời, p95 giảm từ 210,59 xuống 193,78 ms. Ở 50 tác vụ, p95 tăng từ 91,48 lên 109,49 ms. Số lượt gọi giảm ổn định, còn thông lượng và độ trễ thay đổi theo tải.

**Kiểm chứng cục bộ** · `make check` đạt 205 test cùng Ruff và mypy. `make test-postgres` đạt 62 test. Cả 9 ca hợp đồng repository đều chạy trên từng kho. Wheel qua kiểm tra cài đặt và import. Bốn ca demo HTTP A01–A04 trên RAM chạy lại thành công, đã được tính trong 205 test.

## Cách chạy lại

Từ gốc repo, chạy từng lệnh trên máy có Docker và uv. Ba lệnh kiểm thử PostgreSQL dưới đây dùng container tạm, Alembic nâng đến revision 0001 và pytest thu hồi tài nguyên khi kết thúc.

```bash
make setup
make check
make test-postgres
make explain-postgres
make benchmark-postgres
make build
make demo
```

Lệnh benchmark in một dòng JSON mỗi lượt đo. Bản hiện tại chạy phương án gộp. Mốc trước tối ưu được đo trong lúc phát triển với hai lệnh INSERT riêng trong cùng transaction. Các phép đọc, cách khóa run và pool giống nhau.

- Máy Linux x86-64, AMD Ryzen 7 7800X3D, 16 CPU logic, Docker 29.8.1 với khoảng 30 GiB RAM. PostgreSQL 16.15 trong container, một tiến trình Python 3.13.7, SQLAlchemy 2.1.10 và asyncpg 0.32.0 cùng máy.
- Pool giữ 5 kết nối, mở thêm tối đa 5, bật pre-ping. Chờ pool 10 giây, mở kết nối 5 giây, giới hạn câu lệnh 5 giây và chờ khóa 1 giây.
- [Dữ liệu giả](../../../tests/performance/dataset.py) gồm 10 project, 20.000 run, mỗi run có 1 lần bắt đầu, 1 lần kết thúc và 3 đánh giá. Chạy ANALYZE sau khi nạp. Sau mỗi lượt, đối chiếu tổng số bản ghi, phát hiện run rỗng và khoảng trống thứ tự ghi rồi xóa dữ liệu phát sinh. Trạng thái logic đầu mỗi lượt giống nhau. Cache và trạng thái vật lý của bảng có thể thay đổi.
- Mỗi mức tải khởi động bằng 500 thao tác, sau đó đo 3 lần, mỗi lần 5.000 thao tác với seed 1102. Mỗi worker bắt đầu thao tác kế khi thao tác hiện tại hoàn tất. Không áp tốc độ gửi cố định. Thời gian đo gồm kiểm tra kết quả đọc tại client. Tạo dữ liệu, kiểm tra tổng và dọn dữ liệu nằm ngoài khoảng đo.
- Mỗi ô là trung vị của ba kết quả theo lượt. p50, p95 và p99 tính theo thứ hạng trong từng lượt. Thông lượng tính bằng tổng số thao tác hoàn tất chia cho thời gian chạy, đơn vị thao tác/giây.

## Kiểm tra dữ liệu và lỗi

Bản cuối hoàn tất 150.000 thao tác đo, gồm 88.503 lần tạo mới, 19.497 lần nhận trùng và 42.000 lần đọc. Không có lỗi, timeout hoặc xung đột ngoài dự kiến. Tổng số event và run khớp sau từng lượt. Không phát hiện run rỗng, số thứ tự trùng hay bị khuyết. Ba lượt dồn 5.000 lần gửi cùng event đều cho đúng 1 bản ghi mới và 4.999 lần nhận trùng mỗi lượt.

[Kiểm thử riêng](../../../tests/integration/test_postgres_repository.py) chủ động gây tranh chấp từ hai pool, lỗi khi chèn event hoặc cập nhật run, hết thời gian chờ khóa, câu lệnh, pool và hủy tác vụ. Ca hết đĩa mô phỏng mã SQLSTATE 53100 bằng trigger. Ca mất xác nhận commit mô phỏng lỗi driver. Bộ kiểm thử cũng đối chiếu câu SQL và tham số khi thay ID và nội dung JSON bằng ký tự đặc biệt, NUL và Unicode dài.

## Tải hỗn hợp trước và sau khi gộp

Mỗi lượt có 2.000 run mới, 1.250 event thêm vào run cũ, 250 lần gửi lại, 750 lần tra event và 750 lần đọc lịch sử. Như vậy 70% thao tác gọi ghi và 30% gọi đọc. Event nối thêm có giờ kết thúc bằng mốc hiện có. Trường hợp cập nhật mốc được kiểm tra riêng.

| Đồng thời | Thao tác/s trước | Thao tác/s sau | p50 sau (ms) | p95 trước (ms) | p95 sau (ms) | p99 sau (ms) | p95 lấy kết nối (ms) | p95 SQL (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 395,40 | 407,20 | 2,14 | 5,31 | 5,00 | 10,96 | 0,74 | 1,72 |
| 10 | 1 022,30 | 1 028,20 | 8,89 | 15,18 | 16,34 | 25,47 | 4,96 | 7,38 |
| 50 | 1 147,50 | 987,80 | 47,12 | 91,48 | 109,49 | 151,53 | 101,83 | 7,67 |
| 100 | 1 073,10 | 1 065,20 | 90,17 | 210,59 | 193,78 | 289,91 | 186,83 | 7,11 |

Thời gian lấy kết nối tính từ đầu thao tác đến lần checkout đầu, gồm thời gian chờ và pre-ping nếu có. Thời gian SQL là tổng thời gian từ khi driver bắt đầu đến khi kết thúc từng câu lệnh, gồm cả chờ mạng và lập lịch Python. Các phân vị được tính riêng nên không cộng trực tiếp. Số câu SQL chỉ đếm câu lệnh của repository, loại trừ pre-ping và điều khiển transaction.

Ở mức 100, p95 lấy kết nối là 186,83 ms trong khi p95 SQL là 7,11 ms. Giới hạn 10 kết nối tạo hàng chờ rõ rệt. Đây là lý do cần đo tiếp với tải thật và cân đối tổng số kết nối giữa các worker trước khi tăng pool.

### Theo thao tác ở mức 100 đồng thời

| Thao tác | Số lần mỗi lượt | Câu SQL mỗi lần | p50 (ms) | p95 (ms) | p99 (ms) |
| --- | --- | --- | --- | --- | --- |
| Run mới | 2000 | 2 | 90,29 | 191,22 | 293,57 |
| Thêm vào run cũ | 1250 | 4 | 92,71 | 201,02 | 321,57 |
| Gửi lại | 250 | 1 | 89,95 | 227,84 | 324,23 |
| Tra event | 750 | 1 | 87,03 | 207,65 | 324,26 |
| Đọc lịch sử | 750 | 1 | 86,94 | 183,37 | 287,31 |

Trường hợp thêm event làm thay đổi thời gian của run cần thêm một lệnh UPDATE. Khi tranh chấp khóa, adapter có thể cần đọc lại bên thắng.

## Tải riêng và phục hồi

| Kịch bản | Đồng thời | Thao tác/s | p50 (ms) | p95 (ms) | p99 (ms) | CPU client (%) | CPU PG (%) | RAM PG (MiB) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hỗn hợp | 1 | 407,20 | 2,14 | 5,00 | 10,96 | 39,12 | 23,89 | 172,13 |
| Hỗn hợp | 10 | 1 028,20 | 8,89 | 16,34 | 25,47 | 80,78 | 82,80 | 212,70 |
| Hỗn hợp | 50 | 987,80 | 47,12 | 109,49 | 151,53 | 79,00 | 71,81 | 238,18 |
| Hỗn hợp | 100 | 1 065,20 | 90,17 | 193,78 | 289,91 | 80,09 | 74,21 | 241,73 |
| Chỉ đọc | 100 | 1 677,40 | 56,75 | 163,16 | 252,76 | 88,96 | 46,26 | 255,39 |
| Chỉ ghi | 100 | 787,50 | 123,34 | 249,40 | 330,81 | 79,12 | 74,26 | 277,60 |
| Cùng event | 100 | 1 505,10 | 62,27 | 169,53 | 249,79 | 84,30 | 40,71 | 274,13 |
| Cùng run | 100 | 481,00 | 192,91 | 298,25 | 330,71 | 60,49 | 49,29 | 296,43 |
| Tăng tải hỗn hợp | 100 | 929,30 | 104,28 | 236,44 | 345,50 | 79,14 | 71,77 | 298,68 |
| Hạ tải hỗn hợp | 10 | 927,70 | 10,04 | 17,93 | 28,11 | 72,66 | 77,46 | 315,04 |

Chỉ đọc chia đều tra event và đọc lịch sử. Chỉ ghi chia đều tạo run mới và nối thêm event. Khi dồn ghi cùng một run, mỗi event có ID riêng và cần chờ khóa dòng. Hai mức cuối chạy liên tiếp trên cùng pool với bước đối chiếu và khởi động giữa các mức. Đây là kiểm tra khả năng phục vụ lại khi hạ tải, chưa đo thời gian tiêu hết hàng chờ khi nguồn liên tục đẩy thêm yêu cầu.

Với tải chỉ ghi, trung vị giảm từ 902,20 xuống 787,50 thao tác/giây. Khoảng đo ba lượt lần lượt là 848,10–926,30 và 770,20–936,70. Phương án gộp giảm lượt trao đổi cho run mới nhưng phải truyền payload hai lần nếu run đã tồn tại. Cần đo thêm với phân bố kích thước payload và tỷ lệ nối thêm của ứng dụng thật trước khi kết luận về lợi ích tốc độ.

Sau khi hạ từ 100 xuống 10 tác vụ, p95 trở về 17,93 ms, gần mức 16,34 ms khi thử 10 tác vụ ban đầu.

CPU tính theo thời gian sử dụng, 100% tương ứng một CPU logic. RAM là memory.current của cgroup v2 chứa PostgreSQL ở cuối lượt, gồm cache. Trên máy không truy cập được cgroup Docker cục bộ, lệnh đo bỏ qua các trường tài nguyên container.

## Kế hoạch truy vấn

[EXPLAIN ANALYZE với BUFFERS](https://www.postgresql.org/docs/16/using-explain.html) dùng câu lệnh Core và giá trị bind của repository. Hai lần chạy cho cùng cách truy cập chỉ mục và số block trúng cache. Thời gian dưới đây tính theo mili giây.

| Truy vấn | Chỉ mục | Dòng kết quả | Block hit / đọc | Lần đầu / lần cuối (ms) |
| --- | --- | --- | --- | --- |
| Tra event | `pk_events`, `pk_runs` | 1 | 8 / 0 | 0,073 / 0,096 |
| Lịch sử | `uq_events_run_sequence`, `pk_runs` | 5 | 28 / 0 | 0,067 / 0,080 |
| Thứ tự cuối | `uq_events_run_sequence` đọc ngược, giới hạn 1 | 1 | 4 / 0 | 0,041 / 0,052 |

Cả ba kế hoạch tránh quét toàn bảng ở kích thước thử nghiệm này. Đo truy vấn cuối tách riêng phần SELECT lấy thứ tự. Không thêm index hay migration.

## Giới hạn kết luận

Kết quả chỉ bao gồm repository trên máy phát triển. Chưa đo HTTP, xác thực, truyền qua mạng giữa máy, nhiều replica, lịch sử lớn bất thường, tải kéo dài hay phục hồi sau restart. Các lượt chạy ngắn và có dao động. Không dùng các giá trị này làm SLA production hoặc ngưỡng thời gian bắt buộc trên CI. FastAPI vẫn dùng RAM.
