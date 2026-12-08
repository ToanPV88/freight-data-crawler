# Lộ trình / backlog cho Codex

Ưu tiên nguồn mang lại **khách hàng thật** (chủ hàng cần xe), không chạy theo số crawler hay số bài. Mỗi mục có issue tương ứng trên GitHub (nhãn `P0`…`P3`).

## P0 — nguồn mang lại khách trực tiếp
- [x] Nghiên cứu Xetimhang.vn: xác nhận lại robots/điều khoản (`NOT_PERMITTED`; cần API/cho phép chính thức).
- [x] Nghiên cứu Tìm Hàng Nhanh (app): xác nhận app đóng cần tài khoản, không có web/API công khai (`AUTH_REQUIRED`).
- [x] Nghiên cứu VTGO: xác nhận app đóng cần tài khoản, không có web/API công khai (`AUTH_REQUIRED`).
- [x] Nghiên cứu XGo (app): xác nhận app đóng cần tài khoản, không có web/API công khai (`AUTH_REQUIRED`).
- [x] Tìm thêm các sàn giao dịch vận tải Việt Nam (`viettrucks.com`, `txepro.vn`, `vantainghean.com`, `containergo.vn`, `gosmartlog.com`, `ecotruck.vn`, `shipping4u.vn`, `netloading.com`, `timxe.vn`).
- [x] Đánh giá lượng tin hàng tìm xe từng nguồn (không lưu dữ liệu thật).
- [x] Xác định quyền thu thập + API chính thức cho từng nguồn; cập nhật registry.
- [ ] Xây adapter cho sàn P0 khi có API/thỏa thuận dữ liệu chính thức.

## P1 — hội nhóm
- [ ] Facebook Groups: chỉ nghiên cứu hình thức **được cấp phép** (hiện NOT_PERMITTED; không cào, không tự động tài khoản).
- [ ] Zalo Groups: như trên (hiện NOT_PERMITTED).
- [x] Telegram: thiết kế & xây adapter Bot API chính thức (`TelegramGroupsAdapter`, `getUpdates`) cho nhóm/kênh có admin thêm bot.
- [ ] Tổng hợp các hình thức tích hợp được cấp phép (API chính thức, webhook, email alert, chuyển tiếp thủ công có cấu trúc).
- [ ] Bật và kiểm thử `telegram_groups` với bot token + nhóm được cấp quyền qua overlay riêng.

## P2 — mở rộng nguồn
- [x] Website rao vặt (xác minh lại từng trang: `chotot`, `muaban`, `otofun`, `weblogistics`, v.v. — gần 0 tin chủ hàng mới).
- [ ] Website logistics / đăng nhu cầu thuê xe.
- [ ] Website xuất nhập khẩu, khu công nghiệp.
- [x] Nguồn đấu thầu, mời báo giá công khai: xây `VinacominBiddingAdapter` (`vinacomin_bidding`), kiểm thử với dữ liệu thật qua dry-run; xác minh thêm `dauthau.net` (`BLOCKED`), `tender.vietsov.com.vn`.
- [ ] Nguồn khách hàng B2B khác hợp lệ.

## P3 — tối ưu
- [ ] Bộ test phân loại lớn hơn (câu giả lập theo văn phong thật), đo precision cho `CARGO_REQUEST`.
- [ ] Cải thiện trích tuyến/quận huyện, khối lượng, loại xe, ngày chở.
- [ ] Phát hiện tin trùng nhiều nguồn tốt hơn (website hiện dùng dấu vân tay nội dung + tuyến, 30 ngày).
- [ ] Phát hiện tin hết hạn theo nguồn; tối ưu `max_age_hours`.
- [ ] Tối ưu GitHub Actions (thời gian cài, chỉ chạy nguồn đến lượt).
- [ ] Đề xuất (cho website) tối ưu D1: số row read/write mỗi lô.
- [ ] Tăng tỷ lệ tin hàng tìm xe thực tế, giảm tin rác.

## Đã xong (nền tảng)
Framework, adapter mẫu, API phía website, checkpoint, theo dõi nguồn, workflow, tài liệu (2026-12).
