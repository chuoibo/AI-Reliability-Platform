# Phase 02 · Từ một commit lên AWS

![Kỹ sư kiểm tra thiết bị giữa các dãy máy chủ](../../figures/cloud.webp)

**Mục tiêu** · Đưa image Reliability API từ Phase 01 lên một môi trường AWS staging có thể dựng lại và thu hồi. Thử cả chiều phát hành và chiều khôi phục. Đây là nơi bắt đầu dùng tài nguyên có thể phát sinh phí.

## Mẫu thiết kế · GitOps và image bất biến

```mermaid
flowchart LR
    PR["PR ứng dụng"] --> CI["GitHub Actions"]
    CI -->|Sau khi kiểm tra| ECR["Amazon ECR"]
    ECR -->|Digest| G["PR cấu hình staging"]
    G -->|Duyệt| A["Argo CD"]
    A --> K["Amazon EKS"]
    T["Terraform plan"] -->|Duyệt và apply| K
    K --> S["Smoke test"]
    S -->|Lỗi| R["PR khôi phục digest trước"]
    R --> G
```

Image được định danh bằng digest, tức mã nhận diện nội dung cụ thể. Git lưu phiên bản mong muốn. Argo CD đồng bộ phiên bản đó xuống cluster. Terraform quản lý hạ tầng. Hai công cụ không cùng quản lý một tài nguyên.

## Phạm vi công việc

1. **Chuẩn bị local** · Dùng Kubernetes local để thử cấu hình workload, giới hạn tài nguyên, readiness và lỗi khởi động.
2. **Chốt chi phí** · Chọn sandbox, vùng, ngân sách, thời gian tắt lab và người phụ trách. Tính cả control plane, máy chạy pod, mạng, lưu trữ và log.
3. **Dựng hạ tầng** · Tách phần dùng lại gồm IAM, OIDC, ECR và nơi lưu Terraform state khỏi cụm EKS theo phiên. Định nghĩa mạng, subnet, đường ra và giới hạn truy cập.
4. **Phát hành** · Kiểm tra image, đưa vào ECR, cập nhật digest trong Git. Đổi bản trên staging với dữ liệu giả. Dùng PostgreSQL biệt lập cho staging với dữ liệu bỏ được, ghi chi phí lưu trữ. Giữ dịch vụ nội bộ cho lần thử đầu.
5. **Phục hồi** · Chủ động dùng bản thử không qua readiness. Xác nhận bản tốt còn phục vụ, phục hồi phiên bản mong muốn trong Git và đo thời gian.
6. **Đóng lab** · Thu hồi phần tạm thời và đối chiếu tài nguyên còn lại với kế hoạch chi phí.

**Để sau** · Production phục vụ khách, cluster chạy liên tục, GPU, traffic canary theo tỷ trọng và multi-cloud. Lần đầu dùng một dịch vụ. Chỉ mở rộng sang các workload tham chiếu khi kiểm tra telemetry ở Phase 03.

## Bàn giao và nghiệm thu

- [ ] Sơ đồ tài nguyên và ranh giới quyền. PR thông thường không có quyền deploy. Job tin cậy dùng thông tin xác thực tạm thời.
- [ ] Theo được commit → digest ECR → cấu hình Git → pod thực chạy. Bản cũ vẫn có thể kéo về.
- [ ] Lưu bằng chứng một deploy thành công, một release lỗi, một lần khôi phục và thời gian từng bước.
- [ ] Xác nhận không còn tài nguyên tính phí ngoài danh sách chủ ý giữ. Ghi ước tính, chi phí thực và chênh lệch.

Xem [thiết kế chi tiết CI/CD, IAM và chi phí](../../delivery.md).

---

[← Phase 01](../01-core/README.md) · [Lộ trình](../../roadmap.md) · [Trang đầu](../../../README.md) · [Phase 03 →](../03-observability/README.md)
