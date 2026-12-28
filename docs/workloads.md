# Một lõi dùng chung cho nhiều nghiệp vụ AI

[Trang đầu](../README.md) · [Đặc tả lõi](phases/01-core/specification.md) · [Nghiệm thu](acceptance.md)

![Đội kỹ thuật và chủ nghiệp vụ thống nhất tiêu chí đánh giá một hệ thống mới](figures/pilot.webp)

## 1. Ba câu hỏi phải tách riêng

1. **Hệ thống có thực thi được không?** Có thể nhìn qua độ trễ, tính sẵn sàng, lỗi xử lý theo lô hoặc lượng tài nguyên.
2. **Đầu ra AI có đủ chất lượng không?** Một câu trả lời có thể thiếu căn cứ, phân loại sai hoặc sai ngữ cảnh dù xử lý thành công.
3. **Mục tiêu nghiệp vụ có đạt không?** Một câu trả lời tốt có thể vẫn khiến người dùng phải mở lại yêu cầu. Kết quả thực có thể đến sau nhiều giờ hoặc không quan sát được.

Nền tảng giữ riêng ba trục này và chi phí. Khi thiếu nhãn nghiệp vụ, chỉ báo điều đã đo được. Không lấy HTTP, điểm do model tự chấm hoặc số lượt gọi công cụ làm đại diện mặc định cho kết quả cuối.

## 2. Phần dùng chung và phần do nghiệp vụ cung cấp

```mermaid
flowchart TB
    subgraph Sources["Các nguồn độc lập"]
        A["Hỏi đáp có truy xuất"]
        B["Phân loại theo lô"]
        C["Agent thao tác hệ thống"]
    end
    A --> T["Adapter và hợp đồng sự kiện"]
    B --> T
    C --> T
    T --> P["Project, workload, release và lần chạy"]
    P --> E["Đánh giá theo từng chính sách"]
    G["Nguồn nhãn, quy tắc và phiên bản evaluator"] --> E
    E --> S["So sánh và điều tra"]
    S --> D["Quyết định phù hợp từng nghiệp vụ"]
```

| Phần dùng chung | Phần do đội tích hợp khai báo |
|---|---|
| Định danh, phiên bản, thời gian, quyền truy cập, nhận sự kiện và loại trùng | Cách lấy sự kiện từ API, SDK, nhật ký, hàng đợi hoặc file |
| Lưu số đo, nhãn, nguồn đánh giá và lịch sử điều chỉnh | Mục tiêu, nhãn chuẩn, đơn vị, ngưỡng, chiều tốt/xấu và ngoại lệ |
| Ghép theo ca, so sánh theo nhóm, tổng hợp chi phí, theo dõi thay đổi | Khóa ghép, phân nhóm, hạn đợi nhãn, cách tính chi phí phù hợp |
| Điều tra, tham chiếu bằng chứng, lưu quyết định và kiểm tra sau xử lý | Công cụ được phép sử dụng, cách replay an toàn, người duyệt và cách phục hồi |

## 3. Ba bài kiểm chứng bắt buộc trong MVP

Đọc [diễn tập RAG và batch](runbooks/retrieval-and-batch.md) cùng [diễn tập agent](runbooks/quality-regression.md) để xem số liệu giả định và cách kiểm tra từng giả thuyết.

### A · Trợ lý RAG tra cứu chính sách nội bộ

**Một tác vụ** là một câu hỏi trong ngữ cảnh quyền truy cập và phiên bản kho tài liệu cụ thể. Bằng chứng gồm phiên bản chỉ mục, bộ truy xuất, tài liệu được phép, đoạn tham chiếu, câu trả lời đã lọc và đánh giá của người chấm.

- Chỉ số chính là tỷ lệ câu trả lời đủ căn cứ trên tập kiểm chứng. Đo thêm khả năng lấy đúng tài liệu, độ trễ, tỷ lệ từ chối hợp lý và chi phí một câu trả lời đạt.
- Tình huống lỗi là đổi chỉ mục khiến tài liệu liên quan biến mất khỏi kết quả truy xuất. Model và hạ tầng có thể không đổi.
- Thử riêng hai phiên bản retriever với cùng model và snapshot. Nếu phục hồi truy xuất sửa được lỗi, ưu tiên xử lý index thay vì rollback toàn bộ dịch vụ.
- Khi không có nguồn được phép đối chiếu, ghi chưa đủ bằng chứng. Nếu chính sách yêu cầu từ chối và hệ thống từ chối đúng thì đó là kết quả hợp lệ.

### B · Phân loại yêu cầu hỗ trợ theo lô

**Một tác vụ** là một mẫu trong tập dữ liệu. Mã job nhận diện cả lô. Một job thành công kỹ thuật vẫn có thể bỏ sót mẫu hoặc dự đoán sai hàng loạt. Không yêu cầu HTTP, LLM, tool call hoặc trace cho từng mẫu.

- Chỉ số chính là macro-F1 sau khi nhãn chuẩn sẵn sàng. Đo riêng recall của nhóm ưu tiên, tỷ lệ mẫu hoàn tất, độ trễ toàn lô và chi phí mỗi 1.000 mẫu hợp lệ.
- Tình huống lỗi là thay bảng ánh xạ nhãn khiến hai nhóm bị đảo. So sánh cùng tập mẫu và cùng phiên bản nhãn, kiểm tra ma trận nhầm lẫn. Không tính trung bình F1 của từng dòng.
- Khi nhãn tới muộn, trước hết báo tỷ lệ thiếu nhãn và biến động phân phối. Chỉ phân phối thay đổi chưa đủ kết luận độ chính xác giảm.
- Quyết định có thể là giữ file kết quả chưa xuất bản, sửa mapping và chạy lại partition bị ảnh hưởng. Không ép hệ thống batch phải chia traffic HTTP.

### C · Agent thực hiện thao tác có tác dụng phụ

**Một tác vụ** có thể là đặt lịch, cập nhật hồ sơ hoặc xác nhận đơn. Cần biết trạng thái trước/sau, quyền thao tác, thời hạn và cách chống ghi trùng. Một yêu cầu có thể có nhiều lần thử và nhiều lần gọi công cụ.

- Chỉ số chính là tỷ lệ chuyển đúng trạng thái trong thời hạn. Theo dõi chọn sai công cụ, đối số sai, timeout, ghi trùng và chi phí mỗi kết quả hợp lệ.
- Với ví dụ [95 → 62](runbooks/quality-regression.md), một giả thuyết là schema công cụ bị lệch. Replay trên bản sao cô lập và kiểm tra tác dụng thực qua nguồn trạng thái có thẩm quyền.
- Nếu công cụ đã ghi nhưng phản hồi bị mất, kiểm tra sổ trạng thái trước khi tạo thao tác tiếp theo. Rollback phần mềm không tự đảo một giao dịch đã hoàn tất.

## 4. Mở rộng sau khi kiểm chứng lõi

| Nghiệp vụ tiềm năng | Đơn vị đánh giá | Dữ liệu cần bổ sung | Quyết định |
|---|---|---|---|
| Dự báo nhu cầu | Mặt hàng, địa điểm và kỳ dự báo | Giá trị thực đến sau, cửa sổ thời gian, sai số theo nhóm | Dùng lại dự báo trước hoặc đổi mô hình theo nhóm |
| Kiểm tra hình ảnh | Ảnh hoặc sản phẩm kiểm tra | Nhãn xác nhận từ chuyên viên, chi phí bỏ sót và báo sai | Chuyển trường hợp chưa rõ sang duyệt |
| Chuyển giọng nói thành văn bản | Đoạn âm thanh hoặc phiên | Bản chép chuẩn, ngôn ngữ, độ trễ theo luồng | Đổi model hoặc cấu hình phục vụ |
| Gợi ý nội dung | Phiên và tập ứng viên | Nhóm thử nghiệm, hành vi đến muộn, quy tắc phân bổ | Giữ nhóm thử hoặc điều chỉnh chiến lược |

Các dòng mở rộng là ví dụ để kiểm tra thiết kế. Mỗi loại mới cần evaluator và dữ liệu đánh giá riêng trước khi công bố hỗ trợ.

## 5. Quy trình thêm một nghiệp vụ

1. Chọn đơn vị thành công, bên xác nhận, thời điểm có nhãn và hành vi khi thiếu nhãn.
2. Ánh xạ ID, sự kiện thực thi, kết quả, release và bằng chứng vào hợp đồng. Tách trường riêng ra khỏi cấu trúc bắt buộc.
3. Khai báo chỉ số, cách tổng hợp, phiên bản evaluator, chiều cải thiện và điều kiện so sánh. Không cộng macro-F1 với tỷ lệ hoàn tất hay độ trễ thành điểm chung.
4. Chuẩn bị ca đúng, sai, nhãn thiếu, đến muộn, sự kiện trùng, ca sửa được và ca mới hỏng. Xác định replay có an toàn không.
5. Chứng minh thêm tích hợp không buộc sửa đường nhận sự kiện, kho lưu chung và quy trình quản lý sự cố. Nếu bắt buộc đổi hợp đồng, ghi lý do, phiên bản mới và cách tương thích ngược.

**Mức hỗ trợ phải ghi riêng** · Dữ liệu giả qua hợp đồng, tích hợp thật, thử replay, chạy trên AWS và kiểm chứng với khách hàng là các mức khác nhau. MVP đề xuất ba bộ kịch bản tham chiếu, tối thiểu một luồng AI thật trực tuyến và một tác vụ batch thật. Pilot kiểm tra thêm môi trường của bên ngoài.
