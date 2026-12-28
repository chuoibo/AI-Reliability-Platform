# Scope of Work · Độ tin cậy của một lần phát hành AI

[Trang đầu](../README.md) · [Lộ trình](roadmap.md) · [Bộ ca nghiệm thu](acceptance.md) · [Quy ước đo](measurement.md)

![Đội vận hành và khách hàng cùng xem xét một quy trình AI](figures/pilot.webp)

**Phạm vi đề xuất, đang rà soát.** Tài liệu này xác định vấn đề, yêu cầu và cách quyết định đã làm đủ hay chưa. Các con số về tải và thời gian là mục tiêu thử nghiệm đề xuất. Chưa có benchmark thực tế hay cam kết dịch vụ.

## 1. Vì sao cần một nền tảng chung?

Suy giảm chất lượng có thể bắt nguồn từ model, cách chuẩn hóa dữ liệu, chỉ mục truy xuất, prompt, công cụ, quyền truy cập hoặc chính hạ tầng phục vụ. Một hệ thống dễ vận hành cần nối các thay đổi này với kết quả người dùng nhận được, kể cả khi trạng thái máy chủ và mã HTTP không đổi.

**Đơn vị phân tích là tác vụ do từng nghiệp vụ định nghĩa.** Một lần chạy có thể gồm nhiều request, nhiều lần inference, nhiều bước công cụ hoặc chỉ một dòng trong file dự đoán. Mỗi lần thử có chi phí riêng. Kết quả cuối chỉ được tính một lần trên từng tiêu chí cho mỗi tác vụ và phiên bản.

| Mức quan sát | Hỏi đáp RAG | Phân loại batch | Agent có công cụ |
|---|---|---|---|
| Kỹ thuật | Có trả lời trước hạn? | Job đọc đủ mẫu? | Tool có phản hồi? |
| Chất lượng AI | Trả lời có căn cứ? | Đúng nhóm theo nhãn? | Đúng công cụ và đối số? |
| Nghiệp vụ | Người dùng có mở lại yêu cầu? | Mẫu gấp có bị bỏ sót? | Trạng thái hệ thống có đổi đúng một lần? |
| Thay đổi cần xét | Index, quyền, reranker, model | Tiền xử lý, model, ánh xạ nhãn | Prompt, model, schema, dịch vụ |
| Quyết định | Phục hồi index hoặc giữ thử nghiệm | Chặn file đầu ra, chạy lại một phần | Giữ traffic, khôi phục release, đối soát |

**Phạm vi chung** là thu thập, liên kết, đánh giá, so sánh, điều tra và hỗ trợ quyết định. Điểm mở rộng là adapter dữ liệu, evaluator, chính sách ngưỡng và hành động phục hồi. Xem [đặc tả ba workload và cách thêm nghiệp vụ](workloads.md).

## 2. Ai dùng, ai chịu trách nhiệm?

| Vai trò | Trách nhiệm trong phạm vi | Quyền thay đổi |
|---|---|---|
| Chủ quy trình | Xác định trạng thái đúng, hạn xử lý, trường hợp ngoại lệ và mức thiệt hại | Duyệt tiêu chí nghiệp vụ |
| AI Engineer | Tạo bộ ca có nhãn, kiểm tra model, prompt, công cụ và lỗi mới | Đề xuất cấu hình mới |
| SRE / người trực | Xác nhận mức ảnh hưởng, đọc telemetry, điều tra và đo phục hồi | Giữ rollout trong phạm vi đã giao |
| Người phụ trách release | Chịu trách nhiệm quyết định tăng traffic, quay lại hoặc sửa tiếp | Duyệt thay đổi phiên bản và lưu lý do |
| Chủ hạ tầng | Quản lý vai trò cloud, ngân sách, hạ tầng và dữ liệu lưu giữ | Duyệt thay đổi hạ tầng |
| Agent hỗ trợ điều tra | Tìm bằng chứng, tóm tắt và đề xuất các bước phân biệt nguyên nhân | Chỉ đọc nguồn đã cho phép |

Một người có thể kiêm nhiều vai trò trong lab. Dù vậy, cần ghi rõ hành động nào do con người quyết định, hành động nào do pipeline thực thi.

## 3. Luồng nghiệp vụ và màn hình dự kiến

### Trước khi phát hành

1. Chọn ứng dụng, tác vụ, bản đang phục vụ, bản đề xuất và bộ dữ liệu được phép dùng. Ghim các thành phần áp dụng cho workload, bao gồm phiên bản dữ liệu và chính sách đánh giá.
2. Kiểm tra khả năng chạy lại an toàn, tình trạng nhãn, độ bao phủ và chi phí dự kiến. Nếu không đủ điều kiện, hiển thị trở ngại cụ thể.
3. Chạy hai bản trên cùng tập đầu vào độc lập. Tách ca mới hỏng, ca được sửa, ca cùng đúng, ca cùng sai và ca chưa rõ. Mở được bằng chứng từng cặp.

### Trong khi phát hành

1. Với online, chạy shadow cô lập rồi thử canary ở staging. Với batch, chạy đối chiếu trên bản sao và kiểm tra trước khi công bố dữ liệu.
2. So sánh các nhóm lưu lượng theo cùng loại tác vụ, thời gian và điều kiện. Hiển thị mẫu số, nhãn còn chờ, p95, ngân sách và lỗi theo phiên bản.
3. Khi phát hiện suy giảm, giữ tỷ lệ traffic hoặc chặn xuất bản batch rồi mở sự cố có liên kết release. Cảnh báo lặp làm giàu hồ sơ đang mở. Bảo toàn mốc phát hiện đầu tiên.

### Khi điều tra và khôi phục

1. Người trực chọn một nhóm lỗi và xem các bước thực thi đầu tiên khác nhau giữa hai trace hoặc hai kết quả theo mẫu. Đối chiếu với timeline deploy, hạ tầng, model và chi phí.
2. Kiểm tra từng giả thuyết bằng phép thử cô lập. Nếu không thể tái hiện an toàn, nêu rõ bằng chứng còn thiếu và tiếp tục điều tra thủ công.
3. Trình bày bản đích, tác động của việc quay lại, tương thích dữ liệu và các ca có thể hỏng lại. Người duyệt chọn phương án kèm lý do.
4. Đo lại sau xử lý, xác nhận không phát sinh ghi trùng. Mở việc đối soát các giao dịch đã sai. Chỉ đóng sự cố khi đủ thời gian theo dõi và bằng chứng phục hồi.

| Màn hình MVP | Nội dung ưu tiên | Thao tác của người dùng |
|---|---|---|
| Tổng quan release | Bản ổn định và bản thử, thời gian, traffic, tỷ lệ đúng, nhãn, p95, chi phí | Chọn tác vụ và cửa sổ so sánh |
| So sánh ca | Bảng chuyển đúng/sai, lỗi xếp theo số ca, ví dụ đại diện | Mở hai trace, xem nguồn nhãn, chọn replay |
| Hồ sơ sự cố | Mức ảnh hưởng, dòng thời gian, giả thuyết và bằng chứng trái chiều | Kiểm tra nguồn, đánh dấu thiếu bằng chứng |
| Quyết định | Phương án, bản đích, người duyệt, rủi ro và điều kiện xác nhận | Ghi quyết định, theo dõi sau thay đổi, xuất biên bản |

## 4. Hạng mục bàn giao theo yêu cầu

| Mã | Phạm vi phải bàn giao | Phase | Cách chứng minh |
|---|---|---|---|
| R01 | Reliability API, hợp đồng sự kiện, khóa nhận một lần và nhãn đến muộn | 01 | Cùng lõi nhận cả RAG, batch và agent, không bắt buộc trường ngành |
| R02 | Image có định danh, hạ tầng lặp lại, quyền tạm thời, điều kiện dừng và thu hồi | 02 | Triển khai và quay lại hai phiên bản trên AWS |
| R03 | Liên kết hạ tầng, API, DB, công cụ, model và release | 03 | Chọn từ cảnh báo xuống đúng trace và pod |
| R04 | So sánh chất lượng theo cặp, lỗi công cụ và phát biểu thiếu căn cứ | 04 | Báo cáo bài thử chuẩn, đối chứng và kết quả model thật tách riêng |
| R05 | Chi phí cloud, inference và chi phí cho một tác vụ đúng | 02, 04 | Bảng phân bổ có đơn vị, thời gian và nguồn giá |
| R06 | AI hỗ trợ điều tra, có bằng chứng và nêu điểm chưa rõ | 05 | Hồ sơ sự cố cho ca biết nguyên nhân và ca có nhiều biến thay đổi |
| R07 | Shadow, canary, duyệt xuất bản batch, khôi phục và đối soát | 06 | Diễn tập đầu cuối khi HTTP 200 nhưng chất lượng giảm |
| R08 | Tích hợp với hệ thống đối tác, phân quyền, vòng đời dữ liệu và khảo sát khả năng trả phí | 07 | Báo cáo pilot, thử truy cập chéo và điều kiện tiếp tục |

## 5. Mức tải và độ tin cậy cần khảo sát

Mục tiêu dưới đây giúp quy hoạch phép đo. Sau khi có baseline trên máy thực, ghi phần cứng, phiên bản, giới hạn ngân sách và hiệu chỉnh trước buổi nghiệm thu.

| Bài thử | Giả định ban đầu | Chỉ số cần báo |
|---|---|---|
| Đánh giá có nhãn | 100 ca cố định × 2 release. Nếu chạy 3 lượt mỗi bản thì có 600 lần chạy, vẫn chỉ có 100 ca độc lập | Ma trận cặp, bao phủ, biến thiên và chi phí |
| Tải ổn định | Agent mô phỏng, 5 tác vụ/giây trong 10 phút, xấp xỉ 3.000 tác vụ | Throughput, p50, p95, p99, CPU, RAM, sự kiện mất/trùng |
| Tải tăng | Tăng từ 5 tới 20 tác vụ/giây trong 2 phút với dữ liệu giả | Độ dài hàng đợi, thời gian scale, backlog sau khi trở về tải thường |
| Tổn phí quan sát | Cùng cấu hình, cùng tải có và không bật thu thập | Đề xuất p95 tăng tối đa 10% tại tải ổn định. Báo cả số mili giây nếu baseline nhỏ |
| Chậm nhận nhãn | Cố tình giữ lại kết quả của một nhóm ca rồi gửi bổ sung | Báo thiếu bằng chứng, cập nhật đúng cửa sổ và không tăng số tác vụ |
| Mất bộ thu | Ngắt thu telemetry trong lab rồi phục hồi | Ứng dụng vẫn xử lý, khoảng mất dữ liệu được ghi nhận, không tự tăng canary |
| Khôi phục release | Giữ sẵn bản tốt, quyền duyệt và dữ liệu tương thích | Mục tiêu lab từ phê duyệt đến phục vụ lại bản tốt trong 10 phút. Đo riêng thời gian xác minh nghiệp vụ |

**Ước tính dung lượng minh họa** · 3.000 tác vụ × 8 span/tác vụ × 1 KiB/span ≈ 23,4 MiB dữ liệu span thô. Phải đo thêm log, metrics, chỉ mục, nén, sao chép và thời gian lưu. Dùng tải giả cho bài stress. Đặt giới hạn số lượt gọi model thật trước bài đo chi phí.

## 6. Rủi ro và giới hạn nghiệm thu

| Rủi ro | Dấu hiệu | Phản ứng dự kiến |
|---|---|---|
| Mẫu số thay đổi | Bản thử nhận nhiều ca khó hơn | Tách nhóm và chạy lại trên cùng bộ ca |
| Mất nhãn có chọn lọc | Ca thất bại hay rơi khỏi tập đánh giá | Báo bao phủ từng bản và dừng kết luận |
| Tool đã ghi trước khi timeout | Retry có thể tạo tác dụng phụ | Tra sổ trạng thái theo khóa, chống ghi lặp |
| Model đổi sau cùng một tên | Hai lần replay không còn tương đương | Ghi revision khả dụng, đánh dấu khả năng tái hiện hạn chế |
| Agent nêu nguyên nhân tưởng tượng | Không có trace hoặc phép thử làm chứng | Hiển thị giả thuyết chưa xác minh, chặn đề xuất tự động |
| Hạ tầng quan sát cũng gặp sự cố | Mọi biểu đồ cùng trống | Có tín hiệu độc lập ngoài cụm trước pilot |
| Chi phí replay tăng nhanh | Lặp dữ liệu lớn hoặc gọi model nhiều lần | Giới hạn số ca, thời gian, chi phí và quyền chạy |
| Quay lại phiên bản không tương thích | Bản cũ cần dữ liệu/schema đã bị bỏ | Chặn rollback, cô lập chức năng và sửa bản hiện tại |

## 7. Hoàn thành ở mức nào?

- **Hoàn thành thiết kế** khi phạm vi, phụ thuộc, thước đo, ca nghiệm thu và quyền quyết định của mỗi phase đều truy được từ tài liệu. Việc duyệt ngưỡng và chi phí thực tế diễn ra trước từng thử nghiệm.
- **Hoàn thành MVP** khi R01–R07 qua các ca nghiệm thu với ba bộ kịch bản, tối thiểu một luồng AI thật trực tuyến và một batch thật trong môi trường thử và có hồ sơ đủ để người khác lặp lại. Nếu không dùng GPU, phải ghi rõ phần đó chưa được kiểm chứng trên phần cứng thật.
- **Sẵn sàng pilot** khi có cách ly, vòng đời dữ liệu, quyền sử dụng và cơ chế thu hồi. R08 kiểm chứng giá trị ngoài bài mẫu. Không suy từ việc chạy được lab ra nhu cầu mua.
- **Ngoài cam kết MVP** gồm agent tự sửa production, dịch vụ hỗ trợ 24/7, hạ tầng đa vùng, huấn luyện foundation model, thanh toán tự phục vụ và chứng nhận tuân thủ. Mở rộng cần nêu yêu cầu mới, tác động chi phí, phụ thuộc và ca nghiệm thu bổ sung.
