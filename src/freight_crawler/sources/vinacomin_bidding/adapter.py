"""Source adapter for Vinacomin (TKV) public bidding / RFQ portal.

Official public JSON endpoint: GET https://vinacomin.vn/api/app/bid/page
Web detail URL: https://vinacomin.vn/vi/bidding/<bidInfoId>

Access verification (2026-12-08):
- Public enterprise procurement announcements; no login or CAPTCHA required.
- https://vinacomin.vn/robots.txt redirects to /vi/robots.txt (404 -> allowed per RFC 9309).
- All HTTP requests go through BaseAdapter.get() (robots.txt check, rate limit, block detection).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from freight_crawler.core.base_adapter import BaseAdapter
from freight_crawler.core.retry import RetryableError
from freight_crawler.models.crawl_result import AdapterPage, RawPost
from freight_crawler.models.freight_lead import LeadType
from freight_crawler.processors import normalizer as N

DEFAULT_API_BASE = "https://vinacomin.vn/api"
DEFAULT_WEB_BASE = "https://vinacomin.vn/vi/bidding"
DEFAULT_KEYWORDS = ("vận chuyển", "thuê xe", "vận tải")

# Notice types that are NOT active invitations (results, approvals, cancellations, asset sales).
_EXCLUDED_TYPES = (
    "ket qua",
    "quyet dinh",
    "huy",
    "chao ban",
    "thanh ly",
)

# Topics that mention transport words but are not road freight / cargo trucking hire.
_EXCLUDED_NAME_PHRASES = (
    "dua don",
    "cbcnv",
    "cong nhan",
    "xe ca",
    "hanh khach",
    "du lich",
    "bao hiem",
    "chat thai",
    "rac thai",
    "bun thai",
    "nuoc thai",
    "cung cap vat tu",
    "mua sam vat tu",
    "mua vat tu",
    "vat tu van tai",
    "vat tu phuc vu van tai",
    "vat tu phuc vu sua chua",
    "vat tu co dien",
    "phu tung",
    "phin loc",
    "sua chua",
    "den led",
    "thoat nuoc",
    "nhan cong boc xep",
    "toi van chuyen",
    "xi day",
    "thiet bi co dien van tai",
    "xe nang",
    "may xuc",
    "bang tai",
    "xe con",
    "4 cho",
    "7 cho",
    "16 cho",
    "29 cho",
    "45 cho",
    "duong thuy",
    "duong bien",
    "hang khong",
    "di lai",
)

# Positive freight / cargo transport hire signals.
_FREIGHT_SIGNALS = (
    "thue xe tai",
    "thue xe o to tai",
    "thue xe bon",
    "thue xe cau",
    "thue xe dau keo",
    "thue container",
    "thue phuong tien van chuyen",
    "thue dich vu van tai",
    "thue dich vu van chuyen",
    "thue van chuyen",
    "dich vu van chuyen",
    "dich vu van tai",
    "van tai hang hoa",
    "van chuyen hang",
    "van chuyen vat tu",
    "van chuyen san pham",
    "van chuyen than",
    "van chuyen quang",
    "van chuyen vlncn",
    "van chuyen axit",
    "van chuyen hoa chat",
    "van chuyen xi mang",
    "van chuyen bao bi",
    "van chuyen thiet bi",
    "boc xuc van chuyen",
)

_VEHICLE_TYPES = (
    ("xe bon", "Xe bồn"),
    ("xe cau", "Xe cẩu"),
    ("dau keo", "Đầu kéo"),
    ("container", "Container"),
    ("xe o to tai", "Xe tải"),
    ("xe tai", "Xe tải"),
)


def is_cargo_freight_notice(item: dict[str, Any]) -> bool:
    """Return True if a Vinacomin bidding item is an active cargo/freight transport invitation."""
    notice_type = N.norm(str(item.get("typeDictItem") or ""))
    if any(f" {bad} " in notice_type for bad in _EXCLUDED_TYPES):
        return False

    name = N.norm(str(item.get("name") or ""))
    if not name.strip():
        return False
    if any(f" {bad} " in name for bad in _EXCLUDED_NAME_PHRASES):
        return False
    return any(f" {sig} " in name for sig in _FREIGHT_SIGNALS)


def _detect_vehicle_type(text: str) -> str | None:
    t = N.norm(text)
    for needle, label in _VEHICLE_TYPES:
        if f" {needle} " in t:
            return label
    return None


class VinacominBiddingAdapter(BaseAdapter):
    """Adapter for public transport/freight bidding invitations on vinacomin.vn."""

    def _api_base(self) -> str:
        return str(self.config.options.get("api_base") or DEFAULT_API_BASE).rstrip("/")

    def _web_base(self) -> str:
        return str(self.config.options.get("web_base") or DEFAULT_WEB_BASE).rstrip("/")

    def _keywords(self) -> list[str]:
        raw = self.config.options.get("keywords")
        if isinstance(raw, list) and raw:
            return [str(k).strip() for k in raw if str(k).strip()]
        return list(DEFAULT_KEYWORDS)

    def _page_size(self) -> int:
        size = int(self.config.options.get("page_size") or 20)
        return max(1, min(size, 50))

    def validate_config(self) -> list[str]:
        problems: list[str] = []
        api_base = self._api_base()
        if not api_base.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            problems.append("options.api_base must use https")
        if not self._keywords():
            problems.append("options.keywords must not be empty")
        return problems

    async def health_check(self) -> bool:
        r = await self.get(
            f"{self._api_base()}/app/bid/page",
            params={"page": 0, "size": 1},
            headers={"language": "vi"},
        )
        if r.status_code != 200:
            return False
        try:
            body = r.json()
        except ValueError:
            return False
        return isinstance(body, dict) and isinstance(body.get("data"), dict)

    async def fetch_listings(self, cursor: str | None, checkpoint: dict[str, Any] | None) -> AdapterPage:
        page_no = int(cursor or "0")
        page_size = self._page_size()
        web_base = self._web_base()

        seen_ids: set[str] = set()
        matched_posts: list[RawPost] = []
        any_has_next = False
        all_raw_older_than_ck = True
        newest_ck = (checkpoint or {}).get("newest_posted_at")

        for kw in self._keywords():
            r = await self.get(
                f"{self._api_base()}/app/bid/page",
                params={"page": page_no, "size": page_size, "name": kw},
                headers={"language": "vi"},
            )
            if r.status_code != 200:
                raise RetryableError(f"source_http_{r.status_code}")
            try:
                data = r.json().get("data") or {}
            except (ValueError, AttributeError) as e:
                raise RetryableError("source_invalid_json") from e

            content = data.get("content") or []
            total_pages = int(data.get("totalPages") or 0)
            if page_no + 1 < total_pages and content:
                any_has_next = True

            for item in content:
                bid_id = str(item.get("bidInfoId") or "").strip()
                if not bid_id:
                    continue
                posted_at = N.parse_time(item.get("publishTime") or item.get("createTime"))
                if not newest_ck or not posted_at or posted_at.isoformat() > newest_ck:
                    all_raw_older_than_ck = False

                if bid_id in seen_ids:
                    continue
                if not is_cargo_freight_notice(item):
                    continue
                seen_ids.add(bid_id)
                matched_posts.append(
                    RawPost(
                        external_id=bid_id,
                        url=f"{web_base}/{bid_id}",
                        payload=item,
                        posted_at=posted_at,
                    )
                )

        matched_posts.sort(
            key=lambda p: (p.posted_at or datetime.min.replace(tzinfo=N.UTC), p.external_id),
            reverse=True,
        )
        next_cursor = str(page_no + 1) if (any_has_next and not (newest_ck and all_raw_older_than_ck)) else None
        return AdapterPage(posts=matched_posts, next_cursor=next_cursor)

    def parse(self, post: RawPost) -> dict[str, Any]:
        item = post.payload
        name = N.clean_text(item.get("name")) or ""
        enterprise = N.clean_text(item.get("enterpriseName"))
        notice_type = N.clean_text(item.get("typeDictItem"))
        category = N.clean_text(item.get("cateDictItem"))
        if category == "-":
            category = None

        title_parts = [p for p in (enterprise, name) if p]
        title = ": ".join(title_parts)[:300] or None

        lines: list[str] = []
        if enterprise:
            lines.append(f"Đơn vị mời thầu: {enterprise}")
        if notice_type:
            lines.append(f"Loại thông báo: {notice_type}")
        if category:
            lines.append(f"Phân loại gói: {category}")
        if name:
            lines.append(f"Nội dung gói thầu: {name}")

        files = item.get("filePaths") or []
        doc_lines: list[str] = []
        for f in files[:5]:
            if not isinstance(f, dict):
                continue
            fname = N.clean_text(f.get("name"))
            fpath = N.clean_text(f.get("path"))
            if fname and fpath:
                doc_lines.append(f"- {fname}: {fpath}")
            elif fpath:
                doc_lines.append(f"- {fpath}")
        if doc_lines:
            lines.append("Tài liệu đính kèm:\n" + "\n".join(doc_lines))

        content = N.clean_text("\n".join(lines), max_len=5000)

        origin, destination = N.extract_route(name)
        if not origin:
            provs = N.find_provinces(f"{enterprise or ''} {name}")
            if provs:
                origin = provs[0]

        expires_at = N.parse_time(item.get("endTime"))
        return {
            "lead_type": LeadType.TRANSPORT_TENDER,
            "confidence_score": 0.85,
            "title": title,
            "content": content,
            "group_name": enterprise,
            "origin_province": origin,
            "destination_province": destination,
            "vehicle_type": _detect_vehicle_type(name),
            "vehicle_capacity_tons": N.extract_vehicle_capacity_tons(name),
            "cargo_weight_kg": N.extract_cargo_weight_kg(name),
            "expires_at": expires_at,
        }
