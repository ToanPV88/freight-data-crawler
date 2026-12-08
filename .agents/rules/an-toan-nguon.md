# Quy tắc nguồn dữ liệu (bổ sung cho AGENTS.md)

- Repo công khai: không commit secret, cookie, dữ liệu thật, số điện thoại, danh sách nhóm kín. Fixture luôn là dữ liệu giả lập.
- Không vượt kiểm soát truy cập: không đăng nhập tự động, không vượt CAPTCHA, không dùng proxy/đổi IP, không giả trình duyệt để lách chặn. Gặp chặn thì dừng adapter (AccessBlocked) và ghi registry.
- Không dùng trình duyệt tích hợp của agent để đăng nhập hay đọc trang cần tài khoản của nguồn.
- Không cào Facebook, Zalo. Không viết adapter cho nguồn chưa `ACCESS_VERIFIED`.
- Crawler chỉ gọi API website; không truy cập database, không giữ token Cloudflare/Telegram.
- Không chọn giấy phép mã nguồn, không bật dịch vụ trả phí, không deploy production khi chủ repo chưa đồng ý.
- Không dùng từ ngữ mô tả mô hình kinh doanh nội bộ (script `scripts/check_public_repo.py` kiểm tra).
