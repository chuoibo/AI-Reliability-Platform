# ADR-0003 · Tách nghiệp vụ điều tra khỏi agent runtime

**Trạng thái** · Đã chọn hướng thiết kế, dự kiến tích hợp ở Phase 05

## Bối cảnh

Agent của khách hàng là một workload gửi bằng chứng. Agent điều tra của nền tảng đọc bằng chứng để hỗ trợ người trực. Nếu runtime điều tra mất kết nối, người trực vẫn cần xem số liệu, truy vết và quyết định xử lý.

## Quyết định

| Chủ sở hữu | Phạm vi |
|---|---|
| Nền tảng | Hồ sơ sự cố, giả thuyết, tham chiếu bằng chứng, giới hạn truy vấn và chi phí, xác minh đầu ra, replay cô lập và phê duyệt. |
| Runtime điều tra | Quản lý ngữ cảnh và vòng lặp gọi công cụ. Tích hợp Codex trước qua adapter, giữ giao diện độc lập với SDK. |
| Reliability MCP Server | Cung cấp công cụ chỉ đọc để truy vấn phiên bản, trace và kết quả đánh giá. Kiểm tra quyền theo nguồn và phạm vi dữ liệu ở phía máy chủ. |

Các chỉ số do code tính. Agent chỉ được đề xuất giả thuyết kèm nguồn, giới hạn và phép thử tiếp theo. Agent không có quyền ghi production, tăng traffic hay duyệt rollback. Nền tảng kiểm soát việc chạy lại, người phụ trách release duyệt thay đổi.

## Hệ quả và cách kiểm chứng

- Phase 01.0 chạy độc lập với SDK agent, MCP và khóa API model.
- Tại [Phase 05](../phases/05-investigation/README.md), thử mất kết nối runtime, log chứa chỉ dẫn giả và sự cố có nhiều biến thay đổi theo [B07–B08](../acceptance.md). Hồ sơ vẫn phải truy cập được, mọi kết luận phải dẫn về bằng chứng và dữ liệu thiếu phải hiển thị rõ.
- Đánh giá runtime khác trên cùng sự cố, quyền và ngân sách trước khi thêm adapter. Tiêu chí gồm độ đúng của kết luận, khả năng nhận ra thiếu bằng chứng, thời gian và chi phí điều tra.
