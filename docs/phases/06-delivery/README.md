# Phase 06 · Shadow, canary và khôi phục phiên bản

![Chim hoàng yến trước hai nhánh đường tàu và tín hiệu điều phối](../../figures/canary.webp)

**Mục tiêu** · Hoàn thành MVP tại staging. Ghép quy trình triển khai của Phase 02 với dữ liệu Phase 03–05 để người phụ trách release có thể ra quyết định và kiểm tra kết quả sau xử lý.

## Mẫu thiết kế · Phát hành tăng dần có người duyệt

```mermaid
flowchart TD
    B["Image và cấu hình đã định danh"] --> S["Shadow trên dữ liệu cô lập"]
    S --> Q{"Đủ mẫu và đạt yêu cầu?"}
    Q -->|Chưa| H["Giữ phiên bản ổn định, điều tra"]
    Q -->|Có| C["Canary giới hạn traffic staging"]
    C --> M{"Bảy lớp bằng chứng"}
    M -->|Thiếu dữ liệu| W["Giữ tỷ lệ và đo thêm"]
    W --> M
    M -->|Đạt và được duyệt| F["Tăng dần rồi xác minh"]
    M -->|Suy giảm| A["Dừng tăng và xin quyết định"]
    A -->|Được duyệt và tương thích| R["Phục hồi qua Git"]
    A -->|Bản cũ không tương thích| T["Cô lập tính năng và sửa tiếp"]
    R --> V["Đo lại trạng thái cuối"]
    T --> V
    F --> V
```

| Hình thức | Đầu vào | Ai tạo kết quả nghiệp vụ? |
|---|---|---|
| Replay | Tập ca đã lưu, được phép chạy lại | Hai bản trên hai bản sao tách biệt |
| Shadow | Nhân bản một phần yêu cầu đã lọc | Chỉ bản ổn định được ghi. Bản thử dùng công cụ giả lập |
| Canary | Phân một phần traffic cho bản thử | Mỗi tác vụ do đúng một bản xử lý, kể cả retry |

## Phạm vi công việc

1. Định nghĩa chính sách riêng cho từng loại tác vụ và phiên bản. Chốt mức suy giảm cho phép, cỡ mẫu hữu hiệu, thời gian đợi nhãn, độ trễ, ngân sách, điều kiện dừng và người duyệt trước khi chạy.
2. Chạy shadow, kiểm tra không ghi ngoài sandbox. Nếu đạt, thử tỷ lệ nhỏ rồi tăng từng bước. Ví dụ 5%, 25%, 100% khi bộ định tuyến hỗ trợ tỷ trọng. Ghi cả tỷ lệ yêu cầu thực nhận.
3. Kết nối bằng chứng của Phase 05 với đề xuất giữ nguyên, tăng tỷ lệ hoặc khôi phục. Lưu quyết định, người duyệt và digest đích.
4. Khi quay lại, kiểm tra tương thích database, model, prompt và công cụ. Đo lại chất lượng, độ trễ, chi phí và các tác vụ đang dở. Đối soát riêng tác vụ bị ảnh hưởng, vì phục hồi phần mềm không hoàn tác giao dịch đã ghi.

**Với workload batch** · Thay cơ chế chia traffic bằng chạy song song trên cùng tập nhỏ, so sánh chất lượng, duyệt xuất bản kết quả và giữ phiên bản dataset trước. Khi có lỗi, chặn xuất kết quả mới và đối soát các partition đã xử lý.

**Để sau** · Production tự động không người duyệt, traffic khách thật và triển khai đa vùng.

## Nghiệm thu MVP

- [ ] Chứng minh có thể giữ kết quả batch khi thiếu nhãn và truy được về bản dự đoán trước.
- [ ] Một release tốt vượt qua các bước và một release suy giảm bị giữ lại dù HTTP vẫn 200.
- [ ] Trường hợp mất telemetry hoặc thiếu mẫu không được tăng traffic. Thử thông báo quá hạn để tránh chờ vô hạn.
- [ ] Shadow không gây ghi lặp và mọi thay đổi traffic thực tế truy được về một người duyệt cùng phiên bản.
- [ ] Diễn tập khôi phục, xác nhận cả tỷ lệ thành công lẫn các ca được sửa trước đó. Trường hợp migration không tương thích phải chặn rollback.
- [ ] Lưu hồ sơ đủ bảy lớp, chỉ rõ dữ liệu nào không áp dụng, thời gian phát hiện, thời gian phục hồi, cảnh báo sai và chi phí.

Xem [luồng GitOps và rollback](../../delivery.md) cùng [kịch bản diễn tập](../../runbooks/quality-regression.md).

---

[← Phase 05](../05-investigation/README.md) · [Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md) · [Phase 07 →](../07-pilot/README.md)
