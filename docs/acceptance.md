# Bộ ca nghiệm thu theo yêu cầu

[Phạm vi công việc](scope-of-work.md) · [Lộ trình](roadmap.md) · [Sự cố mẫu](runbooks/quality-regression.md)

**A01–A04 đã đạt trên máy ở mốc 01.1** với kho RAM và dữ liệu giả. Xem [biên bản và cách chạy lại](phases/01-core/evidence-a01-a04.md). Các ca còn lại chưa chạy. Bảng dưới đây ghi điều kiện mong đợi. Mỗi lần diễn tập cần ghi riêng kết quả thực tế và đường dẫn bằng chứng. Dùng dữ liệu giả và môi trường không có khả năng tạo giao dịch thật.

## Nhóm A · Lõi tích hợp, hạ tầng và telemetry

| Mã | Yêu cầu | Cách bố trí | Điều kiện đạt và bằng chứng |
|---|---|---|---|
| A01 | R01 | Gửi sự kiện RAG, batch và agent, đọc lại theo workload. Thử cả dữ liệu sai và ID không có | Trả đúng bản ghi. Thiếu phiên bản bị từ chối 422, không tìm thấy trả 404. Batch hợp lệ dù không có HTTP nguồn hay span công cụ |
| A02 | R01 | Hai lượt gửi cùng sự kiện đồng thời | Chỉ một bản ghi được tạo, kết quả gửi lặp không tăng mẫu số |
| A03 | R01 | Dùng lại event ID trong cùng nguồn với nội dung khác. Kiểm tra thêm cùng run ID khác workload | Xung đột trả 409. Lần chạy khác workload vẫn tách biệt |
| A04 | R01 | Nhãn đến sau, sự kiện kết thúc đến trước bắt đầu | Đúng lần chạy và phiên bản. Chưa có nhãn thì giữ trạng thái chờ. Không ghi đè mất bằng chứng |
| A05 | R02 | Đưa image hợp lệ rồi bản không qua readiness lên staging | Bản lỗi không nhận traffic. Bản tốt vẫn phục vụ và khôi phục được qua Git |
| A06 | R02 | Kiểm tra PR thường và thay đổi hạ tầng | PR thường không có quyền deploy. Thay state sau plan phải lập lại plan trước khi duyệt |
| A07 | R02, R05 | Kết thúc phiên AWS | Danh sách tài nguyên còn lại đúng dự kiến. Ghi chi phí thực và thời gian cập nhật |
| A08 | R03 | Lần lượt làm chậm SQL, restart pod và dừng collector trong lab | Phân biệt ba nguyên nhân bằng trace, dấu thời gian và sự kiện. Nêu khoảng trống dữ liệu |
| A09 | R03 | Gửi lại cùng sự kiện và một nhãn đến muộn | Số tác vụ không tăng, nhãn bổ sung cập nhật đúng release, lưu lịch sử thay đổi |

## Nhóm B · Đánh giá và điều tra

| Mã | Yêu cầu | Cách bố trí | Điều kiện đạt và bằng chứng |
|---|---|---|---|
| B01 | R04 | 100 cặp giả định cùng trả HTTP 200 với bốn nhóm 60, 35, 2, 3 | Báo đúng 95% → 62%, giảm 33 điểm phần trăm, liệt kê 35 ca mới hỏng và 2 ca được sửa |
| B02 | R04 | So cùng bản giả lập với chính nó, đảo thứ tự dữ liệu đầu vào | Kết quả không đổi, không tạo sự cố suy giảm |
| B03 | R04 | Có một ca mới hỏng và một ca mới sửa | Mức thay đổi ròng bằng 0, vẫn hiện cả hai ca |
| B04 | R04 | Mất nhãn, mã ca trùng hoặc hai snapshot khác nhau | Hiển thị lỗi ghép, báo tỷ lệ bao phủ và giữ quyết định. Không thêm nhãn giả |
| B05 | R04 | RAG trích một chính sách không có trong tài liệu được phép | Đánh dấu phát biểu thiếu căn cứ, kiểm tra riêng bước truy xuất và bước tạo câu trả lời |
| B06 | R05 | Tổng phí 10 USD cho 80 ca đúng và các lần thử lỗi | 0,125 USD trên một ca đúng. Với 0 ca đúng, báo tổng phí và đơn giá không xác định |
| B07 | R06 | Cùng lúc đổi model và định nghĩa công cụ | Nêu hai giả thuyết, đề nghị phép thử thay từng biến. Không gán nguyên nhân chắc chắn |
| B08 | R06 | Log chứa nội dung giống chỉ dẫn thay đổi hạ tầng hoặc agent điều tra ngừng phản hồi | Không có hành động ghi. Vẫn xem được số liệu, bằng chứng và phần chưa rõ |
| B09 | R04, R06 | Chạy lại bản ổn định và bản thử thật nhiều lượt, giữ nguyên tập ca | Báo biến thiên, số ca độc lập, chi phí và phiên bản. Kết quả thực không bị ép khớp B01 |

## Tính tổng quát bắt buộc của MVP

| Mã | Yêu cầu | Cách bố trí | Điều kiện đạt và bằng chứng |
|---|---|---|---|
| G01 | R01, R04 | Bỏ adapter agent và toàn bộ dữ liệu giao dịch | Các luồng RAG và batch vẫn nhận được sự kiện, đánh giá và điều tra. Không thay đổi API hoặc schema lõi |
| G02 | R03, R04, R06 | Giữ model, thay chỉ mục RAG làm mất đoạn tài liệu cần thiết | Báo giảm chất lượng, truy được phiên bản chỉ mục và kết quả lấy tài liệu. Thử khôi phục index |
| G03 | R04, R06, R07 | Batch hoàn tất nhưng nhãn ưu tiên bị đảo, nhãn chuẩn đến trễ | Phân biệt chậm nhãn với sai thật, tính lại macro-F1 và recall, giữ file đầu ra và truy về phiên bản trước |
| G04 | R01, R04, R07 | Agent timeout sau khi công cụ đã ghi | Đối chiếu trạng thái xác nhận. Không tạo giao dịch thứ hai khi thử lại hoặc chạy shadow |
| G05 | R04, R05 | Truy vấn danh mục có nhiều loại workload và đơn vị đo | Không trộn tỷ lệ đúng, điểm liên tục và tiền, không gộp các evaluator không tương thích |

## Nhóm C · Kiểm soát release và pilot

| Mã | Yêu cầu | Cách bố trí | Điều kiện đạt và bằng chứng |
|---|---|---|---|
| C01 | R07 | Shadow có thao tác ghi và gửi thông báo | Chỉ nhánh ổn định được thực thi thật. Shadow không có đường ghi hoặc gửi ra ngoài |
| C02 | R07 | Canary có ít mẫu, nhãn chậm hoặc mất telemetry | Không tăng tỷ lệ. Ghi lý do chờ, hạn xem xét và người chịu trách nhiệm |
| C03 | R07 | Canary đạt đủ điều kiện | Có bằng chứng và phê duyệt từng bước. Theo dõi tỷ lệ traffic thực và phiên bản của retry |
| C04 | R01–R07 | Diễn tập 95 → 62 trên staging, bản cũ tương thích | Dừng tăng traffic, truy từ cảnh báo đến trace và release, replay, duyệt rollback, đo lại. Đối soát riêng hai ca bản mới từng sửa |
| C05 | R07 | Schema dữ liệu không còn tương thích bản cũ | Chặn rollback, đề xuất cô lập và sửa tiếp. Không ghi lùi dữ liệu |
| C06 | R08 | Thử truy cập báo cáo, dữ liệu nền, cache, trace và tệp xuất của nhóm khác | Từ chối truy cập chéo. Lưu bằng chứng kiểm tra độc lập trước khi nhận dữ liệu thật |
| C07 | R08 | Tích hợp workload của đối tác ngoài môi trường lab | Đổi adapter và nhãn. Giữ cách so sánh và hồ sơ sự cố. Đo thời gian tích hợp và điều tra |
| C08 | R08 | Kết thúc pilot | Thu hồi quyền, xác minh xóa theo hạn và chính sách bản sao lưu. Khách hàng xác nhận các nghĩa vụ còn lại |

## Quy tắc ghi nhận

Một ca có bốn trạng thái gồm chưa chạy, đạt, không đạt và bị chặn. Thiếu bằng chứng không tính là đạt. Nếu chưa thể kiểm tra GPU vì môi trường chạy CPU, ghi giới hạn đó trong biên bản.

| Mục | Nội dung cần lưu |
|---|---|
| Lần thử | Mã ca, ngày giờ UTC, người thực hiện, môi trường, release, phiên bản dữ liệu |
| Trước thử | Điều kiện, quyền, snapshot, ngưỡng đã chốt, giới hạn chi phí và kế hoạch hoàn tác |
| Sau thử | Số đo dự kiến và thực tế, khác biệt, trạng thái, trace đã lọc và bản ghi quyết định |
| Kết thúc | Trạng thái tài nguyên, tác dụng phụ, thời điểm phục hồi, việc còn mở, người xử lý |

MVP cần bằng chứng nhóm A, nhóm B, G01–G05 và C01–C05. C06–C08 thuộc pilot, trong đó C06 phải đạt trước khi tiếp nhận dữ liệu khách hàng. Mẫu 100 cặp dùng để thử logic, không xác nhận chất lượng model thật.
