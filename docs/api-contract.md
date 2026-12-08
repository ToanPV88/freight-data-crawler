# API contract (v1) — crawler → website

Tài liệu này mô tả **đúng API đã triển khai** trong Worker của website (`/api/internal/crawler/v1`). Bản máy đọc: [`openapi.yaml`](openapi.yaml). Chỉ có các endpoint dành cho crawler; API quản trị của website không công khai.

## Chung

| Mục | Giá trị |
|---|---|
| Base URL | `FREIGHT_API_BASE_URL` (GitHub Secret), ví dụ `https://<host>` — client tự thêm `/api/internal/crawler/v1` |
| Giao thức | HTTPS (HTTP chỉ cho `localhost` khi chạy thử) |
| Xác thực | `Authorization: Bearer <FREIGHT_API_KEY>` — khóa riêng cho crawler (≥ 24 ký tự), không dùng chung với tài khoản quản trị. Website có thể nhận 2 khóa cùng lúc để xoay khóa. |
| Định dạng | `Content-Type: application/json`, UTF-8 |
| Giới hạn | ≤ 100 item/lô, thân request ≤ 1.000.000 byte, 120 request/phút/khóa (vượt → `429`), checkpoint ≤ 4 KB |
| Phiên bản | Đường dẫn `/v1`; `schema_version` của dữ liệu phải là `1` hoặc `1.x` |
| Thời gian | ISO 8601 có múi giờ (`Z` hoặc `+07:00`). Website lưu UTC, hiển thị giờ Việt Nam. |

Lỗi luôn có dạng `{"error": "<code>", ...}` và **không chứa dữ liệu của tin** (không nội dung, không số điện thoại).

| HTTP | `error` | Retry? |
|---|---|---|
| 400 | `invalid_json` | Không |
| 401 | `unauthorized` (thiếu/sai khóa) | Không — kiểm tra secret |
| 404 | `not_found`, `unknown_api_version` | Không |
| 405 | `method_not_allowed` | Không |
| 409 | `run_id_conflict`, `checkpoint_version_conflict` (kèm `current_version`) | Không tự retry: đọc lại checkpoint ở lần chạy sau |
| 413 | `batch_too_large` (kèm `max_batch`), `body_too_large`, `checkpoint_too_large` | Không — chia nhỏ |
| 415 | `json_required` | Không |
| 422 | `unsupported_schema_version`, `invalid_source_id`, `items_required`, `test_data_not_allowed_in_production`, `run_id_required`, `invalid_status`, `checkpoint_object_required`, `invalid_expected_version` | Không |
| 429 | `rate_limited` (kèm `retry_after_seconds`) | Có, sau thời gian chờ |
| 5xx | `server_error` (kèm `retryable: true`), `crawler_api_disabled` (503: website chưa cấu hình khóa) | Có (backoff) |

`FreightApiClient` đã làm sẵn: retry 429/5xx/timeout/mất mạng tối đa 4 lần với exponential backoff + jitter; 4xx khác là lỗi vĩnh viễn.

## `GET /health`

```json
{"ok": true, "api_version": "1.0", "environment": "staging", "db": true, "time": "2026-12-08T03:00:00.000Z",
 "limits": {"max_batch": 100, "max_body_bytes": 1000000, "rate_per_minute": 120}}
```

## `POST /leads/import`

Request:

```json
{
  "schema_version": "1.0",
  "source_id": "example",
  "run_id": "example-gh123-1",
  "dry_run": false,
  "max_age_hours": 168,
  "items": [
    {
      "external_id": "post_001",
      "lead_type": "CARGO_REQUEST",
      "flags": ["URGENT"],
      "title": "Synthetic freight request",
      "content": "Synthetic freight request for testing",
      "origin_province": "Bắc Ninh",
      "destination_province": "Đà Nẵng",
      "vehicle_capacity_tons": 8,
      "posted_at": "2026-12-08T02:45:00Z",
      "source_url": "https://example.com/post/1"
    }
  ]
}
```

- `source_id`: `^[a-z0-9][a-z0-9_-]{1,39}$`. Nguồn `example`, `example-*`, `test-*` hoặc `"test": true` là **dữ liệu thử**: không bao giờ báo Telegram, và môi trường production từ chối ghi (chỉ cho `dry_run`).
- `dry_run: true`: kiểm tra + phân loại + chống trùng như thật nhưng **không ghi gì**, không báo.
- `max_age_hours` (1–2160, mặc định 168): tin có `posted_at` cũ hơn → `expired`, không lưu.
- Trường của item: xem [Data model](#data-model). Bắt buộc: `external_id`, `source_url`, và ít nhất một trong `title`/`content`. Không gửi `null` cũng được (bỏ trường).

Response `200`:

```json
{
  "api_version": "1.0", "run_id": "example-gh123-1", "dry_run": false,
  "received_count": 4, "inserted_count": 1, "updated_count": 0, "duplicate_count": 1,
  "rejected_count": 1, "retryable_count": 0, "expired_count": 0, "filtered_count": 1,
  "notification": {"sent": 1, "failed": 0, "unknown": 0, "skipped": 0},
  "results": [
    {"index": 0, "external_id": "post_001", "status": "inserted", "id": 123},
    {"index": 1, "external_id": "post_002", "status": "duplicate", "id": 98, "code": "same_content"},
    {"index": 2, "external_id": null, "status": "rejected", "code": "missing_external_id", "field": "external_id", "retryable": false},
    {"index": 3, "external_id": "post_004", "status": "filtered", "code": "advertisement"}
  ],
  "errors": [{"index": 2, "external_id": null, "code": "missing_external_id", "field": "external_id", "retryable": false}]
}
```

Trạng thái từng item:

| `status` | Ý nghĩa | Crawler làm gì |
|---|---|---|
| `inserted` | Tin mới đã lưu | — |
| `updated` | Cùng `source_id`+`external_id`, nội dung đổi (bài đã sửa). Không báo lại. | — |
| `duplicate` | Đã có: cùng `external_id` (`code` trống), trùng trong lô (`duplicate_in_batch`), cùng link (`same_url`), cùng nội dung + tuyến ở nguồn khác trong 30 ngày (`same_content`), hoặc hai lần ghi song song (`concurrent_insert`) | — |
| `expired` | `expires_at` đã qua hoặc `posted_at` cũ hơn `max_age_hours`. Không lưu. | — |
| `filtered` | `ADVERTISEMENT`/`IRRELEVANT`: lưu 14 ngày ở mục "Tin bị loại" để người duyệt xem, không báo | — |
| `rejected` | Dữ liệu sai (`code`: `missing_external_id`, `missing_source_url`, `missing_text`, `invalid_field` + `field`, `invalid_item`) | Sửa adapter, **không** gửi lại nguyên trạng |
| `retryable` | Lỗi lưu tạm thời (`storage_error`) | Gửi lại **chỉ** các item này |

Nếu mọi item đều `retryable`, HTTP là `503`. Gửi lại cùng item **an toàn**: chống trùng theo (`source_id`, `external_id`) nên không tạo tin mới, không báo Telegram lần nữa.

### Idempotency và chống trùng (website là nơi quyết định cuối cùng)

1. `source_id` + `external_id` (unique index).
2. Link gốc đã chuẩn hóa (bỏ `utm_*`, `fbclid`, `gclid`, `ref`, `#…`).
3. Dấu vân tay nội dung (chữ bỏ dấu, bỏ link, 400 ký tự đầu + tỉnh đi/đến) trong 30 ngày → phát hiện tin đăng lại ở nguồn khác.
4. Bài đã sửa: so `content_hash` → `updated`, không báo lại.

### Phân loại và báo Telegram (do website quyết định)

- Website dùng `lead_type` crawler gửi. Nếu `UNKNOWN`, website tự chấm bằng bộ lọc sẵn có. Nếu crawler nói `CARGO_REQUEST` mà nội dung giống quảng cáo → thêm cờ `SUSPICIOUS`.
- Báo Telegram (dùng bot + nhóm hiện có của website) khi **tất cả** đúng: `lead_type = CARGO_REQUEST`; không có cờ `SUSPICIOUS`; có tỉnh đi hoặc đến (hoặc nhận ra tuyến trong nội dung); `posted_at` trong 24 giờ gần nhất (website cấu hình được). Tin **không rõ `posted_at` không được báo** (trừ khi website bật cấu hình riêng). Dữ liệu thử không bao giờ báo.
- Mỗi tin chỉ được giành quyền gửi một lần (cập nhật có điều kiện trong D1). Telegram trả lỗi rõ ràng → `failed`, website tự gửi lại theo lịch (tối đa 3 lần). Hết thời gian chờ/mất kết nối → `unknown`, **không tự gửi lại** để tránh báo trùng.
- Tin `VEHICLE_AVAILABLE`, `TRANSPORT_TENDER`, `UNKNOWN` được lưu để xem trong trang quản trị, không báo.

## `POST /runs`

Ghi lần chạy (gọi lúc bắt đầu với `running`, lúc kết thúc với trạng thái cuối; cùng `run_id` → cập nhật).

```json
{"source_id": "example", "run_id": "example-gh123-1", "status": "success",
 "started_at": "2026-12-08T03:00:00Z", "finished_at": "2026-12-08T03:00:09Z",
 "stats": {"fetched": 8, "parsed": 8, "valid": 6, "sent": 6, "inserted": 4, "updated": 0, "duplicate": 1,
           "expired": 1, "filtered": 2, "rejected": 0, "retryable": 0, "errors": 0, "duration_ms": 9000,
           "expected_interval_minutes": 30},
 "error_code": null, "error_message": null}
```

`status`: `running | success | partial | failed | blocked`. `stats` chỉ nhận số. `error_message` ≤ 150 ký tự, **không** chứa dữ liệu tin. Trả `201` (mới) hoặc `200` (cập nhật); `409 run_id_conflict` nếu `run_id` thuộc nguồn khác. `expected_interval_minutes` dùng cho cảnh báo "crawler không chạy theo lịch".

## `GET /checkpoints?source_id=…` · `POST /checkpoints`

```json
GET  → {"source_id": "example", "version": 3, "checkpoint": {"newest_posted_at": "…", "recent_ids": ["…"]}, "updated_at": "…", "run_id": "…"}
POST ← {"source_id": "example", "checkpoint": {...}, "expected_version": 3, "run_id": "example-gh124-1"}
     → {"source_id": "example", "version": 4, "updated_at": "…"}
```

Checkpoint lưu bền trong D1 của website (không ở runner, không ở Git). `expected_version` là khóa lạc quan: nếu lần chạy khác đã lưu trước → `409 checkpoint_version_conflict` (kèm `current_version`), không ghi đè. `expected_version: null` = ghi đè không kiểm (không dùng trong code thường). Checkpoint là JSON object ≤ 4 KB, không chứa dữ liệu cá nhân.

## `GET /sources`

Số liệu theo dõi từng nguồn (14 ngày gần nhất), tính từ các lần chạy đã ghi:

```json
{"sources": [{"source_id": "example", "last_run_at": "…", "last_status": "success", "last_success_at": "…",
  "last_error_at": null, "last_error": null, "runs_14d": 12, "success_rate_14d": 1, "last_stats": {...},
  "consecutive_zero_fetch": false, "expected_interval_minutes": 30, "checkpoint_version": 4, "checkpoint_updated_at": "…"}],
 "notify": {"max_age_hours": 24, "undated": false}}
```

Website tự cảnh báo qua Telegram (mỗi vấn đề một lần) khi một nguồn: không chạy quá 3 lần chu kỳ (tối thiểu 3 giờ), 3 lần liền thu 0 tin, hoặc bị chặn (`blocked`). Lịch kiểm tra: 2 tiếng/lần từ 6:00–22:00 giờ Việt Nam.

## Data model

Xem `src/freight_crawler/models/freight_lead.py` (Pydantic, `schema_version` 1.0). Giới hạn API: chuỗi bị cắt theo độ dài tối đa; số ngoài khoảng → `invalid_field`.

| Nhóm | Trường |
|---|---|
| Nguồn | `source_id` (cấp lô), `source_name`, `source_type`, `external_id`*, `source_url`*, `group_name`, `group_url` |
| Nhu cầu | `lead_type`, `flags[]`, `title`, `content` (≤ 5000), `origin_province/district/address`, `destination_province/district/address`, `cargo_type`, `cargo_weight_kg` (0–1.000.000), `cargo_volume_m3`, `vehicle_type`, `vehicle_capacity_tons` (0–200), `vehicle_quantity`, `transport_date`, `pickup_time`, `expected_price` (cần `currency`), `currency`, `distance_km`, `urgency` |
| Liên hệ (nội bộ) | `contact_name`, `contact_phone`, `contact_channel`, `contact_url` — chỉ khi nguồn cho phép xử lý; website chỉ hiện trong trang quản trị có đăng nhập và tin Telegram nội bộ |
| Quản lý | `posted_at`, `crawled_at`, `first_seen_at`, `last_seen_at`, `updated_at`, `expires_at`, `fingerprint`, `status`, `confidence_score` (0–1) |

`lead_type`: `CARGO_REQUEST` (P0), `VEHICLE_AVAILABLE` (P1), `TRANSPORT_TENDER` (P2), `ADVERTISEMENT`, `IRRELEVANT`, `UNKNOWN`. `flags`: `FULL_TRUCK_LOAD`, `PARTIAL_LOAD`, `RETURN_TRIP`, `URGENT`, `SUSPICIOUS`.

Lưu giữ phía website: tin 60 ngày, tin bị loại 14 ngày, lần chạy 90 ngày. Không có API đọc lại nội dung tin (crawler không cần).
