# Source Registry

Nguồn dữ liệu máy đọc: [`config/sources.yaml`](../config/sources.yaml). Số liệu sống (`last_success_at`, `last_error_at`, tỷ lệ thành công, checkpoint) lấy từ API `GET /sources` hoặc `python -m freight_crawler health --check-sources`.

## Trạng thái

`NOT_RESEARCHED` → `RESEARCHING` → `ACCESS_VERIFIED` → `IMPLEMENTING` → `TESTING` → `ACTIVE`; ngoài ra `PAUSED`, `AUTH_REQUIRED`, `BLOCKED`, `NOT_PERMITTED`, `DEPRECATED`.
Chỉ `ACCESS_VERIFIED`…`ACTIVE` được bật (`enabled`); chỉ `ACTIVE` được lịch tự động. Schema tự chặn cấu hình sai.

`verification_status: PRELIMINARY_YYYY-MM-DD` = kiểm tra nhanh bằng tay trước khi có repo này; **phải xác minh lại**.

## Danh sách ban đầu

| source_id | Nhóm | Trạng thái | Ghi chú |
|---|---|---|---|
| example | test | TESTING | Dữ liệu giả lập, mẫu cho adapter |
| xetimhang | Sàn vận tải | NOT_PERMITTED | robots.txt cấm agent tự động (2026-12-07). Nhiều tin hàng tìm xe thật → nên xin API/cho phép |
| timhangnhanh | Sàn vận tải | AUTH_REQUIRED | Sơ bộ 2026-12-08: app có tài khoản, không có danh sách tin công khai hay API công khai. Chỉ còn cách xin API/thỏa thuận dữ liệu |
| vtgo | Sàn vận tải | AUTH_REQUIRED | Sơ bộ 2026-12-08: app có tài khoản (chủ hàng/chủ xe/lái xe), web chỉ giới thiệu, không có danh sách đơn công khai hay API công khai. Chỉ còn cách xin API/thỏa thuận dữ liệu |
| xgo | Sàn vận tải | AUTH_REQUIRED | Sơ bộ 2026-12-08: app có tài khoản, không có danh sách tin công khai hay API công khai. Chỉ còn cách xin API/thỏa thuận dữ liệu |
| other_marketplaces | Sàn vận tải | NOT_RESEARCHED | Tìm thêm sàn khác |
| facebook_groups | Mạng xã hội | NOT_PERMITTED | Meta bỏ Groups API (2024); điều khoản cấm thu thập tự động. Nhập tay |
| zalo_groups | Mạng xã hội | NOT_PERMITTED | Không có API đọc tin nhóm. Nhập tay/chuyển tiếp |
| telegram_groups | Mạng xã hội | NOT_RESEARCHED | Hướng nghiên cứu: bot chính thức do admin nhóm thêm vào, có đồng ý |
| linkedin_groups | Mạng xã hội | NOT_RESEARCHED | |
| classifieds_vn | Website | RESEARCHING | Sơ bộ: một số trang rao vặt/diễn đàn ít tin chủ hàng hoặc không đọc tự động được |
| logistics_sites, industrial_park_sites, import_export_sites | Website | NOT_RESEARCHED | |
| muasamcong | Đấu thầu | BLOCKED | reCAPTCHA + trang lỗi cho trình đọc tự động. Tìm nguồn dữ liệu mở chính thức |
| baodauthau | Đấu thầu | ACTIVE (website tự quét) | Không làm lại ở đây |
| rfq_notices | Đấu thầu | NOT_RESEARCHED | |
| google_alerts_rss | Khác | ACTIVE (website tự đọc) | Chủ yếu quảng cáo/tin tức |
| email_alerts, official_integrations | Khác | NOT_RESEARCHED | |

## Mẫu ghi chép khi nghiên cứu (thêm dưới đây, mỗi nguồn một mục)

```
### <source_id> — <tên>  (ngày, người nghiên cứu)
- Truy cập: web/app/API/RSS; cần đăng nhập? robots.txt: <link + trích dòng liên quan>; điều khoản: <link + mục>
- Kết luận quyền: ALLOWED / ALLOWED_WITH_LIMITS (giới hạn…) / NOT_ALLOWED
- Lượng tin: ~N/ngày; tỷ lệ hàng tìm xe ~x%; quảng cáo ~y%
- Độ mới: có thời điểm đăng? tin sống bao lâu?
- Chi phí: 0 / …   Ưu tiên: P0–P3
- Đề xuất: làm adapter / nhập tay / bỏ
```

Không ghi ở đây: tên/link nhóm kín, nguồn chiến lược, thông tin tài khoản, dữ liệu mẫu thật.
