# AGENTS.md — hướng dẫn cho mọi agent lập trình (Antigravity, Codex, Claude Code…)

Đọc file này trước khi sửa bất cứ thứ gì. Chi tiết: [docs/HANDOVER.md](docs/HANDOVER.md) (bắt đầu ở đây), [docs/source-adapter-guide.md](docs/source-adapter-guide.md), [docs/api-contract.md](docs/api-contract.md).

## 1. Dự án là gì

`freight-data-crawler` thu thập **tin nhu cầu vận chuyển hàng hóa công khai** (ưu tiên: chủ hàng đang cần xe), chuẩn hóa, rồi gửi qua REST API có xác thực về website của một công ty vận tải ở Việt Nam. Website lưu vào cơ sở dữ liệu, chống trùng và báo Telegram cho nhân viên kinh doanh để liên hệ báo giá.

**Mục tiêu kinh doanh**: phát hiện sớm khách hàng thật đang cần vận chuyển. Đo bằng số tin hàng-tìm-xe hợp lệ, mới, đúng tuyến — **không** đo bằng số crawler hay số bài thu được. Một nguồn ít tin nhưng thật tốt hơn mười nguồn rác.

Repo này **công khai**. Website và cơ sở dữ liệu là hệ thống riêng, không nằm ở đây. Bạn không cần đọc mã website: hợp đồng API đủ để làm việc.

## 2. Kiến trúc

```
Nguồn → Adapter (fetch/parse) → Engine (normalize → validate → classify → dedupe) → FreightApiClient
      → HTTPS /api/internal/crawler/v1 → Website (chống trùng cuối cùng, D1, Telegram)
```

- Crawler **không** truy cập database, **không** có token Cloudflare/Telegram. Chỉ có `FREIGHT_API_BASE_URL` + `FREIGHT_API_KEY`.
- Checkpoint lưu ở website qua API (không ở runner, không trong Git).
- Chạy trên GitHub Actions `ubuntu-latest` (miễn phí cho repo public). Xem [docs/architecture.md](docs/architecture.md).

## 3. Công nghệ

Python 3.12, httpx (async), Pydantic v2, PyYAML, BeautifulSoup (parse HTML), Playwright **chỉ** khi nguồn cần JavaScript và được phép (extra `browser`), pytest + respx, ruff. Phụ thuộc pin trong `requirements*.txt`.

## 4. Cấu trúc

```
config/sources.yaml        Source Registry (công khai)       config/settings.yaml  mặc định không bí mật
src/freight_crawler/
  main.py                  CLI: run / list-sources / validate-config / due / health / needs-browser
  settings.py              đọc settings.yaml + biến môi trường
  core/                    base_adapter, crawler_engine, source_registry, scheduler, retry, checkpoint, logger
  models/                  freight_lead (data model 1.0), source (registry entry), crawl_result
  processors/              normalizer, classifier, validator, deduplicator
  clients/                 freight_api_client
  sources/<source_id>/     adapter.py (+ fixtures/ dữ liệu GIẢ LẬP)
  data/provinces.json      34 tỉnh/thành từ 12/06/2025 + tên cũ
tests/unit, tests/integration, tests/fixtures      scripts/check_public_repo.py      docs/
```

Lý do dùng `src/freight_crawler/` thay vì `src/` phẳng: tránh tên gói `src`, cài được bằng `pip install -e .`, import ổn định trong test và Actions.

## 5. Quy ước code

- `ruff check src tests scripts` phải sạch; dòng ≤ 140 ký tự; type hints; async cho I/O.
- Không thêm phụ thuộc mới nếu thư viện chuẩn/đang có làm được. Thêm thì pin version trong `requirements*.txt` và ghi lý do trong PR.
- Không sửa `core/`, `clients/`, `models/` để phục vụ một nguồn. Nếu interface thiếu, mở rộng có tương thích ngược và thêm test.
- Thông điệp log/commit bằng tiếng Anh; tài liệu cho chủ doanh nghiệp bằng tiếng Việt.

## 6. Quy tắc tạo Source Adapter

1. Nghiên cứu và **xác minh quyền** trước (mục 10). Ghi kết quả vào `config/sources.yaml` + `docs/source-registry.md`.
2. Tạo `src/freight_crawler/sources/<source_id>/adapter.py`, kế thừa `BaseAdapter`, cài `fetch_listings()` + `parse()` (và `fetch_details()` nếu cần). Mẫu: `sources/example/adapter.py`.
3. Mọi HTTP qua `self.get()` (đã có robots.txt, rate limit, nhận diện CAPTCHA/đăng nhập/403/429 → `AccessBlocked`).
4. `parse()` chỉ lấy điều nguồn ghi rõ. Không biết → để `None`. Dùng `processors/normalizer.py` cho tỉnh, số điện thoại, khối lượng, thời gian.
5. Fixture test chỉ là **dữ liệu giả lập** do bạn tự viết (không copy bài thật, không số điện thoại thật).
6. Unit test parse + integration test qua engine với API giả (`tests/conftest.py: FakeApi`). Chạy dry-run.
7. Bật nguồn: `enabled: true` chỉ khi trạng thái ≥ `ACCESS_VERIFIED` và `access_permission` đã xác minh. Lịch tự động chỉ khi `ACTIVE`.

Chi tiết từng bước: [docs/source-adapter-guide.md](docs/source-adapter-guide.md).

## 7. Data model và API

- Model: `models/freight_lead.py` (`FreightLead`, schema 1.0). Không thêm/đổi tên trường mà không cập nhật cả website (liên hệ chủ repo) và `docs/api-contract.md` + `docs/openapi.yaml`.
- Phân biệt `cargo_weight_kg` (hàng) và `vehicle_capacity_tons` (xe); `posted_at` (người đăng) và `crawled_at` (lúc thu).
- Thời gian có múi giờ; giờ không ghi múi giờ của nguồn Việt Nam hiểu là `Asia/Ho_Chi_Minh`.
- API: `POST /leads/import` theo lô ≤ 100 (client mặc định 50), kết quả từng item; chỉ gửi lại item `retryable`. Idempotent theo `source_id` + `external_id`.

Dùng API client:

```python
async with FreightApiClient(base_url, api_key) as api:
    resp = await api.import_batch("my_source", run_id, [lead.to_api_item() for lead in leads])
```

Thông thường bạn **không** gọi client trực tiếp: engine làm hết.

## 8. Lỗi và log

- `RetryableError` (tạm thời) → engine/client retry với exponential backoff. `PermanentError` → dừng nguồn đó.
- `AccessBlocked` → **dừng adapter ngay**, báo `blocked`. Không thử lại, không đổi IP/UA, không giải CAPTCHA.
- Một nguồn lỗi không làm dừng nguồn khác (engine cô lập).
- Log JSON qua `core/logger.py`, đã che số điện thoại/token. **Không** log nội dung bài, request/response body, cookie, header xác thực. Chỉ log mã lỗi, số lượng, `external_id`.

## 9. Bảo mật và repo công khai (bắt buộc)

Không bao giờ commit: API key, token (Cloudflare, Telegram, GitHub…), mật khẩu, cookie, session, browser storage state, file `.env`, dữ liệu crawler thật (CSV/JSON/DB), số điện thoại/tên người thật, ảnh chụp trang đã đăng nhập, danh sách nhóm kín hoặc nguồn chiến lược, log production. Cấu hình riêng tư → file overlay ngoài Git (`CRAWLER_SOURCES_OVERLAY`).

Trước mỗi commit: `python scripts/check_public_repo.py` (CI cũng chạy). Repo này mô tả kỹ thuật trung tính: không viết về mô hình kinh doanh, giá, khách hàng của công ty.

GitHub Actions: `permissions: contents: read`; action bên thứ ba pin theo commit SHA; không dùng `pull_request_target`; secrets chỉ ở workflow chạy từ `main`; không upload artifact chứa dữ liệu thật; không in secrets.

## 10. Dữ liệu cá nhân và quyền thu thập

- Chỉ thu thập nguồn **công khai** mà điều khoản + robots.txt cho phép, hoặc có API chính thức/văn bản cho phép.
- **Không** vượt kiểm soát truy cập: không đăng nhập tự động bằng tài khoản cá nhân, không giải/né CAPTCHA, không proxy xoay vòng, không giả dấu vân tay trình duyệt, không dùng công cụ đa tài khoản, không đọc nhóm kín.
- Facebook Groups, Zalo Groups: `NOT_PERMITTED` — **không tạo adapter**; nhân viên nhập tay trên website. Xetimhang: `NOT_PERMITTED` theo robots.txt — chỉ làm khi có API/cho phép bằng văn bản.
- Thông tin liên hệ: chỉ lấy khi nguồn cho phép xử lý và có trong bài; không suy đoán; chỉ gửi về API (không lưu ở đâu khác).
- Tôn trọng Nghị định 13/2023/NĐ-CP và Luật Bảo vệ dữ liệu cá nhân: tối thiểu dữ liệu, đúng mục đích.
- Nghi ngờ → để trạng thái `RESEARCHING`, ghi câu hỏi vào `docs/source-registry.md`, hỏi chủ repo.

## 11. Kiểm thử

```bash
pip install -r requirements-dev.txt && pip install --no-deps -e .
ruff check src tests scripts && python scripts/check_public_repo.py && pytest
python -m freight_crawler run --source <id> --dry-run --offline     # không gọi API
```

E2E với API thật (staging/local): `E2E_API_BASE_URL=… E2E_API_KEY=… pytest tests/integration/test_e2e_live.py`. Chỉ báo "test pass" khi đã thực sự chạy.

## 12. Chạy crawler

- Local: đặt `FREIGHT_API_BASE_URL`, `FREIGHT_API_KEY` (file `.env` không commit), `python -m freight_crawler run --source <id> [--dry-run]`.
- GitHub: Actions → **Crawl** → Run workflow (mặc định `dry_run = true`). Chỉ chạy từ `main`.
- Tần suất hỗ trợ: `manual`, `5m`, `10m`, `15m`, `30m`, `60m`, `daily` (trường `schedule`). Lịch GitHub có thể trễ/bỏ lượt: không phải realtime.

## 13. Definition of Done (một nguồn)

- [ ] Quyền thu thập đã xác minh, ghi trong registry (nguồn, ngày, bằng chứng: link điều khoản/robots/API docs).
- [ ] Adapter + fixture giả lập + unit test + integration test; `ruff`, `check_public_repo.py`, `pytest` xanh.
- [ ] Dry-run thật trên GitHub Actions: số tin, tỷ lệ hợp lệ, tỷ lệ `CARGO_REQUEST`, không lỗi; không lộ dữ liệu trong log.
- [ ] Chủ repo duyệt chạy thật (staging trước), rồi mới đặt `ACTIVE` + lịch.
- [ ] Cập nhật `docs/source-registry.md` và `docs/roadmap.md`.

## 14. Không được sửa tùy tiện

`core/crawler_engine.py` (thứ tự pipeline, quy tắc checkpoint), `clients/freight_api_client.py`, `models/freight_lead.py`, `core/base_adapter.py` (chặn/robots), `scripts/check_public_repo.py`, `.github/workflows/*` (quyền, pin SHA, điều kiện `main`). Thay đổi các phần này cần PR riêng, có lý do và test.

## 15. Chi phí

Mục tiêu 0đ: GitHub Actions runner chuẩn (repo public), không VPS, không proxy trả phí, không dịch vụ crawler trả phí, không API AI trả phí. Bất kỳ thứ gì phát sinh chi phí (kể cả bản dùng thử cần thẻ) → **dừng và hỏi chủ repo trước**. Giữ mỗi lần chạy ngắn, lịch thưa nhất mà vẫn đủ mới.
