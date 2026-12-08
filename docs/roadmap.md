# Lộ trình / backlog cho agent phát triển

Ưu tiên nguồn mang lại **khách hàng thật** (chủ hàng cần xe), không chạy theo số crawler hay số bài. Mỗi mục có issue tương ứng trên GitHub (nhãn `P0`…`P3`).

## P0 — nguồn mang lại khách trực tiếp
- [ ] Nghiên cứu Xetimhang.vn: xác nhận lại robots/điều khoản; có API/hình thức hợp tác dữ liệu chính thức không? Soạn thư xin phép để chủ repo gửi.
- [ ] Nghiên cứu Tìm Hàng Nhanh (app): API/chương trình kết nối chính thức, điều khoản.
- [ ] Nghiên cứu VTGO.
- [ ] Nghiên cứu XGo (app): API/điều khoản.
- [ ] Tìm thêm các sàn giao dịch vận tải Việt Nam có tin chủ hàng công khai.
- [ ] Đánh giá lượng tin hàng tìm xe từng nguồn (mẫu bằng tay, không lưu dữ liệu thật).
- [ ] Xác định quyền thu thập + API chính thức cho từng nguồn; cập nhật registry.
- [ ] Xây adapter cho nguồn khả thi nhất (theo source-adapter-guide), dry-run, chủ repo duyệt.

## P1 — hội nhóm
- [ ] Facebook Groups: chỉ nghiên cứu hình thức **được cấp phép** (hiện NOT_PERMITTED; không cào, không tự động tài khoản).
- [ ] Zalo Groups: như trên (hiện NOT_PERMITTED).
- [ ] Telegram: bot chính thức do admin nhóm/kênh thêm vào với sự đồng ý; thiết kế adapter dạng webhook/Bot API.
- [ ] Tổng hợp các hình thức tích hợp được cấp phép (API chính thức, webhook, email alert, chuyển tiếp thủ công có cấu trúc).
- [ ] Xây adapter phù hợp cho hình thức đã được phép.

## P2 — mở rộng nguồn
- [ ] Website rao vặt (xác minh lại từng trang). - [ ] Website logistics / đăng nhu cầu thuê xe.
- [ ] Website xuất nhập khẩu, khu công nghiệp. - [ ] Nguồn đấu thầu, mời báo giá (dữ liệu mở chính thức).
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
