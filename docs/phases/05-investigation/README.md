# Phase 05 · AI SRE và điều tra sự cố

![Kỹ sư dùng kính lúp so hai dải dấu vết để tìm bước khác nhau](../../figures/investigation.webp)

**Mục tiêu** · Chuyển báo cáo ở Phase 04 thành một hồ sơ sự cố để người trực có thể kiểm tra lại từng nhận định. AI hỗ trợ truy vấn và tóm tắt. Người phụ trách release giữ quyền quyết định.

## Mẫu thiết kế · Điều tra chỉ đọc, kết luận có bằng chứng

[ADR-0003](../../adr/0003-investigation-runtime.md) xác định phần nghiệp vụ do nền tảng sở hữu, cách tích hợp Codex qua adapter và vai trò của MCP trong truy vấn bằng chứng.

```mermaid
flowchart TD
    D["Chất lượng giảm"] --> I["Mở hoặc cập nhật một sự cố"]
    I --> A["Đọc lịch sử deploy và cấu hình"]
    I --> B["Tìm trace lỗi và tín hiệu hạ tầng"]
    I --> C["So sánh chi phí và kết quả nghiệp vụ"]
    A --> H["Xếp hạng giả thuyết"]
    B --> H
    C --> H
    H --> R["Thử lại trên snapshot cô lập"]
    R --> Q{"Đủ bằng chứng?"}
    Q -->|Có| P["Khuyến nghị và bằng chứng"]
    Q -->|Chưa| U["Ghi điều chưa rõ và cách kiểm tra"]
```

## Phạm vi công việc

- Gom tín hiệu trùng theo môi trường, tác vụ, release và khoảng thời gian. Cảnh báo lặp bổ sung vào cùng hồ sơ khi sự cố còn mở.
- Xây một màn hình có dòng thời gian, hai phiên bản, tác động trên từng nhóm, các cặp trace đổi kết quả, chi phí và tình trạng dữ liệu.
- Cho agent đọc các nguồn được phép. Giới hạn thời gian, số lượt truy vấn và ngân sách. Tách lệnh vận hành khỏi nội dung log do ứng dụng gửi.
- Với từng giả thuyết, ghi bằng chứng ủng hộ, bằng chứng trái chiều, phép thử tiếp theo và trạng thái xác minh. Replay chạy ở vùng cô lập, không có quyền làm thay đổi dữ liệu thật.
- Xuất đề xuất xử lý có bản đích, tác động dự kiến, rủi ro và cách xác minh.

## Mẫu kết luận cho một agent có công cụ

> 35 ca mới hỏng có chung lỗi đối số ở bước xác nhận đơn. Dữ liệu hiện tại chưa tách được tác động của model và thay đổi schema. Nên giữ canary, chạy lại hai model với cùng schema và kiểm tra hai ca mà bản mới đã sửa.

Nếu cả hai model cùng hỏng trên schema mới, chuyển ưu tiên điều tra sang hợp đồng công cụ. Chỉ quy lỗi riêng cho model khi phép thử cô lập cho thấy điều đó.

**Để sau** · Agent có quyền ghi production, tự đổi IAM, tự phát hành, tự điều chỉnh ngân sách hay đọc hội thoại gốc tùy ý.

## Bàn giao và nghiệm thu

- [ ] Kiểm tra thêm lỗi truy xuất tài liệu và lỗi mapping nhãn batch. Không cần tool call để mở sự cố.
- [ ] Một người trực khác có thể mở bằng chứng của từng kết luận và lặp lại phép thử.
- [ ] Thử ba ca đã biết nguyên nhân gồm sai đối số, SQL chậm và mất dữ liệu đo. Phân biệt được lỗi ứng dụng với thiếu bằng chứng.
- [ ] Khi thiếu trace hoặc có hai thay đổi đồng thời, báo cáo nêu giới hạn thay vì khẳng định nguyên nhân.
- [ ] Mất kết nối model điều tra vẫn còn báo cáo số liệu và đường dẫn bằng chứng. Không có thao tác thay đổi hạ tầng.

Xem [diễn tập RAG và batch](../../runbooks/retrieval-and-batch.md) và [mẫu biên bản sự cố](../../runbooks/quality-regression.md).

---

[← Phase 04](../04-evaluation/README.md) · [Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md) · [Phase 06 →](../06-delivery/README.md)
