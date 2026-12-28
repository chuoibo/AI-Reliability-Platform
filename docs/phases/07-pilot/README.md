# Phase 07 · Thử nghiệm với đội sử dụng thứ hai

![Kỹ sư và khách hàng cùng xem mô hình hệ thống trong buổi đánh giá pilot](../../figures/pilot.webp)

**Mục tiêu** · Kiểm tra phần nào của MVP dùng lại được trong môi trường của khách hàng và liệu khách hàng có sẵn sàng trả phí để giảm thời gian điều tra.

## Mẫu thiết kế · Cùng hợp đồng, tách dữ liệu từng khách hàng

```mermaid
flowchart LR
    A["Ứng dụng nhóm A"] --> X["Adapter A"]
    B["Ứng dụng nhóm B"] --> Y["Adapter B"]
    X --> G["Xác thực nguồn và quyền"]
    Y --> G
    G -->|Phạm vi A| DA[("Dữ liệu A")]
    G -->|Phạm vi B| DB[("Dữ liệu B")]
    DA --> RA["Báo cáo A"]
    DB --> RB["Báo cáo B"]
```

Pilot kiểm tra khả năng chuyển sang ứng dụng do đối tác sở hữu. Ví dụ, một đội vận hành chatbot muốn phân biệt việc trả lời có căn cứ với việc khách còn phải mở lại yêu cầu sau 24 giờ. Họ cung cấp adapter và chính sách nhãn đến muộn. Nền tảng giữ nguyên quy trình tiếp nhận, điều tra và ghi quyết định.

## Phạm vi công việc

- Phỏng vấn đội có lịch phát hành model thường xuyên. Hỏi về sự cố gần nhất, thời gian tìm nguyên nhân, quy trình hiện hành và người có quyền mua.
- Thống nhất dữ liệu được phép gửi, nơi lưu, thời hạn lưu, quyền xem, quy trình xóa và cách kết thúc pilot. Chạy dữ liệu giả trước.
- Xác định khách hàng từ thông tin xác thực. Kiểm thử phân quyền xuyên API, trace, cache, hàng đợi, object storage, xuất báo cáo và tác vụ nền. Có quota và nhật ký truy cập.
- Đo thời gian tích hợp và so sánh điều tra có/không có nền tảng trên tập sự cố tương đương. Ghi số cảnh báo sai, ca bỏ sót, thời gian phát hiện và khôi phục.
- Ước tính chi phí theo 1.000 trace, số lần replay, lưu trữ và hỗ trợ. Đề xuất phí pilot theo mức sử dụng đo được. Ghi nhận mức phí khách hàng sẵn sàng thử.

## Bàn giao và quyết định

| Câu hỏi | Bằng chứng cần có |
|---|---|
| Có dùng lại được? | Báo cáo tích hợp, số giờ thực hiện và phần phải sửa trong lõi |
| Có bảo vệ dữ liệu? | Kết quả kiểm tra truy cập chéo, xóa, khôi phục và thu hồi quyền |
| Có đáng trả tiền? | So sánh với quy trình cũ, chi phí phục vụ và phản hồi của người quyết định mua |

- [ ] Người dùng thứ hai tự tìm được một lỗi và trích xuất bằng chứng qua nền tảng.
- [ ] Không chuyển sang dữ liệu thật nếu chưa qua kiểm tra cách ly và chưa thống nhất quyền sử dụng.
- [ ] Đưa ra quyết định tiếp tục, thu hẹp hoặc dừng với lý do định lượng. Chỉ coi là có tín hiệu thương mại khi có cam kết cụ thể từ khách hàng.

**Để sau** · Thanh toán tự phục vụ, mở rộng nhiều vùng, Azure, GPU riêng và SLA thương mại. Từng hạng mục cần nhu cầu thực tế và dự toán vận hành.

---

[← Phase 06](../06-delivery/README.md) · [Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md)
