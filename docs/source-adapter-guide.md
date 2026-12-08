# Hướng dẫn tạo Source Adapter

Mẫu đầy đủ: `src/freight_crawler/sources/example/adapter.py` + `tests/integration/test_engine.py`.

## 1. Nghiên cứu nguồn
Ghi vào `docs/source-registry.md`: nguồn là gì, ai đăng (chủ hàng hay nhà xe), có tin "hàng tìm xe" thật không, cách truy cập (web công khai, RSS, API chính thức, app). Lấy 20–50 tin mẫu **bằng tay** để đánh giá; không lưu chúng vào repo.

## 2. Xác minh quyền truy cập
- Đọc điều khoản sử dụng và `robots.txt` (ghi link + ngày kiểm tra).
- Có API/RSS chính thức thì ưu tiên. Cần đăng nhập/tài khoản → chỉ làm nếu nguồn cấp quyền cho ứng dụng (API key/OAuth app), không dùng tài khoản cá nhân.
- CAPTCHA, chặn bot, nhóm kín, robots cấm → `NOT_PERMITTED`/`BLOCKED`. Dừng. Có thể đề xuất chủ repo xin phép bằng văn bản.
- Kết quả: `access_permission` = `ALLOWED` / `ALLOWED_WITH_LIMITS` (ghi giới hạn) / `NOT_ALLOWED`.

## 3. Đánh giá số lượng tin
Số tin/ngày, tỷ lệ `CARGO_REQUEST` thật, tỷ lệ quảng cáo. Ghi `estimated_volume`, `data_quality`.

## 4. Đánh giá độ mới
Tin có thời điểm đăng không? Dạng gì ("5 phút trước", ngày giờ)? Tin sống bao lâu? → chọn `max_age_hours` và `schedule` (thưa nhất mà vẫn kịp; tôn trọng giới hạn của nguồn).

## 5. Tạo source configuration
Thêm vào `config/sources.yaml`:

```yaml
  - source_id: my_source            # a-z0-9_- , cố định mãi mãi (khóa chống trùng)
    source_name: My Source
    source_url: https://…
    category: marketplace           # marketplace | social | website | tender | other
    integration_method: html        # html | api | rss | …
    access_permission: ALLOWED
    terms_of_use: "robots.txt cho phép /posts (kiểm tra 2027-01-05); điều khoản mục 4 …"
    priority: P0
    implementation_status: IMPLEMENTING
    verification_status: VERIFIED_2027-01-05
    enabled: true
    adapter: freight_crawler.sources.my_source.adapter:MySourceAdapter
    schedule: manual                # chỉ đổi khi ACTIVE
    max_age_hours: 48
    max_pages: 3
    rate_limit_per_minute: 10
    concurrency: 1
    timeout_seconds: 300
    options: {}                     # URL/khóa riêng tư → file overlay ngoài Git
```

## 6. Tạo adapter

```python
class MySourceAdapter(BaseAdapter):
    def validate_config(self) -> list[str]:
        return [] if self.config.source_url else ["source_url required"]

    async def fetch_listings(self, cursor, checkpoint) -> AdapterPage:
        r = await self.get(f"{self.config.source_url}/posts?page={cursor or 1}")   # robots + rate limit + chặn
        soup = BeautifulSoup(r.text, "html.parser")
        posts = [RawPost(external_id=…, url=…, payload={…}, posted_at=normalizer.parse_time(…)) for … in …]
        return AdapterPage(posts, next_cursor=str(int(cursor or 1) + 1) if has_next else None)

    def parse(self, post: RawPost) -> dict:
        text = normalizer.clean_text(post.payload["text"])
        o, d = normalizer.extract_route(text or "")
        return {"title": …, "content": text, "origin_province": normalizer.province(post.payload.get("from")) or o, …}
```

- `external_id`: mã ổn định của bài ở nguồn (không dùng số thứ tự trang).
- `url`: link tới **bài** (không phải trang danh sách) để nhân viên mở kiểm tra.
- Trả `posts` mới nhất trước. Mặc định `is_seen()`/`next_checkpoint()` dùng `posted_at` + `external_id`; ghi đè nếu nguồn có con trỏ tốt hơn.
- Gặp trang đăng nhập/CAPTCHA/403/429: `self.get()` tự ném `AccessBlocked`. Không bắt và bỏ qua lỗi này.

## 7. Parse dữ liệu
BeautifulSoup cho HTML, `json` cho API. Chọn selector ổn định (id/data-attribute), có test cho trường hợp thiếu phần tử.

## 8. Map sang unified data model
Chỉ điền trường nguồn ghi rõ. `None` khi không chắc. `lead_type` có thể để `UNKNOWN` cho classifier quyết định, hoặc đặt nếu nguồn có chuyên mục rõ (ví dụ mục "Hàng tìm xe"). Không suy SĐT, giá, địa chỉ, khối lượng.

## 9. Viết unit test
`tests/unit/test_<source>.py`: parse từ fixture **giả lập** (`sources/<id>/fixtures/*.json|html`, viết tay, mô phỏng cấu trúc, không copy nội dung thật), trường thiếu, tỉnh tên cũ, phát hiện chặn (respx trả trang CAPTCHA).

## 10. Chạy dry-run
`python -m freight_crawler run --source my_source --dry-run --offline` (local), rồi Actions → Crawl với `dry_run = true` (API kiểm tra, không ghi).

## 11. Integration test
Theo mẫu `tests/integration/test_engine.py`: engine + adapter (respx giả lập nguồn) + `FakeApi`. Kiểm tra chạy lại không tạo trùng, checkpoint, retry.

## 12. Kiểm tra chất lượng dữ liệu
Từ báo cáo dry-run: tỷ lệ hợp lệ, `filtered` (quảng cáo), `expired`, phân bố `lead_type`. Mục tiêu: phần lớn tin gửi đi là `CARGO_REQUEST` thật. Chỉnh classifier/parse nếu nhiều rác.

## 13. Gửi dữ liệu về API
Chủ repo duyệt → chạy thật (không dry-run) trên staging nếu có, rồi production, chạy tay vài lần, xem trang quản trị.

## 14. Cấu hình GitHub Actions
Đổi `implementation_status: ACTIVE`, `schedule: 30m` (ví dụ). Bật khối `schedule:` trong `.github/workflows/crawl.yml` (một lần cho cả repo). Cần Playwright → `options.browser: true` (workflow tự cài chỉ khi cần).

## 15. Cập nhật Source Registry
`config/sources.yaml` + `docs/source-registry.md` (ngày, bằng chứng quyền, số liệu dry-run), `docs/roadmap.md`.
