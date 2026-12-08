---
description: Quy trình nghiên cứu và thêm một nguồn dữ liệu mới
---

1. Nghiên cứu nguồn: robots.txt, điều khoản sử dụng, có cần đăng nhập không, có API/RSS chính thức không. Chỉ đọc trang công khai.
2. Ghi kết quả theo mẫu trong `docs/source-registry.md` (ngày, link bằng chứng, kết luận quyền) và cập nhật `config/sources.yaml`.
3. Nếu kết luận không phải ALLOWED / ALLOWED_WITH_LIMITS: dừng ở đây, ghi trạng thái `NOT_PERMITTED`, `AUTH_REQUIRED` hoặc `BLOCKED`.
4. Nếu được phép: đặt `ACCESS_VERIFIED`, viết adapter theo `docs/source-adapter-guide.md` trong `src/freight_crawler/sources/<source_id>/`.
5. Tạo fixture giả lập (viết lại, không chép dữ liệu thật) và test unit/integration.
6. Chạy `python -m freight_crawler run --source <source_id> --dry-run --offline`.
7. Chạy workflow /kiem-tra, rồi mở PR trên nhánh mới. Không merge vào main; chủ repo duyệt.
