# Phase 04 · Chất lượng model, hành vi agent và chi phí

![Minh họa hai phiên bản cùng chạy trên một nhóm đầu vào](../../figures/evaluation.webp)

**Mục tiêu** · Biết bản thử làm hỏng ca nào, sửa ca nào và phải chi bao nhiêu để hoàn thành một tác vụ đúng. Đầu vào là hợp đồng sự kiện và các bộ ca mẫu của Phase 01 và dữ liệu quan sát của Phase 03.

## Mẫu thiết kế · Đánh giá theo cặp trên cùng dữ liệu

```mermaid
flowchart LR
    D["Ca thử và snapshot"] --> V1["Bản ổn định"]
    D --> V2["Bản thử"]
    V1 --> E1["Đối chiếu trạng thái A"]
    V2 --> E2["Đối chiếu trạng thái B"]
    E1 --> J["Ghép theo ca"]
    E2 --> J
    J --> R["Đúng sai, độ trễ, chi phí"]
    J --> U["Thiếu nhãn hoặc mất cặp"]
```

Hai nhánh dùng hai bản sao độc lập của cùng dữ liệu, tránh nhánh chạy trước làm thay đổi kết quả nhánh sau. Nếu model có biến thiên, chạy lặp và báo độ phân tán. Lượt lặp không làm tăng số ca độc lập.

## Phạm vi công việc

| Nhóm | Cách đánh giá |
|---|---|
| Model | Lưu revision, prompt, cấu hình inference, độ trễ và token. So với nhãn chuẩn, kiểm tra khẳng định thiếu nguồn trên phần đủ bằng chứng |
| Agent | Đo chọn đúng công cụ, tính hợp lệ của đối số, lỗi thực thi, retry, trạng thái cuối và tỷ lệ hoàn thành |
| Chi phí | Đối chiếu chi phí hạ tầng phân bổ với usage inference. Tính chi phí trên tác vụ đúng, có xử lý khi không có ca thành công |
| Thí nghiệm | Khóa tập dữ liệu, schema và quyền. Thay từng biến để phân biệt lỗi model, prompt và công cụ |

Áp dụng [ba cách đánh giá theo nghiệp vụ](../../workloads.md). Với agent, dùng dữ liệu giả định của [tình huống 95 → 62](../../runbooks/quality-regression.md). Sau đó chọn hai cấu hình AI thật, chạy tập được phép sử dụng và công bố số đo thực tế dù kết quả tăng hay giảm.

**Để sau** · Fine-tune model, chạy GPU thường trực và dùng model chấm điểm thay toàn bộ nguồn đối chiếu nghiệp vụ.

## Bàn giao và nghiệm thu

- [ ] Có một luồng AI trực tuyến thật và một batch thật ngoài các bộ ca giả lập. Báo cáo riêng từng loại, không gộp thành điểm chung.
- [ ] Có hồ sơ cho từng thí nghiệm, tập ca, phiên bản, số lần chạy, người kiểm tra nhãn và cách tái hiện.
- [ ] Với ví dụ 100 cặp, báo riêng 35 ca mới hỏng, 2 ca được sửa, 3 ca vẫn sai và 60 ca cùng đúng.
- [ ] Đảo thứ tự ca không đổi kết quả. Thiếu nhãn, trùng mã hoặc khác snapshot phải được phát hiện trước khi kết luận.
- [ ] Thử bản ổn định với chính nó để đo nền biến thiên. Không tự quy mọi chênh lệch cho model.
- [ ] Báo cáo có chất lượng, độ trễ, tỷ lệ bao phủ và chi phí. Mỗi ca đổi kết quả mở được cả hai trace nếu đã thu đủ.

---

[← Phase 03](../03-observability/README.md) · [Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md) · [Phase 05 →](../05-investigation/README.md)
