# Diễn tập lỗi RAG và dự đoán theo lô

[Trang đầu](../../README.md) · [Ba nghiệp vụ tham chiếu](../workloads.md) · [Ca kiểm tra G02 và G03](../acceptance.md)

![Hai đường kiểm tra cùng dữ liệu để tìm sự khác biệt](../figures/evaluation.webp)

Các số dưới đây là **tình huống giả định**, dùng để duyệt cách phân tích và chuẩn bị dữ liệu thử. Một nhóm đổi model, một nhóm thay chỉ mục và một nhóm đổi dữ liệu đầu ra có thể cần ba cách khôi phục khác nhau.

## A · Trợ lý trả lời trôi chảy nhưng dẫn sai chính sách

Đội hỗ trợ cập nhật bộ lập chỉ mục tài liệu. HTTP và độ trễ ổn định. Nhân viên nhận thấy trợ lý bắt đầu trích dẫn chính sách cũ.

| Tín hiệu trên cùng 50 câu có nguồn chuẩn | Bản trước | Bản thử |
|---|---:|---:|
| Câu có tài liệu đúng trong 5 kết quả đầu | 46 | 31 |
| Câu trả lời có đủ căn cứ theo người chấm | 43 | 29 |
| Câu có phản hồi HTTP thành công | 50 | 50 |

### Chuỗi điều tra

1. Xác nhận hai bản chạy cùng tập câu hỏi, quyền người hỏi, phiên bản nội dung, chính sách chấm và ngôn ngữ. Chỉ thay phiên bản bộ lập chỉ mục.
2. Chọn một câu có nguồn đúng ở bản cũ nhưng không xuất hiện ở bản thử. Kiểm tra tài liệu có còn trong tập được phép, có được lập chỉ mục và có bị lọc khi xếp hạng lại không.
3. Tách biến bằng cách đưa cùng nhóm đoạn trích vào hai bản sinh câu trả lời. Nếu vẫn khác, kiểm tra prompt, model và độ biến thiên. Nếu giống, ưu tiên đường truy xuất.
4. Khi bản thử không có tài liệu nhưng trả lời chắc chắn, đánh dấu lỗi truy xuất và đánh giá riêng hành vi trả lời thiếu căn cứ. Không gộp hai lỗi thành hai tác vụ thất bại.
5. Nếu nguyên nhân là chỉ mục, tạo đề xuất khôi phục phiên bản index tương thích với quyền hiện tại. Không tự mở lại tài liệu đã thu hồi quyền.

**Dừng điều tra tự động** nếu không xác định được phiên bản nguồn hoặc quyền tại thời điểm chạy. Sau khôi phục, chạy lại các câu mới hỏng, một nhóm không đổi và nhóm bản thử từng sửa. Đo thêm chi phí truy xuất, độ trễ và tỷ lệ từ chối hợp lý.

**Bằng chứng đóng sự cố** gồm phiên bản kho tài liệu và index, các đoạn tham chiếu được phép, phiếu chấm độc lập, hai nhóm kết quả và người duyệt thay đổi. Không lưu nguyên văn tài liệu nội bộ trong log chung.

## B · Job hoàn thành nhưng xử lý sai nhóm ưu tiên

Một job phân loại 1.000 ticket. Cả hai bản đều xuất đủ 1.000 dòng. Sau khi đối chiếu nhãn, có 40 ticket thực sự khẩn cấp. Bảng sau xét bài toán nhận diện nhóm khẩn cấp.

| Kết quả | Bản trước | Bản thử |
|---|---:|---:|
| Khẩn cấp được phát hiện | 36 | 20 |
| Khẩn cấp bị bỏ sót | 4 | 20 |
| Ticket thường bị đánh dấu khẩn cấp | 24 | 4 |
| Ticket thường được nhận đúng | 936 | 956 |
| Accuracy tổng | 97,2% | 97,6% |
| Recall nhóm khẩn cấp | 90% | 50% |

**Điểm quyết định** · Accuracy tăng 0,4 điểm phần trăm nhưng bản thử bỏ sót thêm 16 ticket khẩn cấp. Nếu quy tắc pilot ưu tiên tránh bỏ sót, chặn công bố kết quả và kiểm tra trước khi chuyển hàng đợi. Các tổng trên chưa cho biết từng ticket nào đổi nhãn.

### Chuỗi điều tra

1. Nếu nhãn thật chưa đến, ghi trạng thái chờ. Soát số dòng, ID trùng, phân phối đầu ra và phiên bản dữ liệu. Các tín hiệu này giúp cảnh báo sớm, chưa chứng minh recall giảm.
2. Khi nhãn đến, ghép theo mã mẫu và phiên bản dữ liệu. Tách mẫu thiếu nhãn. Kiểm tra bộ quy tắc gán nhãn có thay đổi hay không.
3. Đối chiếu điểm dự đoán thô, ngưỡng quyết định và bảng ánh xạ nhãn. Thử lại cùng điểm với mapping cũ và với ngưỡng cũ trong hai phép thử độc lập.
4. Nếu sửa hậu xử lý đủ khôi phục nhóm ưu tiên, chỉ tạo lại các partition liên quan. Kiểm tra toàn tập sau khi ghép lại và bảo đảm không mất hoặc nhân đôi dòng.
5. Giữ kết quả chưa duyệt ở vùng tạm. Sau khi đạt ngưỡng do chủ nghiệp vụ chốt, chuyển tham chiếu tập chính thức sang bản đã duyệt. Nếu đã phát hành, đối soát nhóm đã nhận kết quả sai.

**Bằng chứng đóng sự cố** gồm ID job, snapshot, phiên bản mapping và ngưỡng, số mẫu có nhãn, ma trận nhầm lẫn, danh sách nhóm ảnh hưởng, chi phí chạy lại và người phê duyệt xuất bản.

## So sánh với agent có hành động

| Tình huống | Đơn vị kiểm tra | Phương án cần xem xét |
|---|---|---|
| RAG | Câu hỏi và tài liệu được phép | Chỉ mục, bộ truy xuất hoặc prompt |
| Batch | Mẫu và phiên bản dữ liệu | Giữ đầu ra, đổi mapping hoặc chạy lại một phần |
| [Agent gọi công cụ](quality-regression.md) | Tác vụ và trạng thái trước/sau | Giữ canary, phục hồi release và đối soát giao dịch |

Cả ba dùng chung lịch sử phiên bản, cơ chế lưu bằng chứng, phê duyệt và xác minh sau xử lý. Hành động cụ thể thuộc chính sách của từng workload.
