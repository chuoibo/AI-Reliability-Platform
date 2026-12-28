# Quy ước đo lường từ Phase 03

[Kiến trúc](architecture.md) · [Đánh giá AI](phases/04-evaluation/README.md) · [Runbook](runbooks/quality-regression.md)

![Tín hiệu đi qua nhiều điểm trên đường từ khách hàng đến hệ thống](figures/signals.webp)

Đây là thiết kế cho dữ liệu quan sát. Mọi tỷ lệ đều cần kèm thời gian, phiên bản, loại tác vụ, số quan sát và phần dữ liệu còn thiếu.

## Ví dụ trace của agent có công cụ

Đây là một ví dụ cho tác vụ ghi. Xem [cách đo các loại workload](workloads.md) cho RAG và dữ liệu theo lô.

```text
agent.run
  ├─ model.generate
  ├─ tool.validate
  ├─ tool.confirm_order
  │    └─ HTTP order-service → DB transaction
  └─ task.verify → success | failure | unknown
```

Nếu kiểm tra đối số thất bại, có span `tool.validate` với mã lỗi, không có lệnh ghi đơn. Ghi quyết định quan sát được, công cụ được chọn, thời gian, lượt thử và kết quả. Không thu nội dung suy luận riêng tư của model, token xác thực, prompt thô hay thông tin cá nhân.

## Dashboard sự cố

| Ô | Phép đo | Cạm bẫy cần kiểm tra |
|---|---|---|
| Hạ tầng | CPU so với request, RAM so với limit, restart, GPU utilization và VRAM | Ghi riêng không sử dụng GPU và mất kết nối bộ thu |
| Ứng dụng | HTTP 2xx / tổng phản hồi, 5xx, p95 theo route, SQL timeout, pool saturation | Đo riêng yêu cầu không nhận được phản hồi |
| Model | Thời gian inference p95, token vào/ra, đáp án đúng / ca có nhãn | Thay đổi tập đánh giá hoặc model revision |
| Hallucination | Số khẳng định thiếu căn cứ / khẳng định đã kiểm chứng | Chỉ tính trên mẫu có nguồn đối chiếu, ghi rõ tiêu chí và mức bao phủ |
| Agent | Tác vụ đúng / tác vụ đã biết kết quả, ca chưa rõ / tổng, tool lỗi / lượt gọi | Retry không làm tăng số tác vụ. Chỉ đếm một trạng thái cuối |
| Chi phí | (Phí inference + hạ tầng phân bổ không trùng) / số thành công | Không có thành công thì hiển thị N/A và tổng phí. Tách dự toán khỏi hóa đơn |
| Deploy | Mốc deploy, traffic từng release, tỷ lệ hoàn thành và lỗi mới | Không ghép người dùng live khác nhau thành cặp replay |
| Điều tra | Thời gian phát hiện, thời gian phục hồi, số cảnh báo sai | Cần thời điểm sự cố và nhãn của người trực |

## Chọn đơn vị theo nghiệp vụ

| Chỉ số | Cách tổng hợp | Dữ liệu cần chờ |
|---|---|---|
| RAG có đủ nguồn | Số câu trả lời đủ căn cứ / câu đã có đối chiếu, kèm tỷ lệ câu được kiểm tra | Phiên bản tài liệu, quyền tại thời điểm hỏi và nhãn đánh giá |
| Macro-F1 cho batch | Tính F1 theo từng lớp từ TP, FP, FN rồi lấy trung bình trên tập lớp đã chốt | Nhãn thật, bao phủ từng lớp và quy ước khi mẫu số bằng 0 |
| Recall nhóm ưu tiên | Số mẫu ưu tiên được nhận đúng / tổng số mẫu ưu tiên thực | Đủ nhãn cho nhóm quan trọng. Không thay bằng accuracy tổng |
| Agent có hành động | Số tác vụ đạt trạng thái mong muốn đúng hạn / số tác vụ đã có kết luận | Trạng thái ban đầu, trạng thái cuối và bằng chứng không ghi lặp |

Đánh giá theo cặp phải dùng cùng phiên bản tiêu chí. Một điểm liên tục có thể giữ nguyên đơn vị gốc. Chỉ chuyển sang đạt hoặc không đạt khi có quy tắc nghiệp vụ đã chốt. Với macro-F1, phải tính lại từ dự đoán trên toàn tập ghép hợp lệ.

## Thu thập và chi phí lưu trữ

- Metrics dùng nhãn hữu hạn như môi trường, tên dịch vụ, route mẫu, kết quả, vai trò stable/canary. Không gắn mã tác vụ, trace ID, mã khách hoặc prompt làm nhãn.
- Đưa ID chi tiết vào trace hoặc sự kiện được kiểm soát truy cập. Nối spans qua `traceparent`. Request ID phục vụ tìm log, không thay thế trace context.
- Lưu bộ đếm kết quả nghiệp vụ độc lập với việc lấy mẫu trace. Ghi cả tỷ lệ thiếu telemetry. Có thể giữ nhiều trace lỗi hơn trace tốt, không suy ra tỷ lệ lỗi từ mẫu này.
- Ghi đồng tiền, bảng giá có ngày hiệu lực và cách phân bổ. Khi tự chạy GPU, tránh cộng tiền thuê GPU lần hai vào giá mỗi token. Đối chiếu theo kỳ với số tiền AWS.
- Trong lab chỉ dùng dữ liệu giả. Trước pilot, đặt hạn lưu, xóa, mã hóa và quyền đọc theo tenant rồi thử xóa và truy vấn lại.

## Khi nào đủ dữ liệu để đề xuất thay đổi?

**Ví dụ cho lab, chưa phải ngưỡng vận hành** · Có thể đặt điều kiện giữ bản thử khi mức giảm trên tập ghép cặp đạt 10 điểm phần trăm và có ít nhất 100 cặp đầy đủ. Đặt ngưỡng trước khi chạy. Nếu thiếu nhãn, trùng mã hoặc chưa đủ cỡ mẫu thì giữ traffic và kiểm tra nguồn dữ liệu. Đạt ngưỡng cũng chưa tự động cho phép rollout.

- **Tỷ lệ bao phủ** bằng số tác vụ có trạng thái cuối đáng tin cậy chia tổng tác vụ duy nhất. Ví dụ 98 nhãn hợp lệ với 90 ca đúng trên 100 yêu cầu cần báo cả 90/98 và mức bao phủ 98%.
- **Chênh lệch theo cặp** bằng số ca được sửa trừ số ca mới hỏng, chia số cặp hợp lệ và nhân 100. Ghi đơn vị điểm phần trăm. Cần nêu cả hai số đếm vì chúng có thể triệt tiêu nhau.
- **Canary thực tế** có hai nhóm lưu lượng khác nhau. So sánh theo cửa sổ và nhóm tương đồng, kiểm tra sai lệch phân bổ, độ bất định và độ trễ nhãn. Chỉ ghép các ca đã được replay trên cùng snapshot.
- **Chi phí một tác vụ đúng** phải tính cả tiền cho các ca hỏng và retry. Nếu tổng phí cùng cửa sổ là 10 USD và có 80 tác vụ đúng thì đơn giá là 0,125 USD. Đây là ví dụ số học, không phải báo giá cloud.
- **Thời gian phát hiện** tính từ lúc bắt đầu ảnh hưởng tới cảnh báo đầu tiên đã xác minh. **Thời gian phục hồi** tính từ lúc bắt đầu ảnh hưởng tới khi các tiêu chí nghiệp vụ và kỹ thuật ổn định trở lại trong cửa sổ đã chốt. Ghi chưa rõ nếu thiếu mốc gốc.
