# Bảo mật

## Phân quyền

- Crawler chỉ có một khóa API **riêng** (`FREIGHT_API_KEY`) với 5 chức năng: health, nhập tin, ghi lần chạy, đọc/ghi checkpoint, đọc số liệu nguồn. Không đọc được dữ liệu khách hàng, không quản trị, không SQL, không truy cập trực tiếp database.
- Không có token Cloudflare, Telegram, mật khẩu quản trị trong repo hay secrets của repo này.

## Kiểm soát trong repo

- `.gitignore` chặn `.env*`, khóa, cookie, storage state, CSV/XLSX/JSONL/DB, ảnh chụp, báo cáo.
- `scripts/check_public_repo.py` (chạy trong CI): mẫu secret (Telegram, GitHub, AWS, private key, Resend, gán khóa dài), file cấm, file dữ liệu, số điện thoại ngoài thư mục test, từ ngữ không phù hợp repo công khai.
- Fixture chỉ là dữ liệu giả lập viết tay.
- Log JSON che SĐT/token; client không log body; lỗi API không chứa dữ liệu tin.

## GitHub Actions

- `permissions: contents: read` ở mọi workflow; `persist-credentials: false` khi checkout.
- Action bên thứ ba pin theo commit SHA (kèm comment phiên bản). Khi cập nhật: lấy SHA từ tag chính thức.
- `test.yml` chạy cho PR (kể cả fork) **không** có secrets; không dùng `pull_request_target`.
- `crawl.yml`/`health-check.yml` chỉ chạy từ `main` (`if: github.ref == 'refs/heads/main'`); input `source` được kiểm tra ký tự trước khi dùng.
- Cache chỉ chứa gói pip. Không upload artifact dữ liệu. Không chụp màn hình trang đã đăng nhập.

## Cài đặt repo nên bật (chủ repo)

- Settings → Code security: **Secret scanning** + **Push protection**, **Private vulnerability reporting**, Dependabot alerts.
- Branch protection cho `main`: cấm force push/xóa nhánh, yêu cầu check `test` xanh trước khi merge.
- Settings → Actions → General: "Require approval for all outside collaborators" cho workflow từ fork.

## Nếu lộ secret

1. Thu hồi ngay (tạo khóa mới cho website, bỏ khóa cũ — website nhận được 2 khóa cùng lúc để không gián đoạn).
2. Cập nhật GitHub Secret.
3. Dọn lịch sử Git sau khi đã thu hồi; báo chủ repo.
