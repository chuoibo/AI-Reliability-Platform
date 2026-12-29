# Đặc tả Reliability API đầu tiên

[Phase 01](README.md) · [Phạm vi R01](../../scope-of-work.md) · [Ca nghiệm thu](../../acceptance.md)

## 1. Người dùng và giới hạn bài đầu

Một kỹ sư AI cần trả lời câu hỏi “Lần chạy nào thuộc bản vừa triển khai và kết quả nào đã được xác minh?”. Ở mốc 01.1, đưa một sự kiện từ hệ thống hỏi đáp và một sự kiện từ tác vụ xử lý theo lô vào cùng API. Tìm lại từng lần theo ứng dụng và phiên bản. Mọi dữ liệu đều giả lập, chỉ lưu trong bộ nhớ và chưa có tài khoản cloud.

**Bàn giao 01.1** · Đặc tả đường ghi/đọc, kiểm tra trường bắt buộc, phân biệt nhận mới, gửi lặp và xung đột trong một tiến trình. Tính bền vững, concurrency trên nhiều replica và backfill thuộc 01.2. Chưa tính thống kê so sánh phiên bản.

## 2. Đối tượng cần phân biệt

| Đối tượng | Ý nghĩa | Quy tắc |
|---|---|---|
| Project | Phạm vi sở hữu dữ liệu và quyền | Gắn với danh tính nguồn, không chỉ tin giá trị khách gửi |
| Workload | Loại công việc có cùng mục đích và cách đo | Một project có thể có nhiều workload |
| Release | Phiên bản hệ thống tạo kết quả | Thay model, prompt, index, chính sách hoặc mã đều có thể tạo release mới |
| Task | Một đơn vị nghiệp vụ được đánh giá | Nhiều lần thử vẫn chỉ có một tác vụ |
| Run | Một lần thực thi, có thể là retry | Mỗi lần có ID riêng, gắn một release và task |
| Event | Một sự kiện của một lần chạy | Gửi lại cùng sự kiện không tạo thêm bản ghi |
| Observation | Số đo hoặc trạng thái thực thi | Thành công kỹ thuật chưa chắc đạt mục tiêu |
| Evaluation | Đánh giá theo một tiêu chí có phiên bản | Có thể đến sau, có nhiều tiêu chí và lưu lịch sử |
| Case | Ca có thể chạy lại, gắn tập dữ liệu và snapshot | Chỉ bắt buộc cho so sánh theo cặp |

## 3. Hợp đồng thông tin

Xem [từ điển trường và JSON mẫu v1](../../../contracts/events/v1/README.md) cho phần đã triển khai. Bảng dưới đây còn mô tả thông tin do bên nhận bổ sung và các trường dự kiến cho những phase sau.

| Trường hoặc nhóm | Khi bắt buộc | Ý nghĩa và quy tắc kiểm tra |
|---|---|---|
| Phiên bản hợp đồng, event ID, loại sự kiện | Mọi sự kiện | Bắt đầu với phiên bản 1. Nhận ba loại là bắt đầu, kết thúc và đánh giá |
| Project, workload, release | Mọi sự kiện | Tra project từ phạm vi nguồn. Dùng ID ổn định, tên hiển thị có thể đổi |
| Task ID, run ID, thời điểm xảy ra | Mọi sự kiện | Giờ UTC. Nền tảng ghi riêng thời điểm nhận để đo chậm trễ |
| Trạng thái thực thi, thời lượng | Sự kiện kết thúc | Thành công kỹ thuật, lỗi, timeout hoặc bị hủy. Thời lượng không âm, ghi đơn vị ms |
| Tên chỉ số, phiên bản evaluator, nguồn và thời điểm đánh giá | Sự kiện đánh giá | Nguồn có thể là nhãn chuẩn, quy tắc, kết quả bên ngoài, người chấm hoặc model chấm |
| Giá trị kèm đơn vị hoặc nhãn | Sự kiện đánh giá | Ghi điểm số, nhãn hoặc cả hai. Chưa rõ cần lý do. Thiếu điểm không được tự thay bằng 0 |
| Trace, span, tool, token, GPU, HTTP, mã lô, tài liệu, chi phí | Khi workload hỗ trợ | Chỉ nhận trường được phép. Với batch có thể dùng mã lô và mã mẫu thay trace HTTP |
| Bộ ca, snapshot, seed, phiên bản cấu hình | Khi đánh giá có đối chứng | Phải đủ định danh để biết hai lần có thể ghép hay không |

**Tương thích** · Thêm trường tùy chọn không đổi ý nghĩa cũ. Thay kiểu, đơn vị hoặc cách hiểu một trường cần phiên bản mới và kế hoạch chuyển dữ liệu. Không dùng tên model làm ID phát hành duy nhất.

## 4. Giao diện HTTP

Giao diện nhận HTTP không buộc ứng dụng nguồn phải là dịch vụ HTTP. Một adapter có thể đọc file kết quả batch rồi gửi sự kiện theo mẫu.

| Đường dẫn đã có ở 01.1 | Mục tiêu | Kết quả |
|---|---|---|
| POST /v1/events | Nhận một JSON theo hợp đồng v1 | 201 khi tạo mới, 200 khi gửi lặp, 409 khi xung đột sự kiện hoặc lần chạy, 413 khi quá kích thước, 422 khi dữ liệu sai, 503 khi kho đầy |
| GET /v1/workloads/{workload_id}/runs/{run_id} | Tra một lần chạy trong project hiện tại | 200 có trạng thái, release, sự kiện và đánh giá. 404 khi không có trong phạm vi được đọc |

POST thành công trả `result` (`created` hoặc `duplicate`), `event_id`, `workload_id` và `run_id`. GET trả thông tin định danh, `execution`, `ai_quality`, `business_outcome` và toàn bộ `events` theo thứ tự ghi. Mỗi sự kiện chứa dữ liệu đã kiểm tra, `source_id` và `received_at`. Các mốc thời gian dùng UTC. Khi thử qua HTTP, chọn `workload_id` và `run_id` dùng được trong một đoạn đường dẫn URL, chẳng hạn `rag-chatbot` và `run-001`.

Khi sai dữ liệu, `error.fields` chỉ liệt kê tên trường công khai xác định được. Ví dụ khi thời lượng âm, API trả HTTP 422 cùng JSON sau.

```json
{"error":{"code":"validation_error","message":"Invalid event data","fields":["execution.duration_ms"]}}
```

Các mã lỗi còn lại gồm `event_conflict`, `run_conflict`, `payload_too_large`, `capacity_exceeded` và `run_not_found`. [Application factory](../../../src/reliability/api/app.py) nhận `max_request_bytes` (mặc định 16 KiB) và `max_events` (mặc định 10.000 sự kiện mỗi app). Giới hạn kích thước áp dụng cả với dữ liệu gửi từng phần. Kho đầy vẫn nhận diện được bản gửi lặp và xung đột.

`get_source_context()` cố định project `support` và nguồn `local-dev` cho [bài thử trên máy](README.md#thử-api-trên-máy). Client không được thêm `project_id`, `source_id` hay `received_at` vào JSON. Trước khi cho phép kết nối ngoài môi trường thử cần xác thực nguồn, phân quyền, giới hạn lưu lượng và dùng HTTPS.

| Đường dẫn dự kiến | Mục tiêu | Kết quả mong đợi |
|---|---|---|
| GET /v1/workloads/{workload_id}/runs | Lọc theo release và khoảng thời gian từ 01.2 | Sắp xếp ổn định, phân trang, không trộn project. Không có kết quả trả danh sách rỗng |
| GET /health/live | Kiểm tra tiến trình từ 01.4 | 200 nếu còn phản hồi, độc lập với PostgreSQL |
| GET /health/ready | Kiểm tra khả năng nhận sự kiện từ 01.4 | 503 nếu không thể lưu theo cam kết. Không tiết lộ thông tin kết nối |

## 5. Sự kiện đến muộn, lặp và xung đột

- Khóa nhận một lần gồm project, nguồn gửi và event ID. Hai lần gửi đồng thời cùng khóa, cùng nội dung chỉ tạo một sự kiện. So sánh nội dung nghiệp vụ chuẩn hóa, bỏ metadata vận chuyển như giờ nhận.
- Khóa lần chạy gồm project, workload và run ID. Cùng lần chạy không được tự đổi task hay release khi nhãn tới sau.
- Nếu nhận kết thúc trước bắt đầu, giữ bản ghi thiếu thông tin rồi bổ sung khi có sự kiện gốc. Không tạo một lần chạy thứ hai. Không dùng giờ nhận thay cho giờ thực thi.
- Một lần đánh giá lại có ID mới, chỉ rõ phiên bản tiêu chí và bản ghi được sửa. Giữ dấu vết và cách tính chỉ số cũ. Hai nhãn mâu thuẫn chưa có quy tắc ưu tiên thì ghi chưa rõ.
- Tách trạng thái đang chờ, không áp dụng, thiếu bằng chứng và thất bại đã xác nhận. Khi hết hạn chờ nhãn, số liệu kỹ thuật vẫn có giá trị nhưng không tự phát sinh nhãn thất bại.
- Khi hết dung lượng hoặc mất kho lưu, từ chối có lý do để nguồn thử lại. Chỉ xác nhận ghi bền vững khi transaction đã hoàn tất từ 01.2.

## 6. Buổi review bài đầu

1. Gửi một lần kết thúc RAG và một lần kết thúc batch có cùng mã run nhưng khác workload. Tìm lại hai bản ghi độc lập.
2. Gửi lại sự kiện đầu. Số sự kiện và tác vụ không tăng. Đổi nội dung nhưng giữ ID thì nhận xung đột.
3. Thêm đánh giá không đủ nguồn cho câu trả lời RAG. HTTP vẫn thành công, chất lượng chưa đạt theo tiêu chí tương ứng.
4. Để lượt batch chưa có nhãn. Giao diện trả trạng thái chờ, không tự suy ra đúng hoặc sai.
5. Thử gửi sự kiện thiếu phiên bản. Xác nhận lỗi hợp đồng, không tạo bản ghi dở dang.

Khi đủ năm tình huống mới chuyển sang lưu bền vững. Đặc tả này chưa yêu cầu viết các nghiệp vụ đích.
