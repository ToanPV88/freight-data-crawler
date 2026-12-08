# Kiến trúc

## Luồng dữ liệu

```
GitHub Actions (ubuntu-latest, chạy tay / lịch)            Website (Cloudflare Worker + D1, repo riêng)
┌──────────────────────────────────────────────┐            ┌─────────────────────────────────────────────┐
│ CLI main.py                                  │            │ /api/internal/crawler/v1                    │
│  └ CrawlerEngine (song song theo nguồn)      │   HTTPS    │  auth khóa crawler → validate → chống trùng │
│     ├ Adapter.fetch_listings/details/parse   │  Bearer    │  → lưu (bảng "Tin cần xe" sẵn có)           │
│     ├ normalizer → FreightLead (Pydantic)    │ ─────────▶ │  → quyết định báo → Telegram bot sẵn có     │
│     ├ validator (độ mới) → classifier (rule) │            │  checkpoint · lần chạy · theo dõi nguồn     │
│     ├ deduplicator (trong lần chạy)          │ ◀───────── │  cảnh báo crawler ngừng / 0 tin (cron)      │
│     └ FreightApiClient (lô, retry)           │  kết quả   │                                             │
└──────────────────────────────────────────────┘  từng item └─────────────────────────────────────────────┘
```

- **Website là nguồn sự thật**: chống trùng cuối cùng, lưu trữ, thông báo, checkpoint. Crawler không có quyền database, không có token Telegram/Cloudflare.
- Website không polling crawler; crawler đẩy dữ liệu ngay sau khi thu.
- Website tái dùng chức năng sẵn có: danh sách "Tin cần xe" trong trang quản trị (lọc, trả lời soạn sẵn, "Tin bị loại"), bot Telegram, bảng lịch sử quét, lịch Cron của Worker.

## Thành phần trong repo

| Module | Vai trò |
|---|---|
| `core/base_adapter.py` | Interface adapter + HTTP an toàn (robots.txt, rate limit, phát hiện CAPTCHA/đăng nhập/403/429 → `AccessBlocked`) |
| `core/crawler_engine.py` | Điều khiển pipeline, cô lập lỗi từng nguồn, timeout, dừng êm (SIGTERM), checkpoint, báo cáo lần chạy |
| `core/source_registry.py` | Đọc `config/sources.yaml` (+ overlay riêng), nạp adapter theo đường dẫn `module:Class` |
| `core/scheduler.py` | Chọn nguồn đến lượt trên mỗi tick cron 5 phút (5/10/15/30/60 phút, hằng ngày) |
| `core/retry.py` | Exponential backoff + jitter, rate limiter |
| `core/checkpoint.py` | Lưu checkpoint qua API (khóa lạc quan theo phiên bản); bộ nhớ cho dry-run/test |
| `core/logger.py` | Log JSON, che số điện thoại/token |
| `processors/*` | Chuẩn hóa tỉnh (34 tỉnh mới + tên cũ), SĐT, khối lượng, thời gian; phân loại rule-based; kiểm tra độ mới; chống trùng trong lần chạy |
| `clients/freight_api_client.py` | Gọi API: xác thực, chia lô, retry lỗi tạm thời, phân biệt lỗi vĩnh viễn |

## Checkpoint và phục hồi

1. Đầu lần chạy: đọc checkpoint (`version`, dữ liệu do adapter định nghĩa, mặc định `newest_posted_at` + 200 `external_id` gần nhất).
2. Adapter đọc từ trang mới nhất, dừng khi gặp tin đã thấy (incremental).
3. Chỉ lưu checkpoint khi lần chạy **hoàn tất** và **mọi item** đã ở trạng thái cuối (không còn `retryable`). Bị ngắt giữa chừng, API lỗi, hết lượt retry → không lưu → lần sau đọc lại, API chống trùng nên không tạo tin trùng.
4. Lưu với `expected_version`: hai lần chạy song song thì chỉ một lần lưu được, lần kia báo `checkpoint_conflict`.

## Song song và giới hạn

- Nhiều nguồn chạy song song (`max_parallel_sources`, mặc định 3); trong một nguồn, `concurrency` giới hạn số request chi tiết đồng thời; `rate_limit_per_minute` giãn cách mọi request tới nguồn.
- Workflow có `concurrency` group theo lựa chọn nguồn để không chạy trùng.
- `timeout_seconds` theo nguồn; job GitHub 55 phút.

## Mở rộng phân loại

`processors/classifier.py` định nghĩa `Classifier` (Protocol). Có thể thêm bộ phân loại AI cùng interface; dịch vụ AI trả phí cần chủ repo duyệt trước. Website vẫn chấm lại và là bên quyết định báo.
