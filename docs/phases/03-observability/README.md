# Phase 03 · Quan sát hạ tầng và ứng dụng

![Một đường tín hiệu xuyên qua thành phố từ kiện hàng tới phòng máy](../../figures/signals.webp)

**Mục tiêu** · Từ một tác vụ thất bại, người trực xác định được bước bị gián đoạn và liên hệ với tải hạ tầng cùng thời điểm. Có thể bắt đầu trên workload Phase 01 và nghiệm thu trên staging Phase 02.

## Mẫu thiết kế · Truy vết phân tán qua một bộ thu

```mermaid
flowchart TD
    A["Ứng dụng hoặc job AI"] -->|Truyền ngữ cảnh| O["Dịch vụ phụ thuộc"]
    O --> D[("PostgreSQL")]
    A -.-> C["OpenTelemetry Collector"]
    O -.-> C
    C --> X["Trace và log đã lọc"]
    C --> P["Metrics"]
    K["Kubernetes và GPU nếu có"] --> P
    P --> G["Dashboard theo release"]
    X --> G
    D -->|Kết quả qua adapter| B["Bộ đếm tác vụ độc lập"]
    B --> G
```

Mỗi trace mô tả một lần thử, mỗi span là một bước. Bộ đếm nghiệp vụ ghi nhận từng tác vụ duy nhất để việc lấy mẫu trace và retry không làm sai tỷ lệ hoàn thành.

## Phạm vi công việc

- Gắn môi trường, dịch vụ, phiên bản, request ID, trace ID và thời gian UTC. Chuyển trace context qua các dịch vụ. Với batch, giữ quan hệ giữa job, partition và từng mẫu kể cả khi thiếu trace HTTP.
- Đặt bộ thu tại ranh giới ứng dụng. Lọc trường nhạy cảm, giới hạn hàng đợi và theo dõi dữ liệu bị rơi.
- Hiển thị CPU, RAM, restart, trạng thái pod, GPU nếu có, lưu lượng, lỗi API, độ trễ và mức sử dụng kết nối DB. Dùng Prometheus, Grafana và kho trace phù hợp tải lab.
- Tạo đường dẫn từ đợt suy giảm tới một trace và log liên quan. Đánh dấu khoảng thiếu dữ liệu, tránh suy ra mức tải bằng 0.

## Diễn tập nghiệm thu

| Sự cố trong môi trường thử | Dấu hiệu phải thấy | Dấu hiệu tránh kết luận sai |
|---|---|---|
| Truy vấn chậm | Span SQL dài, p95 API tăng | Không quy cho model nếu thời gian inference ổn định |
| Pod khởi động lại | Bộ đếm restart và sự kiện pod cùng cửa sổ | Kiểm tra có ảnh hưởng đến yêu cầu đang xử lý |
| Collector dừng | Có khoảng trống và tín hiệu mất telemetry | Ứng dụng vẫn trả lời, không báo hệ thống khỏe chỉ vì chart trống |

**Để sau** · Tự chẩn đoán bằng model, tự sửa lỗi và lưu toàn bộ prompt thô.

**Đầu ra** · Dashboard, từ điển tín hiệu, ba biên bản diễn tập và quy tắc bảo vệ dữ liệu.

- [ ] Từ một ca mẫu truy ra đúng release, pod, bước công cụ và truy vấn liên quan.
- [ ] Phân biệt được cả ba sự cố trong bảng, ghi rõ khi không đủ bằng chứng.
- [ ] Phát lại một sự kiện trùng không tăng số tác vụ. Không rò dữ liệu nhận diện trong log và nhãn metrics.

Tham chiếu [công thức và quy ước dữ liệu](../../measurement.md).

---

[← Phase 02](../02-aws/README.md) · [Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md) · [Phase 04 →](../04-evaluation/README.md)
