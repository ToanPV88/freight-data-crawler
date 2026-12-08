# Bàn giao cho agent phát triển tiếp (Antigravity, Codex…)

Đọc [AGENTS.md](../AGENTS.md) trước (quy tắc bắt buộc). File này: trạng thái thực tế và cách làm việc tiếp.
Cập nhật 2026-12-08: bàn giao cho **Google Antigravity** (cách dùng ở mục 0). Bản trước viết cho Codex; nội dung vẫn đúng cho mọi agent.

## 0. Dùng với Antigravity

- Mở thư mục repo làm workspace. Antigravity tự đọc `AGENTS.md` ở gốc repo làm Rules; thêm quy tắc riêng trong `.agents/rules/` (mỗi file ≤ 12.000 ký tự). Không thêm `GEMINI.md` để tránh hai bộ quy tắc chồng nhau.
- Workflow có sẵn trong `.agents/workflows/`: `/kiem-tra` (chạy kiểm tra trước commit), `/them-nguon` (quy trình thêm một nguồn).
- Chế độ terminal: để Antigravity **hỏi trước** khi chạy lệnh (không bật tự chạy mọi lệnh). Không cho agent dùng trình duyệt của nó để đăng nhập/đọc trang của nguồn cần tài khoản hay đã chặn robot.
- Chỉ chủ repo được merge vào `main`; agent làm trên nhánh riêng và mở PR. Secret chỉ nằm ở GitHub Secrets hoặc `.env` local (không commit).
- Kết quả nghiên cứu nguồn ghi vào `docs/source-registry.md` + `config/sources.yaml` theo mẫu, kèm ngày và link bằng chứng.

## 1. Claude đã hoàn thành

- Framework Python: interface `BaseAdapter`, `CrawlerEngine` (song song, timeout, retry/backoff, rate limit, dry-run, dừng êm, checkpoint, cô lập lỗi, báo cáo lần chạy), `SourceRegistry` (nạp adapter theo cấu hình, không sửa engine), scheduler (5/10/15/30/60 phút, hằng ngày, chạy tay), log JSON có che dữ liệu.
- Data model thống nhất `FreightLead` (schema 1.0), chuẩn hóa (34 tỉnh mới + tên cũ, SĐT, khối lượng hàng vs tải trọng xe, giờ VN), phân loại rule-based (6 loại + 5 thuộc tính), kiểm tra độ mới, chống trùng trong lần chạy.
- `FreightApiClient`: xác thực, chia lô, retry lỗi tạm thời, kết quả từng item, checkpoint có khóa phiên bản.
- Adapter mẫu `example` (dữ liệu giả lập; chế độ fixture và HTTP qua respx).
- API phía website `/api/internal/crawler/v1` (health, leads/import, runs, checkpoints, sources) ghi vào database hiện có, chống trùng, báo Telegram bằng bot hiện có, gửi lại khi Telegram lỗi, cảnh báo nguồn ngừng chạy/0 tin. Mô tả: [api-contract.md](api-contract.md), [openapi.yaml](openapi.yaml).
- Workflow `test.yml`, `crawl.yml` (chạy tay, mặc định dry-run), `health-check.yml`.
- Test: unit + integration với API giả; E2E với Worker thật chạy local (`wrangler dev` + D1 local) — xem mục 6.
- Source Registry ban đầu, roadmap, GitHub Issues backlog.

## 2. Chưa hoàn thành

- **Chưa có adapter nguồn thật nào.** Mọi nguồn thật ở `NOT_RESEARCHED`/`AUTH_REQUIRED`/`NOT_PERMITTED`/`BLOCKED`. Đây là việc tiếp theo.
- Chưa bật lịch tự động (chờ nguồn `ACTIVE`).
- Chưa có giấy phép mã nguồn (chủ repo chưa chọn) — không tự thêm `LICENSE`.
- Phân loại AI: mới có interface; không dùng dịch vụ trả phí khi chưa được duyệt.

## 2b. Trạng thái triển khai (2026-12-08)

- Website: API `/api/internal/crawler/v1` đã merge (migration `0008_crawler.sql` chỉ thêm cột/index). Staging đã chạy E2E đạt (lần 1: 4 tin mới, lần 2: 0 tin vì trùng). Production: chủ repo đã tạo secret `CRAWLER_API_KEY` (website) và `FREIGHT_API_KEY`, `FREIGHT_API_BASE_URL` (repo này); API chỉ hoạt động sau khi chạy "Deploy production" của website.
- Kiểm tra sơ bộ nguồn P0 (2026-12-08): VTGO, Tìm Hàng Nhanh, XGo đều là app cần tài khoản, không có danh sách tin hay API công khai → `AUTH_REQUIRED`. Xetimhang: robots.txt chặn agent tự động → `NOT_PERMITTED`. **Hiện chưa có nguồn nào được phép đọc tự động.** Hai hướng còn lại: (1) xin API/thỏa thuận dữ liệu (chủ repo gửi thư), (2) tìm nguồn web công khai cho phép robot (nhóm P2 trong roadmap).

## 3. Kiến trúc thực tế
Xem [architecture.md](architecture.md). Điểm chính: crawler chỉ gọi API; website (repo riêng) là nơi duy nhất ghi database, chống trùng, quyết định và gửi Telegram, lưu checkpoint. Tin crawler hiện trong tab "Tin cần xe" của trang quản trị website, kèm loại tin, thuộc tính, tuyến, hàng, xe, liên hệ (nếu có).

## 4. Vấn đề kỹ thuật còn tồn tại
- Lịch GitHub Actions không đảm bảo đúng giờ; repo không có commit 60 ngày → workflow theo lịch bị tắt (website có cảnh báo heartbeat).
- `max_pages` cắt backlog cũ có chủ đích (ưu tiên tin mới); nguồn nhiều tin cần cân chỉnh.
- Classifier rule-based đơn giản; cần bộ câu mẫu lớn hơn từ nguồn thật (viết lại thành giả lập).
- `extract_route` chỉ nhận dạng "<tỉnh> đi/ra/vào/về/đến <tỉnh>"; quận/huyện chưa chuẩn hóa.
- Tên tỉnh cũ được đổi sang tỉnh mới (ví dụ Long An → Tây Ninh); nội dung gốc vẫn giữ trong `content`.

## 5. Setup local

```bash
git clone https://github.com/toanpv88/freight-data-crawler && cd freight-data-crawler
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt && pip install --no-deps -e .
cp .env.example .env     # điền khi cần gọi API thật; .env không bao giờ commit
set -a; . ./.env; set +a
```

Secrets: `FREIGHT_API_BASE_URL`, `FREIGHT_API_KEY` (xin chủ repo; trên GitHub đã cấu hình ở Secrets). Không cần secret nào để chạy test.

## 6. Test

```bash
ruff check src tests scripts
python scripts/check_public_repo.py
pytest                                      # unit + integration (API giả trong tests/conftest.py)
E2E_API_BASE_URL=… E2E_API_KEY=… pytest tests/integration/test_e2e_live.py   # API thật: local/staging
```

E2E với website chạy local (cần quyền repo website): `npm run db:migrate:local`, đặt `CRAWLER_API_KEY` trong `.dev.vars`, `npx wrangler dev`, rồi `E2E_API_BASE_URL=http://127.0.0.1:8787`.

## 7. Chạy crawler

```bash
python -m freight_crawler list-sources
python -m freight_crawler validate-config
python -m freight_crawler run --source example --dry-run --offline    # không gọi API
python -m freight_crawler run --source example --dry-run              # API kiểm tra, không ghi
python -m freight_crawler run --source my_source                      # ghi thật
python -m freight_crawler run --all-enabled
python -m freight_crawler health --check-sources
```

GitHub: Actions → Crawl → Run workflow (`source`, `all_enabled`, `dry_run`).

## 8. Gọi API trực tiếp (gỡ lỗi)

```bash
curl -s "$FREIGHT_API_BASE_URL/api/internal/crawler/v1/health" -H "Authorization: Bearer $FREIGHT_API_KEY"
curl -s -X POST "$FREIGHT_API_BASE_URL/api/internal/crawler/v1/leads/import" \
  -H "Authorization: Bearer $FREIGHT_API_KEY" -H "Content-Type: application/json" \
  -d '{"schema_version":"1.0","source_id":"example","dry_run":true,"items":[{"external_id":"t1","content":"Synthetic test","source_url":"https://example.com/t1"}]}'
```

## 9. Tạo source adapter
[source-adapter-guide.md](source-adapter-guide.md) (15 bước). Ví dụ hoàn chỉnh: `src/freight_crawler/sources/example/adapter.py`, test: `tests/unit/test_core.py`, `tests/integration/test_engine.py`.

## 10. Nguồn cần nghiên cứu
[source-registry.md](source-registry.md) — P0 (Xetimhang, Tìm Hàng Nhanh, VTGO, XGo) đều đang chờ xin phép/API; trong lúc chờ, nghiên cứu `other_marketplaces` và nhóm website công khai (P2).

## 11. Task ưu tiên
[roadmap.md](roadmap.md) và GitHub Issues. Thứ tự gợi ý: (1) soạn thư xin API/thỏa thuận dữ liệu cho 4 sàn P0 (chủ repo tự gửi) → (2) tìm sàn khác và nguồn web công khai cho phép robot → (3) adapter đầu tiên cho nguồn được phép → (4) bộ câu phân loại.

## 12. Quy trình thêm nguồn
Nghiên cứu → xác minh quyền (ghi bằng chứng) → registry `RESEARCHING/ACCESS_VERIFIED` → adapter + test → dry-run → PR → chủ repo duyệt → chạy thật trên staging → `TESTING` → chạy thật production vài lần → `ACTIVE` + lịch.

## 13. Kiểm thử với dữ liệu thật được phép
- Chỉ nguồn đã `ACCESS_VERIFIED`. Chạy local hoặc Actions với `--dry-run` trước: API kiểm tra nhưng không ghi.
- Không lưu dữ liệu thật ra file trong repo; không dán dữ liệu thật vào issue/PR/log. Fixture = viết lại thành giả lập.
- Ghi thật lần đầu: staging nếu chủ repo cung cấp; production chỉ khi chủ repo đồng ý.

## 14. Bật lịch tự động
[deployment-guide.md](deployment-guide.md#bật-lịch-tự-động-chỉ-khi-có-nguồn-active).

## 15. Xử lý lỗi
[troubleshooting.md](troubleshooting.md). `blocked` = dừng, không lách. `retryable` hết lượt → lần sau tự đọc lại.

## 16. Rollback adapter
`enabled: false` (hoặc `PAUSED`) → merge `main` → lần chạy sau bỏ qua nguồn. Lỗi code: revert commit. Website giữ dữ liệu đã nhận; xóa trong trang quản trị nếu là rác.

## 17. Bảo trì
- Mỗi tuần: Health check xanh? `GET /sources` tỷ lệ thành công, 0 tin, blocked.
- Nguồn đổi giao diện: cập nhật selector + fixture giả lập + test.
- Cập nhật phụ thuộc theo quý (pin version, chạy test). Cập nhật action bằng SHA mới.
- Giữ repo có hoạt động (commit) để lịch không bị GitHub tắt.

## Prompt khởi động cho Antigravity

Dán vào ô chat của Agent Manager (workspace = thư mục repo):

```
Bạn tiếp quản repo freight-data-crawler. Đọc AGENTS.md và docs/HANDOVER.md trước, làm đúng mọi quy tắc trong đó.
Bối cảnh: 4 sàn P0 (Xetimhang, Tìm Hàng Nhanh, VTGO, XGo) chưa cho phép đọc tự động; chưa có adapter nguồn thật.
Việc 1: soạn thư (tiếng Việt, lịch sự, ngắn) xin API hoặc thỏa thuận dữ liệu cho từng sàn P0, lưu ở
docs/outreach/ để chủ repo tự gửi; không ghi tên/số điện thoại cá nhân, không mô tả mô hình kinh doanh nội bộ.
Việc 2: tìm thêm sàn vận tải và website công khai ở Việt Nam có tin "hàng tìm xe". Với mỗi nguồn: đọc robots.txt và
điều khoản, xác định có cần đăng nhập không, ước lượng lượng tin; ghi theo mẫu ở docs/source-registry.md và cập nhật
config/sources.yaml. Chỉ đọc trang công khai, tôn trọng robots.txt; không đăng nhập, không vượt CAPTCHA, không cào
Facebook/Zalo, không dùng proxy.
Việc 3: nếu có nguồn được phép (ACCESS_VERIFIED), viết adapter theo docs/source-adapter-guide.md, fixture giả lập, test.
Trước mỗi commit chạy workflow /kiem-tra. Làm trên nhánh mới, mở PR, không merge vào main. Không commit secret hay dữ
liệu thật. Việc nào phát sinh chi phí hoặc cần quyết định của chủ repo: dừng và hỏi.
```

## Prompt cũ cho Codex (tham khảo)


```
Bạn tiếp quản repo freight-data-crawler. Đọc AGENTS.md và docs/HANDOVER.md trước.
Nhiệm vụ đầu tiên: nghiên cứu quyền truy cập của các nguồn P0 trong docs/roadmap.md (Xetimhang, Tìm Hàng Nhanh,
VTGO, XGo, và tìm thêm sàn vận tải Việt Nam). Với mỗi nguồn: đọc điều khoản và robots.txt, tìm API/hợp tác dữ liệu
chính thức, ước lượng lượng tin "hàng tìm xe", ghi kết quả theo mẫu trong docs/source-registry.md và cập nhật
config/sources.yaml. Không viết adapter cho nguồn chưa xác minh quyền; không đăng nhập tự động, không vượt CAPTCHA,
không cào Facebook/Zalo. Sau đó đề xuất nguồn khả thi nhất và xây adapter theo docs/source-adapter-guide.md, kèm
fixture giả lập và test. Chạy ruff, scripts/check_public_repo.py, pytest trước mỗi PR. Không commit secret hay dữ
liệu thật. Mọi việc phát sinh chi phí: dừng và hỏi.
```
