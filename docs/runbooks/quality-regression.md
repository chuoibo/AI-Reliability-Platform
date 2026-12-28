# Xử lý sự cố khi HTTP thành công nhưng tác vụ thất bại

[Trang đầu](../../README.md) · [Chỉ số](../measurement.md) · [Quy trình phát hành](../delivery.md)

![Một kiện hàng gặp lỗi dù băng chuyền vẫn đang chạy](../figures/orders.webp)

## Kịch bản C · Agent xác nhận đơn hàng

Đây là ví dụ riêng cho nghiệp vụ có tác dụng phụ. Xem thêm [kịch bản A và B](../workloads.md) cho hệ thống RAG và phân loại theo lô.

Bản v1 và v2 cùng trả HTTP 200 cho 100 yêu cầu thử nghiệm. CPU, GPU và độ trễ giả định không đổi. Sổ đơn cho thấy chỉ 62 đơn ở v2 hoàn thành đúng, trong khi v1 có 95. Bảng dưới là **một cách phân rã có thể xảy ra**. Muốn biết chính xác từng ô cần đối chiếu từng cặp, vì hai tỷ lệ tổng không đủ để suy ra bảng.

| Trạng thái v1 | v2 đúng | v2 sai | Tổng |
|---|---:|---:|---:|
| Đúng | 60 | 35 | 95 |
| Sai | 2 | 3 | 5 |
| Tổng | 62 | 38 | 100 |

**Điểm cần chú ý** · 35 ca chuyển từ đúng thành sai, hai ca chuyển ngược lại. Mức giảm ròng là 33 điểm phần trăm. Nếu quay lại v1 thì hai ca v2 đã sửa cũng cần được xử lý.

## Theo dấu một đơn

```mermaid
sequenceDiagram
    participant A as Agent
    participant V as Kiểm tra đối số
    participant D as Sổ đơn hàng
    participant E as Bộ đánh giá
    A->>V: v1 gửi đúng mã đơn
    V->>D: Xác nhận trên bản sao A
    D-->>E: Đã xác nhận đúng một lần
    A->>V: v2 đổi tên trường
    V-->>A: Sai đối số
    A-->>E: HTTP 200
    E->>D: Kiểm tra bản sao B khi hết hạn
    D-->>E: Đơn vẫn chờ
```

Giả thuyết đầu tiên là v2 truyền `id` trong khi công cụ đòi `order_id`. Kiểm tra trace bước xác thực. Nếu lỗi xảy ra trước khi tới Order Service thì khó giải thích bằng độ trễ SQL. Chạy hai model trên cùng schema để phân biệt thay đổi model với lỗi tương thích công cụ. Không coi HTTP 200 là bằng chứng duy nhất về sức khỏe hạ tầng.

## Quy trình dự kiến tại staging ở Phase 06

| Thứ tự | Việc người trực thực hiện | Bằng chứng cần giữ |
|---|---|---|
| Khoanh vùng | Tạm dừng tăng canary. Xác định release, môi trường, khung UTC và nhóm bị ảnh hưởng | Digest, model, prompt, schema, tỷ lệ lưu lượng |
| Kiểm tra phép đo | Xem tỷ lệ thiếu nhãn, độ trễ ghi trạng thái, mất span, thay đổi mẫu số và tập khách | Số yêu cầu, nhãn hợp lệ, số chưa rõ, retry |
| Loại trừ phụ thuộc | Xem CPU, RAM, GPU nếu có, restart, p95, kết nối DB, 5xx và timeout cùng cửa sổ | Dashboard, dấu thời gian, dữ liệu thiếu |
| Tìm bước lệch | Đọc cặp trace, công cụ, phiên bản schema, mã lỗi và trạng thái cuối | Ca hỏng, ca được sửa, ca vẫn sai và đối chứng |
| Chạy lại | Dùng snapshot cô lập. Đổi riêng model rồi thử riêng prompt/schema | Manifest thí nghiệm, số lần lặp, kết quả và chi phí |
| Ra quyết định | Nếu suy giảm nhất quán, đề xuất bản tốt đã biết. Nếu thiếu dữ liệu, giữ canary và điều tra thêm | Người duyệt, lý do, thời hạn kiểm tra lại |
| Phục hồi | Kiểm tra tương thích DB và công cụ trước khi đổi bản qua GitOps. Chạy lại cả ca lỗi lẫn ca được sửa | Digest thực chạy, kết quả smoke, success rate và thời gian phục hồi |

Dừng replay nếu không bảo đảm cô lập, có nguy cơ tạo giao dịch thật, lộ dữ liệu hoặc vượt ngân sách. Nếu phiên bản cũ không tương thích migration, tắt tính năng bị ảnh hưởng và chuẩn bị bản sửa tương thích.

## Mẫu ghi nhận sự cố

```text
Mã sự cố / UTC / môi trường / người trực
Release cũ / release mới / phần thay đổi
Phạm vi ảnh hưởng / n / tỷ lệ bao phủ / tỷ lệ đúng hai bản
Ca mới hỏng / được sửa / chưa rõ / chi phí mỗi tác vụ thành công
Bằng chứng (trace, dashboard, commit) / dữ liệu còn thiếu
Giả thuyết / phép thử loại trừ / kết luận
Quyết định / người duyệt / thời điểm
Phiên bản sau xử lý / số đo sau xử lý / thời điểm kiểm tra lại
Việc ngăn tái diễn / người phụ trách
```
