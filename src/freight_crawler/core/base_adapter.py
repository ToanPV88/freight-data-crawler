"""Source adapter interface. One adapter per source; the engine never needs to change when a source is added.

Lifecycle (called by CrawlerEngine):
    initialize() -> validate_config() -> health_check() -> authenticate()
    loop pages: fetch_listings(cursor, checkpoint) -> [is_seen? stop] -> fetch_details(post) -> parse(post) -> to_lead()
    next_checkpoint(old, posts) -> close()

Access rules (mandatory, see AGENTS.md):
- Only implement sources whose registry entry has a verified access_permission.
- If the source shows a CAPTCHA, login wall, access check or anti-bot response: raise AccessBlocked. Never try to bypass it
  (no proxy rotation, no CAPTCHA solving, no fake browser fingerprints, no account automation).
- Respect robots.txt (use self.ensure_allowed(url)) and the configured rate limit (self.get() does both).
"""

from __future__ import annotations

import abc
from datetime import datetime
from typing import Any
from urllib import robotparser
from urllib.parse import urlsplit

import httpx

from freight_crawler import __version__
from freight_crawler.core.logger import get_logger
from freight_crawler.core.retry import RateLimiter, RetryableError
from freight_crawler.models.crawl_result import AdapterPage, RawPost
from freight_crawler.models.freight_lead import FreightLead
from freight_crawler.models.source import SourceConfig

USER_AGENT = f"freight-data-crawler/{__version__} (+https://github.com/toanpv88/freight-data-crawler)"
_BLOCK_MARKERS = ("captcha", "g-recaptcha", "hcaptcha", "cf-challenge", "challenge-platform", "verify you are human",
                  "xác minh bạn không phải", "access denied", "unusual traffic")


class AccessBlocked(Exception):
    """Source requires login/verification or blocks automated access. The adapter must stop and report."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code  # captcha | login_required | forbidden | robots_disallowed | rate_limited_by_source


class AdapterConfigError(Exception):
    pass


class BaseAdapter(abc.ABC):
    def __init__(self, config: SourceConfig, http: httpx.AsyncClient | None = None):
        self.config = config
        self.log = get_logger(f"source.{config.source_id}")
        self._http = http
        self._own_http = http is None
        self.limiter = RateLimiter(config.rate_limit_per_minute)
        self._robots: dict[str, robotparser.RobotFileParser] = {}

    # ---------- lifecycle ----------
    async def initialize(self) -> None:
        if self._http is None:
            self._http = httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=30.0, follow_redirects=True)

    def validate_config(self) -> list[str]:
        """Return a list of problems (empty = OK). Override to check adapter-specific options."""
        return []

    async def health_check(self) -> bool:
        """Cheap check that the source answers. Default: True."""
        return True

    async def authenticate(self) -> None:
        """Only for sources that officially provide credentials for automated access (API keys, OAuth apps).
        Never automate a personal account login."""
        if self.config.authentication_required:
            raise AccessBlocked("login_required", "authentication not implemented/permitted for this source")

    async def close(self) -> None:
        if self._own_http and self._http is not None:
            await self._http.aclose()

    # ---------- to implement ----------
    @abc.abstractmethod
    async def fetch_listings(self, cursor: str | None, checkpoint: dict[str, Any] | None) -> AdapterPage:
        """Return one page of posts, newest first, and the cursor of the next page (None = last page)."""

    async def fetch_details(self, post: RawPost) -> RawPost:
        """Fetch the detail page if the listing is not enough. Default: listing is enough."""
        return post

    @abc.abstractmethod
    def parse(self, post: RawPost) -> dict[str, Any]:
        """Map raw payload to FreightLead fields (dict). Unknown values: leave out or None. Never guess."""

    # ---------- defaults (override if the source needs it) ----------
    def to_lead(self, post: RawPost, fields: dict[str, Any]) -> FreightLead:
        base = {"source_id": self.config.source_id, "source_name": self.config.source_name,
                "source_type": self.config.category, "external_id": post.external_id, "source_url": post.url,
                "posted_at": post.posted_at}
        return FreightLead(**{**base, **fields})

    def is_seen(self, post: RawPost, checkpoint: dict[str, Any] | None) -> bool:
        """Incremental crawling: True when the post is not newer than the checkpoint."""
        if not checkpoint:
            return False
        if post.external_id in set(checkpoint.get("recent_ids", [])):
            return True
        newest = checkpoint.get("newest_posted_at")
        return bool(newest and post.posted_at and post.posted_at.isoformat() <= newest)

    def next_checkpoint(self, old: dict[str, Any] | None, posts: list[RawPost]) -> dict[str, Any] | None:
        """Checkpoint after a COMPLETE run: newest posted_at + last 200 ids (for sources without reliable dates)."""
        if not posts:
            return old
        dates = [p.posted_at for p in posts if isinstance(p.posted_at, datetime)]
        newest = max([d.isoformat() for d in dates] + ([old["newest_posted_at"]] if old and old.get("newest_posted_at") else []),
                     default=None)
        ids = [p.external_id for p in posts] + list((old or {}).get("recent_ids", []))
        return {"newest_posted_at": newest, "recent_ids": list(dict.fromkeys(ids))[:200]}

    # ---------- HTTP helpers for real adapters ----------
    async def ensure_allowed(self, url: str) -> None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        rp = self._robots.get(origin)
        if rp is None:
            rp = robotparser.RobotFileParser()
            try:
                r = await self._http.get(origin + "/robots.txt")
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
                if r.status_code in (401, 403):
                    rp.disallow_all = True
            except httpx.HTTPError:
                rp.parse([])
            self._robots[origin] = rp
        if not rp.can_fetch(USER_AGENT, url):
            raise AccessBlocked("robots_disallowed", origin)

    async def get(self, url: str, **kw) -> httpx.Response:
        """Rate-limited, robots-checked GET that raises AccessBlocked on CAPTCHA / login / anti-bot responses."""
        await self.ensure_allowed(url)
        await self.limiter.wait()
        try:
            r = await self._http.get(url, **kw)
        except (httpx.TimeoutException, httpx.NetworkError) as e:
            raise RetryableError(f"source_network:{type(e).__name__}") from None
        self.check_block(r)
        if r.status_code >= 500:
            raise RetryableError(f"source_http_{r.status_code}")
        return r

    @staticmethod
    def check_block(r: httpx.Response) -> None:
        if r.status_code in (401, 407):
            raise AccessBlocked("login_required", f"http_{r.status_code}")
        if r.status_code == 403:
            raise AccessBlocked("forbidden", "http_403")
        if r.status_code == 429:
            raise AccessBlocked("rate_limited_by_source", "http_429")
        if "text" in r.headers.get("content-type", "") or "json" in r.headers.get("content-type", ""):
            head = r.text[:20000].lower()
            if any(m in head for m in _BLOCK_MARKERS):
                raise AccessBlocked("captcha", "challenge page detected")
            if "login" in str(r.url).lower() and r.url.path != urlsplit(str(r.request.url)).path:
                raise AccessBlocked("login_required", "redirected to login")
