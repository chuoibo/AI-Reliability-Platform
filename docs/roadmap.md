# Lộ trình và điều kiện chuyển phase

[Trang đầu](../README.md) · [Kiến trúc](architecture.md) · [AWS và CI/CD](delivery.md)

**Trạng thái hiện tại** · [Mốc 01.1](phases/01-core/specification.md) đã đạt [A01–A04 trên máy](phases/01-core/evidence-a01-a04.md) qua HTTP với kho RAM. Dùng `make demo` để chạy lại. Mốc 01.2 đã có [kết nối PostgreSQL](adr/0004-postgresql-connections.md), [migration đầu tiên cho runs và events](adr/0005-ingest-schema.md) và [adapter PostgreSQL](adr/0006-postgres-event-repository.md) đã [đo tải cục bộ](phases/01-core/evidence-pr11-postgres.md). Tiếp theo là tích hợp API, truy vấn danh sách run theo thời gian và kiểm tra dữ liệu sau khi khởi động lại. Trước khi mở truy cập bên ngoài cần xác thực nguồn, phân quyền, giới hạn lưu lượng và bảo vệ đường truyền.

[Đặc tả phạm vi và mức tải thử](scope-of-work.md) · [Ma trận yêu cầu và ca kiểm tra](acceptance.md)

## Ba mốc có thể trình diễn

| Mốc | Phạm vi | Điều người xem phải tự kiểm chứng được |
|---|---|---|
| Lab cloud · hết 02 | Reliability API trên AWS | Từ commit tìm được image, kiểm tra phiên bản đang chạy, quay lại bản trước và thu hồi tài nguyên |
| MVP · hết 06 | Ba kịch bản tham chiếu, một luồng AI online thật và một batch thật, một vùng AWS | Điều tra xuyên bảy lớp, chỉ rõ lớp không áp dụng, replay khi an toàn và kiểm chứng sau phục hồi |
| Pilot · hết 07 | Tích hợp hệ thống của đối tác | Tự tích hợp, dữ liệu tách biệt, đo được thời gian tiết kiệm và chi phí phục vụ |

## Quan hệ giữa các phần việc

```mermaid
flowchart TD
    P0["00 · Phạm vi và tiêu chí"] --> P1["01 · Lõi dùng chung local"]
    P1 --> P2["02 · AWS và CI/CD"]
    P1 --> P3["03 · Telemetry local"]
    P2 --> J["Kiểm chứng trace trên staging"]
    P3 --> J
    J --> P4["04 · Model, agent và chi phí"]
    P4 --> P5["05 · Điều tra sự cố"]
    P5 --> P6["06 · Canary và phục hồi"]
    P6 --> P7["07 · Pilot với đối tác"]
```

Ưu tiên đi tuần tự để học cách deploy sớm. Nếu chưa có ngân sách AWS, vẫn có thể thiết kế và kiểm thử telemetry local sau Phase 01. Phần kiểm chứng staging của 03 cần kết quả 02.

## Quy mô dự kiến

Ước lượng cho một người dành 10–15 giờ mỗi tuần. Đây là giả định lập kế hoạch, chưa phải lịch cam kết. Sau mỗi phase, cập nhật theo thời gian thực tế và nguyên nhân chênh lệch.

| Phase | Thời lượng gợi ý | Phụ thuộc quan trọng | Bằng chứng để chuyển tiếp |
|---|---:|---|---|
| [00](phases/00-scope/README.md) | 2–3 buổi | Quy trình nghiệp vụ mẫu | Hai người cùng phân loại được ca đúng, sai và chưa rõ |
| [01](phases/01-core/README.md) | 2–3 tuần | Hợp đồng tác vụ và sự kiện | Nhận đủ ba loại workload, thử lại không đếm trùng |
| [02](phases/02-aws/README.md) | 2–4 tuần | AWS sandbox, hạn mức, quyền và image | Một lần deploy, phục hồi và báo cáo chi phí lab |
| [03](phases/03-observability/README.md) | 2–3 tuần | Trace context qua các dịch vụ | Tìm được nguyên nhân trực tiếp của ba sự cố hạ tầng/ứng dụng thử nghiệm |
| [04](phases/04-evaluation/README.md) | 4–6 tuần | Snapshot, nhãn theo từng nghiệp vụ và các cặp cấu hình AI | Báo cáo chất lượng, biến thiên và chi phí |
| [05](phases/05-investigation/README.md) | 2–4 tuần | Tín hiệu đủ tin cậy từ 03–04 | Điều tra đúng ca biết nguyên nhân và từ chối kết luận khi thiếu dữ liệu |
| [06](phases/06-delivery/README.md) | 2–4 tuần | Phiên bản có thể phục hồi, định tuyến và người duyệt | Biên bản diễn tập MVP từ phát hiện đến phục hồi |
| [07](phases/07-pilot/README.md) | Theo đối tác | Dữ liệu được phép sử dụng và người đánh giá | Báo cáo lợi ích, rủi ro và quyết định thử thương mại |

Từ 01 đến hết 06 khoảng **14–24 tuần** theo giả định trên. Lịch này chưa tính chờ cấp quyền, hạn mức GPU hoặc tìm khách hàng.

## Quyết định cần đưa ra đúng lúc

| Trước khi bắt đầu | Điều cần xác định | Phương án khởi đầu |
|---|---|---|
| 01 | Tác vụ và cách xác nhận đúng | RAG, phân loại batch và agent có công cụ với nguồn xác nhận độc lập |
| 02 | Tài khoản, vùng, ngân sách, thời điểm đóng lab | Một sandbox AWS theo phiên, chỉ dựng khi đã ước tính chi phí |
| 04 | Model, khả năng lưu dữ liệu và chi phí mỗi phép thử | Tập giả lập trước, chọn model theo độ đúng và chi phí đo được |
| 06 | Ngưỡng cảnh báo, cỡ mẫu, thời gian đợi và người duyệt | Hiệu chỉnh trên staging, thiếu dữ liệu thì giữ nguyên traffic |
| 07 | Hạn lưu, phân quyền, vị trí dữ liệu và điều khoản pilot | Kiểm thử cách ly trước khi đưa dữ liệu khách vào |

**Để sau pilot** · GPU riêng nếu hiệu quả hơn theo benchmark, Azure hoặc hybrid khi có yêu cầu, đa vùng khi có mục tiêu khôi phục cụ thể. Ghi quyết định và tiêu chí đánh giá trước khi mở rộng.
