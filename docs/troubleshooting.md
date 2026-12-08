# Xử lý sự cố

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `api_not_configured` | Thiếu `FREIGHT_API_BASE_URL`/`FREIGHT_API_KEY` | Đặt secrets / biến môi trường, hoặc dùng `--dry-run --offline` |
| `http_401:unauthorized` | Sai khóa, hoặc khóa website chưa cập nhật | So `FREIGHT_API_KEY` với `CRAWLER_API_KEY` của website |
| `http_503:crawler_api_disabled` | Website chưa đặt `CRAWLER_API_KEY` | Chủ website đặt secret rồi deploy |
| `http_422:test_data_not_allowed_in_production` | Gửi nguồn `example` (giả lập) không dry-run vào production | Đúng thiết kế. Dùng dry-run hoặc staging |
| `http_413:batch_too_large` | Lô > 100 | Giảm `api_batch_size` |
| `http_429` / `api_retry` nhiều | Quá 120 request/phút | Giảm song song, tăng lô |
| Status `blocked` + `captcha`/`forbidden`/`login_required`/`robots_disallowed`/`rate_limited_by_source` | Nguồn chặn truy cập tự động | **Không lách**. Tắt nguồn, cập nhật registry (`BLOCKED`/`NOT_PERMITTED`), báo chủ repo |
| `checkpoint_conflict` | Hai lần chạy cùng nguồn chồng nhau | Lần sau tự đọc lại; kiểm tra `concurrency` của workflow |
| `timeout` | Nguồn chậm/`max_pages` lớn | Giảm `max_pages`, tăng `timeout_seconds` (≤ 3300) |
| `source_not_runnable` | `enabled: false` hoặc trạng thái chưa cho chạy | Đúng thiết kế; xem registry |
| Nhiều `rejected` | Adapter map sai trường | Xem `errors[].field` trong log, sửa `parse()`, thêm test |
| Nhiều `filtered` | Nguồn toàn quảng cáo | Đánh giá lại nguồn; chỉnh classifier |
| 0 tin nhiều lần liền | Nguồn đổi giao diện hoặc chặn | Chạy dry-run, so fixture; website đã gửi cảnh báo Telegram |
| Không thấy lần chạy theo lịch | GitHub tắt workflow sau 60 ngày không hoạt động, hoặc trễ lịch | Actions → workflow → Enable; xem Health check |

Log là JSON trên stderr, đã che SĐT/token. Không bật log body để gỡ lỗi trên GitHub Actions (repo công khai: log ai cũng xem được). Cần xem dữ liệu → chạy local.
