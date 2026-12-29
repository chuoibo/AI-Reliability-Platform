# Biên bản A01–A04 · Reliability API 01.1

**Đạt 4/4 ca trên máy.** Ngày 29/12/2026, từ 07:40:44 đến 07:40:46 UTC, Codex chạy `make demo`. Pytest báo `4 passed in 2.09s`. Đây là thời gian chạy bộ ca. Thời lượng của từng workload dưới đây lấy từ sự kiện giả lập.

## Phạm vi và điều kiện

- Reliability API 0.1.0, mã ứng dụng ở commit `1e9c6cd`. [Bảy JSON mẫu v1](../../../contracts/events/v1/README.md) và [kịch bản kiểm tra](../../../tests/scenarios/test_ingest_demo.py) đi cùng biên bản này.
- Linux x86_64, Python 3.13.7, FastAPI 0.170.0, Uvicorn 0.58.0, HTTPX2 2.18.3, pytest 9.2.0. Client gửi HTTP qua TCP đến `127.0.0.1`. Mỗi ca dùng một server và kho RAM riêng, danh tính giả `support` / `local-dev`.
- Áp dụng [tiêu chí R01](../../acceptance.md) và [đặc tả 01.1](specification.md). Chỉ dùng tài nguyên máy local. Không gọi model, dịch vụ cloud hay công cụ đặt lịch. Dừng server để giải phóng kho dữ liệu thử.

## Đối chiếu kết quả

| Ca | Điều kiện đạt | Quan sát thực tế | Kết quả |
|---|---|---|---|
| A01 | Đọc đúng RAG, batch và agent. Từ chối dữ liệu thiếu phiên bản và không tạo run dở dang. | POST thiếu `schema_version` trả 422, GET trả 404. RAG có thời lượng 1.250 ms, batch 8 ms. Tác vụ agent `appointment-017` có `run-001` timeout và `run-002` success. Cả hai vẫn chờ kết quả nghiệp vụ. | Đạt |
| A02 | Gửi đồng thời hai bản giống nhau chỉ lưu một sự kiện. | Nhận một `201 created` và một `200 duplicate`. GET có đúng một `evt-002` của `task-001`. Gửi thêm lần nữa trả 200 và toàn bộ bản tổng hợp giữ nguyên, kể cả giờ nhận. | Đạt |
| A03 | Đổi nội dung nhưng giữ ID phải bị từ chối. Cùng run ID ở hai workload phải tách biệt. | Đổi trạng thái `evt-002` từ `success` sang `error` trả `409 event_conflict`. Hai bản tổng hợp `run-001` giữ nguyên, RAG chứa `evt-002` và batch chứa `evt-004`. | Đạt |
| A04 | Nhận kết thúc trước bắt đầu, sau đó nhận nhãn muộn, vẫn giữ đúng phiên bản và bằng chứng cũ. | RAG `v1.2.0` giữ thứ tự ghi `evt-002 → evt-001 → evt-003`. Thực thi thành công, `groundedness` bị chấm `fail` với 0,25 điểm. Batch `classifier-v3` giữ `evt-004` và thêm `evt-005`, kết quả nghiệp vụ từ chờ sang `pass`. | Đạt |

## Kiểm tra cách ly và kết thúc

Hai tiến trình `make demo` chạy song song lúc 07:39:08 UTC đều đạt 4/4 ca. Ở lần thử 07:40:44 UTC, một server `make dev` riêng trên cổng 8000 trả 404 khi tra `rag-chatbot/run-001` cả trước và sau demo. Các server tạm đã dừng và server dev được tắt sau khi kiểm tra.

A02 kiểm tra số bản ghi và ID tác vụ qua API. Việc tính tỷ lệ cho nhiều tác vụ, lưu bền vững và kiểm tra nhiều replica nằm ngoài lần thử này. Khi thêm PostgreSQL ở mốc 01.2, chạy lại bốn ca và kiểm tra riêng việc khởi động lại.

Để chạy lại ở gốc repo, dùng `make setup` rồi `make demo`. Xem [hướng dẫn chạy từng ca](README.md#diễn-tập-qua-http).
