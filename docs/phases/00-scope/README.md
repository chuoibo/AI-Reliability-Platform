# Phase 00 · Bài toán, phạm vi và tiêu chí thành công

![Phòng vận hành và tín hiệu cần tìm nguyên nhân](../../figures/operations.webp)

**Đang rà soát tài liệu** · Chưa cần code hay tài khoản AWS.

[Phạm vi chi tiết R01–R08](../../scope-of-work.md) · [Bộ ca nghiệm thu](../../acceptance.md)

## Quyết định cần hỗ trợ

Đội vận hành cần biết một thay đổi model, dữ liệu, hạ tầng hoặc cấu hình có làm giảm kết quả thực tế không. Quyết định tiếp theo có thể là chặn xuất bản dự đoán, khôi phục chỉ mục tìm kiếm, giữ canary, quay lại model cũ hoặc thu thêm nhãn. [Ba tình huống tham chiếu](../../workloads.md) kiểm tra các kiểu quyết định khác nhau.

| Người dùng | Câu hỏi | Đầu ra hữu ích |
|---|---|---|
| SRE / người trực | Hỏng ở đâu và ảnh hưởng bao nhiêu yêu cầu? | Dòng thời gian, nhóm lỗi, trace đại diện |
| AI Engineer | Model, prompt hay hợp đồng công cụ gây ra thay đổi? | Cặp đầu vào giống nhau, kết quả hai bản, phép thử cô lập |
| Release owner | Có nên tăng traffic hoặc quay lại bản trước? | Lợi ích, rủi ro, chi phí và điều kiện phục hồi |
| Người mua tiềm năng | Sản phẩm tiết kiệm bao nhiêu công điều tra? | So sánh với quy trình hiện có tại pilot |

## Mẫu thiết kế · Tách phản hồi kỹ thuật khỏi kết quả nghiệp vụ

```mermaid
flowchart LR
    U["Tác vụ online hoặc batch"] --> A["Hệ thống AI"]
    A --> H["Trạng thái thực thi"]
    A --> T["Dự đoán hoặc hành động"]
    T --> L["Nguồn đánh giá độc lập"]
    H --> J["Đối chiếu cùng yêu cầu"]
    L --> J
    J --> R["Điểm số, kết quả và độ bao phủ"]
```

Một hệ thống dự đoán có thể cần nhãn đến vào hôm sau, trợ lý RAG cần bằng chứng trong tài liệu được phép đọc, còn agent có thể cần biên nhận giao dịch. Độ tin cậy vận hành, chất lượng đầu ra và kết quả nghiệp vụ được đo riêng.

## Phạm vi phải chốt

- Chọn ba kịch bản thuộc ba kiểu workload. Khai báo tiêu chí, nguồn đánh giá và cặp phiên bản riêng cho từng kịch bản. Mỗi lần chạy có mã riêng, hai lần dùng cùng ca và bản chụp dữ liệu.
- Xác định nguồn dữ liệu cho [bảy lớp](../../../README.md). Tách dữ liệu đo được, dữ liệu mô phỏng và giả thuyết.
- Chốt hai tình huống đối chứng. Một bản mới có suy giảm, một bản không đổi. Thêm ca thiếu nhãn để kiểm tra hệ thống biết khi nào chưa thể kết luận.
- Định nghĩa chu trình từ phát hiện đến xác minh sau khôi phục. Con người quyết định thay đổi hệ thống.

**Ngoài phạm vi** · Viết dịch vụ, mua GPU, tạo tài nguyên cloud, tự động sửa production, xây nền tảng thương mại điện tử đầy đủ và cam kết SLA.

## Bàn giao và nghiệm thu

Đầu ra là [kiến trúc](../../architecture.md), [lộ trình](../../roadmap.md), [quy ước đo lường](../../measurement.md), [thiết kế cloud](../../delivery.md) và [kịch bản sự cố](../../runbooks/quality-regression.md).

- [ ] Người đọc phân loại được ba trường hợp đúng, sai và chưa rõ mà không dùng câu trả lời của agent làm nhãn chuẩn.
- [ ] Giải thích được vì sao giảm ròng 33 điểm phần trăm có thể đi kèm 35 ca mới hỏng.
- [ ] Xác định được ai duyệt rollback, bằng chứng cần xem và trường hợp phải giữ nguyên.
- [ ] Giải thích cách thêm nghiệp vụ mà không đổi phần lõi. Nêu rõ trường nào chỉ áp dụng cho agent.

---

[Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md) · [Phase 01 →](../01-core/README.md)
