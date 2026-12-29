# AI Reliability Platform

![Phòng vận hành nhìn ra Sài Gòn, kỹ sư theo dõi một tín hiệu bất thường](docs/figures/operations.webp)

**Sau mỗi lần thay đổi hệ thống AI, chất lượng có còn đạt mục tiêu nghiệp vụ với độ trễ và chi phí chấp nhận được?**

AI Reliability Platform giúp các đội phát triển giám sát hệ thống AI từ hạ tầng đến kết quả thực tế. Nền tảng liên kết dữ liệu vận hành, chất lượng model, hành vi agent, chi phí và lịch sử phát hành để phát hiện suy giảm, điều tra nguyên nhân và đề xuất xử lý.

> **Phase 01.1 · API trên máy.** [Bốn ca A01–A04](docs/phases/01-core/evidence-a01-a04.md) đã đạt với dữ liệu giả của RAG, batch và agent. API dùng danh tính cố định, chưa xác thực hay giới hạn tần suất. Chỉ chạy trên máy cá nhân. Dữ liệu trong RAM mất khi server khởi động lại.

## Chạy thử trên máy

Cần Git, GNU Make và [uv](https://docs.astral.sh/uv/getting-started/installation/) trong môi trường Linux, macOS hoặc WSL. Chạy các lệnh sau ở gốc repo. uv sẽ dùng Python 3.13 và cài các thư viện đã khóa vào `.venv`.

```bash
make setup
make demo
```

`make demo` tự khởi động và dừng server cho từng ca. Bạn sẽ thấy hai lần chạy của cùng tác vụ agent, hai lượt gửi đồng thời, một xung đột và một nhãn đến muộn. Xem [cách đọc kết quả](docs/phases/01-core/README.md#diễn-tập-qua-http).

Để [thử API thủ công](docs/phases/01-core/README.md#thử-api-trên-máy), chạy riêng lệnh sau.

```bash
make dev
```

Mở [Swagger UI](http://127.0.0.1:8000/docs). Gửi mẫu có sẵn ở `POST /v1/events` rồi dùng `GET /v1/workloads/{workload_id}/runs/{run_id}` với `rag-chatbot` và `run-001`. Nhấn Ctrl+C để dừng server. Xem [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) hoặc [chạy thử bảy JSON mẫu bằng Python](contracts/events/v1/README.md).

Chạy `make test-postgres` khi Docker đang hoạt động để kiểm tra [migration](CONTRIBUTING.md#migration-postgresql) và [kho sự kiện PostgreSQL](docs/adr/0006-postgres-event-repository.md) trong container tạm. Xem [kết quả đo và cách chạy lại](docs/phases/01-core/evidence-pr11-postgres.md). API vẫn lưu sự kiện trong RAM.

Dùng `make build` để tạo wheel trong `dist/` và kiểm tra ứng dụng trong môi trường chỉ có các thư viện runtime. [GitHub Actions](.github/workflows/ci.yml) chạy `make setup`, `make check`, `make test-postgres` và `make build` cho mỗi pull request và khi push vào `main`. Xem [hướng dẫn đóng góp](CONTRIBUTING.md) để thêm feature và chạy từng lệnh kiểm tra.

## Cùng một nền tảng, nhiều bài toán

| Hệ thống AI | Tín hiệu kỹ thuật vẫn bình thường | Suy giảm cần phát hiện |
|---|---|---|
| Hỏi đáp có truy xuất tài liệu (RAG) | API phản hồi nhanh | Đổi chỉ mục làm câu trả lời mất căn cứ |
| Phân loại theo lô | Job hoàn tất đúng giờ | Đổi ánh xạ nhãn làm giảm khả năng nhận ra nhóm khẩn cấp |
| Agent gọi công cụ | HTTP vẫn trả 200 | Tỷ lệ hoàn thành đúng tác vụ giảm từ 95% xuống 62% |

Đây là ba tình huống thiết kế. [Mỗi nghiệp vụ](docs/workloads.md) tự định nghĩa tiêu chí thành công, nguồn đối chiếu và cách xử lý lỗi. Nền tảng cung cấp hợp đồng dữ liệu, đo lường, điều tra và quản lý phát hành dùng chung.

## Bắt đầu từ đâu?

1. **Hiểu bài toán** · Đọc [Scope of Work](docs/scope-of-work.md) để xem ai sử dụng, dữ liệu nào cần thu và tiêu chí để gọi là MVP.
2. **Hiểu hệ thống** · Xem [kiến trúc](docs/architecture.md) và [luồng deploy AWS](docs/delivery.md). Tìm đường đi từ một thay đổi model tới quyết định giữ hay quay lại.
3. **Phát triển tính năng đầu tiên** · Đọc [đặc tả 01.1](docs/phases/01-core/specification.md) và [bộ ca nghiệm thu](docs/acceptance.md). Xem cách Reliability API nhận sự kiện và đọc lại kết quả của ba loại workload.

## Phạm vi của từng phase

Mở từng README để xem mục tiêu, việc sẽ làm, phần để sau, sơ đồ thiết kế, đầu ra và cách nghiệm thu.

| Phase | Câu hỏi chính | Kết quả cần có |
|---|---|---|
| [00 · Chốt bài toán](docs/phases/00-scope/README.md) | Thế nào là một tác vụ thành công? | Phạm vi MVP, người dùng, bằng chứng và tiêu chí đánh giá |
| [01 · Lõi dùng chung](docs/phases/01-core/README.md) | Làm sao tích hợp nhiều loại hệ thống AI? | Hợp đồng sự kiện, Reliability API, Docker và CI |
| [02 · AWS và tự động hóa](docs/phases/02-aws/README.md) | Một commit lên AWS rồi quay lại bản trước ra sao? | Terraform, ECR, EKS staging, GitOps và quy trình dọn lab |
| [03 · Quan sát xuyên dịch vụ](docs/phases/03-observability/README.md) | Lỗi bắt đầu ở pod, API, SQL hay công cụ? | Trace, metrics, log và dashboard theo release |
| [04 · Đánh giá AI và chi phí](docs/phases/04-evaluation/README.md) | Model mới làm tốt hơn ở đâu, tốn thêm bao nhiêu? | So sánh từng cặp, bằng chứng nghiệp vụ và chi phí mỗi tác vụ đúng |
| [05 · Điều tra bằng AI](docs/phases/05-investigation/README.md) | Giả thuyết nào được bằng chứng ủng hộ? | Hồ sơ sự cố, kết quả chạy lại và đề xuất có thể kiểm chứng |
| [06 · Phát hành có kiểm soát](docs/phases/06-delivery/README.md) | Khi nào giữ, tăng lưu lượng hay rollback? | Shadow, canary, phê duyệt và kiểm tra phục hồi. **Mốc MVP** |
| [07 · Pilot thương mại](docs/phases/07-pilot/README.md) | Đội khác có tích hợp được và sẵn sàng trả phí? | Tích hợp bên ngoài, cách ly dữ liệu, đo giá trị thực tế |

## Một sản phẩm, bảy lớp bằng chứng

| Lớp | Điều người trực cần thấy | Phase chính |
|---|---|---|
| Infrastructure | CPU, RAM, GPU khi có, pod Kubernetes và số lần restart | 02–03 |
| Application | Lỗi, độ trễ API, truy vấn database và quan hệ giữa các dịch vụ | 01–03 |
| AI Model | Phiên bản, độ chính xác, độ trễ, câu trả lời thiếu căn cứ | 04 |
| AI Agent | Các bước quyết định quan sát được, công cụ, đối số và kết quả cuối | 03–04 |
| Cost | Chi phí cloud, inference và chi phí mỗi tác vụ thành công | 02, 04 |
| Deployment | Lịch sử release, shadow, canary, rollback | 02, 06 |
| Intelligence | Điều tra, đối chiếu giả thuyết, đề xuất xử lý và mức độ chắc chắn | 05–06 |

Ví dụ [xác nhận đơn hàng](docs/runbooks/quality-regression.md) minh họa một agent có quyền ghi dữ liệu. Các hệ thống chỉ đọc, xử lý batch hoặc nhận nhãn muộn dùng chung lõi mà không phụ thuộc vào Order Service.

## Tra cứu thiết kế

- [Lộ trình và điều kiện chuyển phase](docs/roadmap.md) · Phụ thuộc, thời lượng dự kiến và các quyết định còn mở.
- [Kiến trúc và cấu trúc repo dự kiến](docs/architecture.md) · Luồng dữ liệu, ranh giới thành phần và các mẫu thiết kế.
- [Đo lường](docs/measurement.md) · Mẫu số, chất lượng nhãn, chi phí và dữ liệu thiếu.
- [Tự động hóa deploy lên AWS](docs/delivery.md) · Từ PR tới khôi phục và thu hồi tài nguyên.
- [Diễn tập lỗi RAG và batch](docs/runbooks/retrieval-and-batch.md) · Điều tra lỗi truy xuất và tình huống accuracy tăng nhưng bỏ sót tăng.
- [Diễn tập sự cố 95% → 62%](docs/runbooks/quality-regression.md) · Cách xác minh trước và sau quyết định rollback.

Giấy phép [MIT](LICENSE).
