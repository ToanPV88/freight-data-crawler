# Triển khai và vận hành

## Secrets (GitHub → Settings → Secrets and variables → Actions → New repository secret)

| Secret | Giá trị |
|---|---|
| `FREIGHT_API_BASE_URL` | Địa chỉ website, chỉ gồm `https://tên-miền` (không thêm đường dẫn) |
| `FREIGHT_API_KEY` | Khóa riêng cho crawler, **trùng** với `CRAWLER_API_KEY` đã đặt cho website |

Không thêm token Cloudflare, Telegram hay mật khẩu quản trị vào repo này. Chưa có secrets thì workflow chỉ chạy dry-run offline.

## Workflow

| Workflow | Khi nào | Secrets |
|---|---|---|
| `test.yml` | PR và push `main` | Không có |
| `crawl.yml` | Chạy tay (Actions → Crawl → Run workflow). Chọn `source` hoặc `all_enabled`; `dry_run` mặc định bật. Chỉ chạy từ `main`. | Có |
| `health-check.yml` | Hằng ngày 07:30 giờ VN + chạy tay. Lỗi → GitHub gửi email | Có |

Chi phí: repo công khai dùng runner chuẩn `ubuntu-latest` miễn phí. Một lần chạy mẫu ~1 phút.

## Chạy thử lần đầu

1. Đặt 2 secrets ở trên.
2. Actions → **Health check** → Run workflow → phải xanh (`API ok=True`).
3. Actions → **Crawl** → source `example`, `dry_run` bật → xanh, xem bảng tóm tắt.
4. Nguồn `example` là dữ liệu giả lập: production luôn từ chối ghi (chỉ dry-run), không bao giờ báo Telegram.

## Bật lịch tự động (chỉ khi có nguồn ACTIVE)

1. Nguồn đạt Definition of Done (AGENTS.md §13), chủ repo đồng ý.
2. `config/sources.yaml`: `implementation_status: ACTIVE`, `schedule: 15m|30m|60m|daily…`.
3. `crawl.yml`: bỏ comment khối `schedule` (cron `*/5 * * * *`; lệnh `due` chọn nguồn đến lượt). Mỗi tick không có nguồn đến lượt kết thúc trong vài giây.
4. Theo dõi 1–2 ngày bằng Health check và tab "Tin cần xe" của website.

Lưu ý: GitHub có thể trễ hoặc bỏ lượt chạy theo lịch lúc tải cao; workflow theo lịch bị **tự tắt sau 60 ngày repo không có hoạt động** (commit). Website cảnh báo qua Telegram khi một nguồn quá 3 chu kỳ không chạy; khi đó vào Actions bật lại workflow.

## Rollback

- Một nguồn lỗi/rác: đặt `enabled: false` (hoặc `PAUSED`) → merge. Dữ liệu đã gửi vẫn ở website; xóa trong trang quản trị nếu cần.
- Lỗi code: revert commit trên `main`. Website không phụ thuộc phiên bản crawler (API có phiên bản `/v1`).
- Khóa bị lộ: tạo khóa mới, đặt `CRAWLER_API_KEY` của website = "mới,cũ" (nhận cả hai), cập nhật `FREIGHT_API_KEY`, rồi bỏ khóa cũ.
