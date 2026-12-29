# Kiến trúc của AI Reliability Platform

[Trang đầu](../README.md) · [Phạm vi MVP](phases/00-scope/README.md) · [Quy ước đo lường](measurement.md)

![Không gian vận hành kết nối ứng dụng với hạ tầng](figures/operations.webp)

## Luồng dữ liệu từ ứng dụng đến quyết định phát hành

Đây là **kiến trúc đích của MVP** ở Phase 06. Mốc 01.0 đã có [application factory](../src/reliability/api/app.py) khởi tạo FastAPI. Sơ đồ mô tả ba khối dự kiến. Ứng dụng phục vụ người dùng, bộ thu lưu bằng chứng, còn nền tảng giúp người trực ra quyết định.

```mermaid
flowchart TB
  subgraph app["Hệ thống được giám sát"]
    Inputs["Yêu cầu trực tuyến hoặc tập dữ liệu"] --> App["RAG, mô hình batch hoặc agent"]
    App --> Model["Model và dịch vụ phụ thuộc"]
    App --> Output["Dự đoán hoặc hành động"]
    Output --> Adapter["Adapter và nguồn nhãn"]
  end
  subgraph data["Thu thập và lưu dữ liệu"]
    OTel["OpenTelemetry Collector"] --> Traces["Trace và log đã lọc"]
    Infra["Kubernetes và GPU nếu có"] --> Metrics["Prometheus"]
    Releases["Phiên bản deploy từ GitOps"] --> Events["Tiếp nhận sự kiện"]
    Cost["Usage và chi phí AWS"] --> Events
    Events --> Facts[("PostgreSQL của nền tảng")]
  end
  App -.-> OTel
  Model -.-> OTel
  OTel --> Metrics
  Adapter --> Events
  App -.-> Events
  subgraph control["AI Reliability Platform"]
    Replay["Chạy lại trong môi trường cô lập"] --> Eval["So sánh kết quả theo cặp"]
    Eval --> Incident["Điều tra và xếp hạng giả thuyết"]
    Incident --> Report["Báo cáo và đề xuất"]
    Report --> Approve{"Người vận hành duyệt"}
    Approve -->|Có| Change["PR thay đổi release trong Git"]
    Approve -->|Chưa| Review["Giữ nguyên và thu thêm bằng chứng"]
  end
  Facts --> Eval
  Facts --> Incident
  Traces --> Incident
  Metrics --> Incident
  Change --> Releases
```

Ứng dụng tiếp tục phục vụ khi bộ thu telemetry gặp lỗi. Đường gửi dữ liệu có timeout và hàng đợi giới hạn. Đếm sự kiện bị bỏ, hạ mức tin cậy và ngừng khuyến nghị phát hành nếu mất bằng chứng quan trọng.

## Ghép bảy lớp trong một sự cố

**Ví dụ** · Một câu hỏi, mẫu dự đoán hoặc yêu cầu thực thi có thể chạy trên hai phiên bản khác nhau. Mỗi lần có ID riêng, kèm trace nếu có. Ta ghép hai lần thử bằng cùng mã ca và cùng bản chụp dữ liệu.

| Chiều truy vấn | Khóa dùng để ghép | Cách dùng |
|---|---|---|
| Hạ tầng | cluster, namespace, workload, khoảng thời gian | Tìm pod restart hoặc GPU bão hòa lúc bắt đầu giảm |
| Ứng dụng | trace ID, span cha, service | Lần theo yêu cầu của agent tới HTTP, SQL và công cụ |
| Model | model revision, prompt version, inference span | So sánh model, đầu vào đã chuẩn hóa và độ trễ |
| Agent | run ID, case ID, tool schema version | Chỉ ra lần đầu hai đường thực thi khác nhau |
| Chi phí | release, usage record, cửa sổ phân bổ | Tách số token, tài nguyên dùng chung và giá mỗi tác vụ thành công |
| Phát hành | release ID, image digest, config digest | Xác định thay đổi giữa bản ổn định và bản thử |
| Điều tra | incident ID, danh sách trace và truy vấn | Phân biệt quan sát, suy luận và quyết định của người trực |

## Các khối và chủ sở hữu dữ liệu

| Khối | Chịu trách nhiệm | Ranh giới |
|---|---|---|
| [Ứng dụng tích hợp](workloads.md) | Gửi sự kiện, bằng chứng và nhãn theo quy tắc riêng | Chủ ứng dụng giữ dữ liệu gốc. Tích hợp qua adapter |
| [Bộ thu](measurement.md) | Nhận OTLP, lọc trường nhạy cảm, xuất metrics, log và trace | Không giữ nội dung hội thoại thô theo mặc định |
| [Nền tảng](phases/05-investigation/README.md) | Nhận sự kiện, so sánh, lưu lịch sử release và quyết định | Có kho dữ liệu riêng, không cần đọc trực tiếp database của khách |
| [Triển khai](delivery.md) | Xây image, cập nhật cấu hình mong muốn và đồng bộ cluster | Quyền thay đổi hạ tầng tách khỏi quyền điều tra |

Khởi đầu với một ứng dụng Python FastAPI cho phần nền tảng và một tiến trình xử lý nền khi replay cần chạy lâu. Chỉ tách service khi số liệu cho thấy cần scale, cô lập lỗi hoặc cấp quyền riêng. PostgreSQL chứa release, kết quả và bằng chứng tham chiếu. Prometheus lưu chuỗi thời gian. Dùng kho trace chuyên dụng ở Phase 03, đo lưu lượng trước khi chọn thời hạn lưu.

## Phiên bản và tính lặp lại

1. Khi phát hành, lưu release ID, thời gian UTC và các thành phần áp dụng như commit, image digest, model revision, prompt hash, cấu hình inference, tool schema, phiên bản index hoặc tập đánh giá. Cùng image nhưng thay prompt vẫn tạo release mới.
2. Khi chạy, lưu `event_id` duy nhất để nhận lại sự kiện mà không tính hai lần. Mỗi lần thử có `run_id` riêng. Cùng yêu cầu thử lại dùng cùng khóa chống ghi lặp tại dịch vụ nghiệp vụ.
3. Chọn cùng tập ca, snapshot, quyền và điều kiện. Ghi tham số lấy mẫu, lặp nhiều lần nếu model không tất định. Tách lượt thử lại khỏi mẫu số tác vụ.
4. Đọc trạng thái cuối qua adapter được cho phép. Đối chiếu kết quả hai release theo từng ca. Thiếu nhãn thì ghi chưa rõ và báo tỷ lệ bao phủ.
5. Tìm giả thuyết bằng lỗi, trace, thay đổi cấu hình, tải và thời điểm. Dùng bằng chứng độc lập để xác nhận. Chỉ gọi là lỗi của model nếu đã cô lập được biến thay đổi.

## Quyết định thiết kế và giới hạn

- **Monorepo** giúp sửa hợp đồng, ứng dụng mẫu và kiểm thử trong cùng một PR. Phần lõi không import mã từ `examples`.
- **Hạ tầng quan sát độc lập**. Trong lab có thể dùng chung cluster, tách namespace và quyền. Trước pilot, thêm tín hiệu giám sát từ ngoài cluster để phát hiện mất toàn bộ cụm.
- **Replay an toàn**. Chạy trên snapshot giả lập, chặn thanh toán, email và thay đổi nghiệp vụ thật. Shadow không có quyền ghi production. Chứng cứ từ dữ liệu khách cần sự cho phép và chính sách lưu/xóa.
- **Khuyến nghị có bằng chứng**. Luật xác định số liệu. Model có thể tóm tắt và xếp hạng giả thuyết. Mọi nhận định phải dẫn được tới trace, câu truy vấn hoặc thay đổi release. Chỉ đọc nội dung log như dữ liệu.
- **Chuyển sang SaaS** chỉ sau thử nghiệm cách ly tenant từ truy vấn, hàng đợi, cache, object storage tới báo cáo. Kiểm thử chéo tenant là điều kiện của Phase 07.

## Cấu trúc monorepo

Mỗi tính năng sở hữu use case, quy tắc nghiệp vụ và adapter của mình. Package Python nằm trong `src/reliability/`. Chỉ tạo thư mục khi có nội dung. Xem [hướng dẫn thêm tính năng](../CONTRIBUTING.md) và các quyết định thiết kế.

- [ADR-0001 · Modular monolith và Ports and Adapters](adr/0001-modular-monolith.md)
- [ADR-0002 · Môi trường Python và kiểm tra](adr/0002-python-tooling.md)
- [ADR-0003 · Nền tảng và agent điều tra](adr/0003-investigation-runtime.md)
- [ADR-0004 · Quản lý kết nối PostgreSQL](adr/0004-postgresql-connections.md)
- [ADR-0005 · Lưu lần chạy và lịch sử sự kiện](adr/0005-ingest-schema.md)
- [ADR-0006 · Ghi sự kiện đồng thời trên PostgreSQL](adr/0006-postgres-event-repository.md)

[`EventRepository`](../src/reliability/ingest/ports.py) định nghĩa ba thao tác bất đồng bộ để ghi, tra theo khóa sự kiện và liệt kê theo lần chạy. [Adapter RAM](../src/reliability/ingest/adapters/memory.py) dùng `asyncio.Lock` trong một tiến trình. [Adapter PostgreSQL](../src/reliability/ingest/adapters/postgres.py) dùng transaction, khóa duy nhất và khóa dòng run để phối hợp giữa các kết nối. Hai adapter dùng chung [bộ kiểm thử hợp đồng lưu trữ](../tests/contract/test_event_repository.py). Factory của FastAPI hiện vẫn chọn RAM.

| Đường dẫn tính từ gốc repo | Mốc | Phần việc và giới hạn |
|---|---|---|
| `src/reliability/api/` | 01.0 | Application factory, cấu hình HTTP dùng chung và kết nối các module |
| `tests/integration/` · `.github/workflows/` | 01.0 | Kiểm thử ứng dụng, kiểm tra Python và wheel trên CI |
| `src/reliability/ingest/` | 01.1 | Nhận sự kiện, loại trùng, tra cứu lần chạy qua cùng API |
| `src/reliability/database/` | 01.2 | Tạo engine và quản lý vòng đời pool kết nối PostgreSQL |
| `migrations/` | 01.2 | Quản lý phiên bản schema qua Alembic, chạy độc lập với FastAPI |
| `examples/` | 01 | Dữ liệu tham chiếu cho RAG, batch và agent. Độc lập với phần lõi |
| `adapters/` | 01–04 | Ánh xạ nguồn dữ liệu và cách lấy nhãn theo nghiệp vụ |
| `contracts/` | 01 | Hợp đồng API, sau đó bổ sung sự kiện nghiệp vụ và phiên bản |
| `deploy/local/` | 01.4 | Docker và Compose cho lab |
| `infra/terraform/` | 02 | Bootstrap, tài nguyên dùng chung và môi trường tạm thời có state tách biệt |
| `deploy/kubernetes/` | 02 | Cấu hình ứng dụng, các môi trường và chính sách GitOps |
| `observability/` | 03 | Collector, dashboard, quy tắc cảnh báo |
| `src/reliability/evaluation/` · `src/reliability/replay/` · `src/reliability/costs/` | 04 | Đo chất lượng, chi phí và chạy lại từng cặp |
| `src/reliability/incidents/` · `web/` | 05 | Giả thuyết, bằng chứng, API truy vấn và giao diện người trực |
| `src/reliability/agents/` · `src/reliability/mcp/` | 05 | Điều phối điều tra, adapter runtime và công cụ chỉ đọc |
| `src/reliability/releases/` | 06 | Quyết định phát hành, kiểm tra tương thích và xác minh sau phục hồi |
| `tests/scenarios/` | 01–06 | Kịch bản nghiệm thu xuyên dịch vụ, phân biệt dữ liệu giả và kết quả thật |

Một PR có thể thay đổi hợp đồng, dịch vụ và bài kiểm tra liên quan. Mỗi dịch vụ sở hữu kiểm thử đơn vị của mình. Lõi đánh giá chỉ cần mã ca, phiên bản, bằng chứng và kết quả chuẩn hóa theo [hợp đồng chung](phases/01-core/specification.md).

## Hợp đồng thông tin theo loại bằng chứng

Các nhóm dưới đây mở rộng theo phase. Phase 01 chỉ nhận sự kiện bắt đầu, kết thúc và đánh giá. Từ Phase 02 mới bổ sung sự kiện deploy, sau đó tới công cụ, chi phí và quyết định.

| Sự kiện dự kiến | Dữ liệu bắt buộc | Khi thiếu |
|---|---|---|
| Release | Môi trường, release ID, định danh artifact, cấu hình liên quan và thời điểm | Không gán lỗi cho một phiên bản cụ thể |
| Tác vụ | Mã tác vụ, lần thử, trace nếu có, release, thời điểm và trạng thái xác minh | Không ghép nhầm hai người dùng hoặc hai lần thử |
| Gọi công cụ | Tên công cụ, phiên bản schema, trạng thái kiểm tra đối số, kết quả và thời lượng | Ghi chưa xác minh bước gây lỗi |
| Chi phí | Đơn vị tính, số lượng, nguồn giá, tiền tệ, cửa sổ phân bổ và release | Hiển thị thiếu dữ liệu thay vì chi phí bằng 0 |
| Quyết định | Sự cố, danh sách bằng chứng, người duyệt, phiên bản đích, kết quả sau thay đổi | Không tự thực hiện thay đổi |

Mọi sự kiện có mã duy nhất, phiên bản hợp đồng và thời gian UTC. Xác định nguồn gửi từ thông tin xác thực. Sự kiện tới muộn phải cập nhật đúng cửa sổ và lưu lịch sử điều chỉnh.
