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
| timhangnhanh | Sàn vận tải | AUTH_REQUIRED | Xác minh 2026-12-08: chỉ có app di động (`com.nl.mobin`), không có bảng tin web hay API công khai |
| vtgo | Sàn vận tải | AUTH_REQUIRED | Xác minh 2026-12-08: app có tài khoản, web chỉ giới thiệu, không có danh sách đơn/API công khai |
| xgo | Sàn vận tải | AUTH_REQUIRED | Xác minh 2026-12-08: app có tài khoản, web chỉ giới thiệu/bài viết, không có danh sách đơn/API công khai |
| other_marketplaces | Sàn vận tải | RESEARCHING | Đã kiểm tra 2026-12-08: `viettrucks.com`, `txepro.vn`, `containergo.vn`, `gosmartlog.com` (STX), `ecotruck.vn`, `vantainghean.com`, `shipping4u.vn`, `netloading.com`, `timxe.vn` (chi tiết bên dưới) |
| facebook_groups | Mạng xã hội | NOT_PERMITTED | Meta bỏ Groups API (2024); điều khoản cấm thu thập tự động. Nhập tay |
| zalo_groups | Mạng xã hội | NOT_PERMITTED | Không có API đọc tin nhóm cá nhân. Nhập tay/chuyển tiếp |
| telegram_groups | Mạng xã hội | IMPLEMENTING | Adapter dùng Bot API chính thức (`getUpdates`); cần admin nhóm thêm bot và cấu hình token + `allowed_chat_ids` qua overlay riêng |
| linkedin_groups | Mạng xã hội | NOT_RESEARCHED | |
| classifieds_vn | Website | RESEARCHING | Đã kiểm tra thêm `weblogistics.vn` (JS challenge + phần lớn quảng cáo/hỏi đáp XNK), `muabannhanh`, `vatgia`, `otofun`: gần 0 tin chủ hàng mới |
| logistics_sites, industrial_park_sites, import_export_sites | Website | NOT_RESEARCHED | |
| vinacomin_bidding | Đấu thầu | TESTING | API công khai `vinacomin.vn/api/app/bid/page`, đã viết adapter & kiểm thử dữ liệu thật (2026-12-08); chờ duyệt `ACTIVE` |
| muasamcong | Đấu thầu | BLOCKED | reCAPTCHA + cấm quét tự động; chưa có open API miễn phí (kiểm tra lại 2026-12-08) |
| baodauthau | Đấu thầu | ACTIVE (website tự quét) | Không làm lại ở đây |
| rfq_notices | Đấu thầu | RESEARCHING | Đã kiểm tra `dauthau.net` (Cloudflare 403 + trả phí điểm), `tender.vietsov.com.vn` (ít tin vận tải đường bộ), `thanhcong.com.vn` (rải rác) |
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

## Kết quả nghiên cứu đã xác minh

### vinacomin_bidding — Vinacomin (TKV) Thông báo mời chào giá (2026-12-08)
- Truy cập: API JSON công khai `https://vinacomin.vn/api/app/bid/page` (header `language: vi`), trang chi tiết `https://vinacomin.vn/vi/bidding/<bidInfoId>`; không cần đăng nhập, không CAPTCHA. `https://vinacomin.vn/robots.txt` chuyển hướng `/vi/robots.txt` trả về `404` (không cấm truy cập tự động).
- Kết luận quyền: `ALLOWED`
- Lượng tin: ~15–25 gói mời chào giá/mời thầu thuê xe tải, xe bồn, xe cẩu, dịch vụ vận chuyển hàng hóa/vật tư mỗi tháng từ các đơn vị thành viên TKV toàn quốc (sau khi lọc bỏ thông báo kết quả, xe đưa đón CBCNV, rác thải, phụ tùng).
- Độ mới: Có `publishTime` chính xác theo giờ Việt Nam (`Asia/Ho_Chi_Minh`); gói thầu thường mở 7–30 ngày (`max_age_hours: 720`).
- Chi phí: `0` · Ưu tiên: `P2`
- Đề xuất: **Làm adapter** (`VinacominBiddingAdapter`, trạng thái `TESTING`, chạy tay/dry-run trước khi bật `ACTIVE`).

### telegram_groups — Telegram Bot API chính thức (2026-12-08)
- Truy cập: Official Bot API `https://api.telegram.org/bot<TOKEN>/getUpdates` (`https://core.telegram.org/bots/api`); yêu cầu bot token chính thức (`TELEGRAM_CRAWLER_BOT_TOKEN`) và bot phải được quản trị viên nhóm/kênh chủ động thêm vào. Không tự động hóa tài khoản cá nhân (không dùng MTProto/userbot).
- Kết luận quyền: `ALLOWED_WITH_LIMITS` (chỉ đọc các nhóm/kênh mà quản trị viên đã thêm bot; lọc theo `allowed_chat_ids` trong file overlay ngoài Git).
- Lượng tin: Phụ thuộc nhóm/kênh được kết nối; phân loại `CARGO_REQUEST` bằng `RuleBasedClassifier`.
- Độ mới: Có Unix timestamp (`message.date`) chính xác từng giây.
- Chi phí: `0` · Ưu tiên: `P1`
- Đề xuất: **Làm adapter** (`TelegramGroupsAdapter`, giữ `enabled: false` trong cấu hình công khai; bật qua `CRAWLER_SOURCES_OVERLAY`).

### other_marketplaces — Rà soát các sàn vận tải khác tại Việt Nam (2026-12-08)
- `viettrucks.com` (`/tim-hang.html`): Yêu cầu đăng nhập để xem thông tin hàng → `AUTH_REQUIRED`.
- `txepro.vn`: `robots.txt` cho phép trang giới thiệu nhưng cấm `/api/` và `/don-cua-ban`; đơn hàng nằm trong tài khoản/app → `AUTH_REQUIRED`.
- `vantainghean.com` (`/hang-hoa/`): Có mục "Hàng tìm xe" công khai tuyến Nghệ An–Hà Tĩnh nhưng trả về trang chờ JS chống bot (`One moment, please...`) với HTTP client, tổng chỉ 28 tin và tin hàng tìm xe mới nhất từ 28/10/2026 → `BLOCKED` / quá ít tin.
- `containergo.vn` (CoGo) & `gosmartlog.com` (STX): Sàn B2B yêu cầu đăng ký/xét duyệt hồ sơ đối tác; không có danh sách đơn công khai → `AUTH_REQUIRED`.
- `ecotruck.vn`, `netloading.com`, `timxe.vn`, `shipping4u.vn`: Hoạt động qua app đóng, lỗi SSL, chuyên xe ghép hành khách, hoặc ngừng cập nhật từ 08/2025 → Bỏ.

### rfq_notices — Các cổng mời thầu / mời chào giá khác (2026-12-08)
- `dauthau.net`: Chặn Cloudflare HTTP `403` với HTTP client và thu phí điểm xem HSMT → `BLOCKED`.
- `tender.vietsov.com.vn`: HTML công khai không `robots.txt` (`404`), nhưng trong 89 gói mới nhất gần như 0 gói thuê xe tải chở hàng đường bộ (chủ yếu thiết bị dầu khí và xe chở người) → Bỏ.
- `thanhcong.com.vn` (`/vi/category/bid/`): Có WordPress REST API công khai, nhưng số gói vận tải rất thưa → Chưa làm adapter riêng.
