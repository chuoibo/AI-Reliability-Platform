# Tự động hóa triển khai và vận hành trên AWS

[Trang đầu](../README.md) · [Phase 02](phases/02-aws/README.md) · [Phase 06](phases/06-delivery/README.md) · [Kịch bản phục hồi](runbooks/quality-regression.md)

![Kỹ sư kiểm tra các máy chủ và đường kết nối trong phòng máy](figures/cloud.webp)

**Mức độ hiện tại** · [Workflow CI](../.github/workflows/ci.yml) của Phase 01.0 chạy trên pull request và khi push vào `main`. Runner dùng uv, Python 3.13 và quyền đọc repo. Phần triển khai AWS bên dưới vẫn là thiết kế.

| Bước hiện có | Điều kiện đạt |
|---|---|
| `make setup` | Cài được môi trường theo `.python-version` và `uv.lock` mà không cập nhật lockfile |
| `make check` | Ruff lint và format, mypy strict và toàn bộ pytest đều đạt |
| `make build` | Cài wheel mới với dependency runtime trong môi trường riêng, xác nhận tương thích và khởi tạo được ứng dụng |

CI dừng khi một bước thất bại. Workflow chưa xuất bản artifact, build image hay kết nối cloud. Chạy lại ba lệnh trên từ gốc repo để kiểm tra local.

## 1. Môi trường và trách nhiệm

| Môi trường | Phạm vi dự kiến | Khi nào sử dụng |
|---|---|---|
| Local | Python và uv ở 01.0, PostgreSQL ở 01.2, Docker Compose ở 01.4, sau đó Kubernetes local | Vòng lặp phát triển hằng ngày từ 01 |
| CI | Runner tạm thời với bộ kiểm thử độc lập, không giữ quyền cloud mặc định | Kiểm tra PR từ 01 |
| AWS staging | Một sandbox, một vùng, EKS theo phiên, image từ ECR | Diễn tập deploy từ 02 và kiểm chứng MVP đến 06 |
| Pilot | Môi trường tách biệt với staging, dữ liệu có thỏa thuận | Sau khi nghiệm thu cách ly ở 07 |
| Production | Tài khoản, quyền, sao lưu, hạn mức, giám sát ngoài cụm và quy trình trực riêng | Chỉ lập kế hoạch khi có yêu cầu vận hành cụ thể |

**Vì sao chọn EKS cho lab?** Mục tiêu học gồm Kubernetes, quyền workload, GitOps, thu thập telemetry và kiểm soát rollout. Đánh đổi là chi phí quản lý cụm và số thành phần phải vận hành. Học local trước mỗi buổi AWS, triển khai staging có thời hạn và đo lại chi phí. Chưa mặc định đây là phương án tối ưu cho khách hàng.

## 2. Tách luồng ứng dụng và luồng hạ tầng

```mermaid
flowchart TD
    P["Pull request"] --> C["Kiểm tra định dạng và hợp đồng"]
    C --> APP["Test và build thử ứng dụng"]
    C --> INF["Kiểm tra thay đổi hạ tầng"]
    APP --> M["Merge vào nhánh tin cậy"]
    INF --> M
    M -->|Thay đổi ứng dụng| I["Build và kiểm tra image phát hành"]
    I --> E["Đẩy lên ECR bằng OIDC"]
    E --> G["PR đổi digest staging"]
    G -->|Được duyệt| A["Argo CD đồng bộ"]
    M -->|Thay đổi hạ tầng| T["Terraform plan theo môi trường"]
    T -->|Duyệt đúng plan| F["Terraform apply"]
    F --> K["EKS staging"]
    A --> K
    K --> S["Readiness, smoke test và đánh giá"]
    S -->|Đạt| D["Ghi bằng chứng release"]
    S -->|Không đạt| H["Giữ rollout và mở sự cố"]
```

Lần đầu cần dựng hạ tầng và cài Argo CD trước khi nhận bản phát hành. Khi thay đổi chỉ có tài liệu, pipeline dự kiến kiểm tra liên kết, hình, sơ đồ và tính nhất quán. Không cần build image hay truy cập AWS.

## 3. Bảng quyền và các điểm duyệt

| Sự kiện | Việc tự động dự kiến | Điểm dừng |
|---|---|---|
| PR, kể cả từ fork | Kiểm tra test, hợp đồng và phần thay đổi, build thử nếu có mã | Không cấp quyền cloud và không xuất bản image |
| Sau merge mã ứng dụng | Build image phát hành một lần, kiểm tra, lưu commit và digest, đẩy vào ECR | Chỉ job tin cậy có quyền ghi đúng kho. Không deploy nếu kiểm tra thất bại |
| PR cấu hình staging | Ghi digest, cấu hình model, prompt, tool schema và tham chiếu bản trước | Người phụ trách duyệt thay đổi Git, sau đó Argo CD đồng bộ |
| Thay đổi Terraform | Tạo kế hoạch trên nguồn tin cậy, ghi môi trường, chênh lệch và tác động chi phí | Duyệt đúng kế hoạch. Nếu commit hoặc state thay đổi, lập lại kế hoạch. Mỗi môi trường chỉ có một lần apply đồng thời |
| Sau deploy | Kiểm tra digest, readiness, đường đọc mẫu, tỷ lệ lỗi và chất lượng tác vụ khi đã có nhãn | Dừng khi không đạt hoặc thiếu dữ liệu. Không tự ý tăng traffic |
| Rollback | Đề xuất digest và cấu hình tốt gần nhất, kiểm tra điều kiện tương thích | Người vận hành duyệt, kiểm chứng lại sau khi đổi bản |
| Đóng lab | Liệt kê tài nguyên, cảnh báo hết hạn, dự kiến dọn theo nhãn môi trường | Xác nhận đúng sandbox và kế hoạch thu hồi. Không xóa state dùng chung hay dữ liệu cần giữ |

### Ranh giới an toàn

- Dùng [GitHub OIDC với AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) để nhận quyền tạm thời. Ràng buộc audience, repository và đúng nhánh hoặc environment. Nếu job dùng environment, kiểm tra subject tương ứng và giới hạn nhánh được phép.
- Tách vai trò xuất bản ECR, đọc kế hoạch, áp dụng hạ tầng và quyền chạy ứng dụng. Chỉ job cần xác thực mới có quyền xin token OIDC. Agent điều tra không có quyền ghi cloud.
- Lưu state riêng theo môi trường với mã hóa, versioning, giới hạn truy cập và [khóa state trên S3](https://developer.hashicorp.com/terraform/language/backend/s3). Không đưa state, file kế hoạch có dữ liệu nhạy cảm, token hay khóa AWS vào repo.
- Giới hạn đường vào cluster và database, tránh public endpoint ở bài thử đầu. Với pilot có truy cập bên ngoài, lên kế hoạch DNS, HTTPS, xác thực, giới hạn lưu lượng và quản lý secret trước khi mở dịch vụ.

## 4. Luồng phát hành và khôi phục

**Phase 02** · Thay phiên bản của một workload nội bộ. Giữ image cũ trong ECR. Khi cần phục hồi, tạo thay đổi Git quay về digest trước đó và kiểm tra phiên bản thực chạy. Điều này giữ cho Git và trạng thái cluster nhất quán khi dùng [Argo CD auto-sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/).

**Phase 06** · Chỉ sau khi có đánh giá theo tác vụ mới đưa chất lượng AI vào quyết định phát hành. Argo CD đồng bộ cấu hình. [Argo Rollouts](https://argo-rollouts.readthedocs.io/en/stable/features/canary/) quản lý các bước canary. Khi cần tỷ trọng chính xác, dùng bộ định tuyến tương thích và đo lưu lượng thật thay vì suy ra tỷ lệ từ số pod.

Với job theo lô, đưa dự đoán vào vùng chờ đánh giá. Chỉ thay tham chiếu tới bộ kết quả chính thức khi dữ liệu, nhãn và phê duyệt đạt yêu cầu. Giữ bộ kết quả cũ để phục hồi nếu cần.

1. Ghi release ổn định, cấu hình model, schema và phương án tương thích dữ liệu.
2. So sánh offline, thử shadow cô lập, rồi mở canary nhỏ ở staging. Chỉ người duyệt được tăng lưu lượng.
3. Khi có cảnh báo, giữ tỷ lệ và xem hồ sơ sự cố. Với ảnh hưởng nghiêm trọng, người trực có thể chủ động ngừng đưa traffic vào bản thử.
4. Nếu bản cũ phù hợp, duyệt cập nhật Git và đưa traffic về phiên bản đã xác nhận. Nếu có thay đổi dữ liệu không thể đảo, cô lập tính năng và phát hành bản sửa tương thích.
5. Đo lại trên cửa sổ có đủ dữ liệu. Ghi chất lượng, độ trễ, chi phí, ca còn lỗi và thời gian phục hồi. Đối soát riêng các thay đổi nghiệp vụ đã ghi.

## 5. Quản lý chi phí và kết thúc buổi lab

| Nhóm | Kiểm trước khi dựng | Kiểm sau khi kết thúc |
|---|---|---|
| Tài nguyên dùng chung | Nơi lưu state, IAM, kho image, thời hạn giữ phiên bản | Chỉ giữ phần đã ghi nhận, đặt vòng đời cho image và log |
| Tính toán | Thời gian cụm, số node, loại máy, xác định có cần GPU | Đối chiếu cluster, node group, instance và volume còn sót |
| Mạng | Đường ra Internet, NAT, public IPv4, load balancer, dữ liệu truyền | Kiểm tra IP, gateway, load balancer và interface còn phụ thuộc |
| Dữ liệu | Dung lượng DB, trace, snapshot và phí lưu, đọc, ghi | Giữ hoặc xóa theo chính sách. Không quên snapshot và log |
| AI | Đơn giá theo model hoặc giờ GPU, số ca và số lần replay | So khớp lượng dùng và hóa đơn, tránh cộng trùng GPU |

Ước tính theo vùng và thời gian tại [AWS Pricing Calculator](https://calculator.aws/) và [bảng giá EKS](https://aws.amazon.com/eks/pricing/). Gắn chủ sở hữu, môi trường và hạn thu hồi. [AWS Budgets có độ trễ](https://docs.aws.amazon.com/cost-management/latest/userguide/bcm-lite-view-budget.html), nên bổ sung giới hạn số node, số lượt thử và lịch kiểm tra hết hạn.

**Thứ tự dọn lab** · Dừng đồng bộ có thể tạo lại workload. Thu hồi Ingress và Service gắn load balancer khi controller còn chạy, đợi tài nguyên mạng được giải phóng. Kiểm tra dữ liệu cần giữ rồi mới thu hồi node, cụm và mạng tạm thời theo kế hoạch Terraform. Soát lại tài nguyên bằng danh sách dịch vụ trong đúng tài khoản/vùng và kiểm tra hóa đơn khi dữ liệu cập nhật. Tham khảo [hướng dẫn xóa EKS của AWS](https://docs.aws.amazon.com/eks/latest/userguide/delete-cluster.html).
