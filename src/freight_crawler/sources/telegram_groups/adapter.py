"""Source adapter for authorized Telegram groups/channels via the official Telegram Bot API.

Method:
- Uses official Telegram Bot API (`getMe`, `getUpdates`) with a bot explicitly added to a group/channel
  by its administrator (privacy mode configured according to group rules).
- Does NOT automate personal Telegram accounts (no MTProto/userbot).
- Bot token is read from an environment variable (default `TELEGRAM_CRAWLER_BOT_TOKEN`), never committed.
- Allowed chat IDs belong in a private overlay file (`CRAWLER_SOURCES_OVERLAY`), never in this public repo.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any

import httpx

from freight_crawler.core.base_adapter import AccessBlocked, BaseAdapter
from freight_crawler.core.retry import RetryableError
from freight_crawler.models.crawl_result import AdapterPage, RawPost
from freight_crawler.processors import normalizer as N

DEFAULT_API_BASE = "https://api.telegram.org"
DEFAULT_TOKEN_ENV = "TELEGRAM_CRAWLER_BOT_TOKEN"  # noqa: S105 - env var name, not a secret


def _message_url(chat: dict[str, Any], message_id: int) -> str:
    username = str(chat.get("username") or "").strip().lstrip("@")
    if username:
        return f"https://t.me/{username}/{message_id}"
    chat_id = str(chat.get("id") or "")
    if chat_id.startswith("-100") and len(chat_id) > 4:
        return f"https://t.me/c/{chat_id[4:]}/{message_id}"
    return f"https://telegram.org/#msg-{chat_id}-{message_id}"


class TelegramGroupsAdapter(BaseAdapter):
    """Incremental reader for authorized Telegram groups/channels using Bot API getUpdates."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._token: str = ""
        self._max_update_id: int | None = None

    def _api_base(self) -> str:
        return str(self.config.options.get("api_base") or DEFAULT_API_BASE).rstrip("/")

    def _token_env(self) -> str:
        return str(self.config.options.get("token_env") or DEFAULT_TOKEN_ENV)

    def _allowed_chats(self) -> set[str]:
        raw = self.config.options.get("allowed_chat_ids") or []
        return {str(c).strip() for c in raw if str(c).strip()}

    def validate_config(self) -> list[str]:
        problems: list[str] = []
        base = self._api_base()
        if not base.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            problems.append("options.api_base must use https")
        if not self._token_env():
            problems.append("options.token_env must not be empty")
        return problems

    async def authenticate(self) -> None:
        token = os.environ.get(self._token_env(), "").strip()
        if not token:
            raise AccessBlocked("login_required", f"missing env {self._token_env()}")
        self._token = token

    async def _bot_post(self, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Call official Telegram Bot API without leaking the bot token in errors."""
        if not self._token:
            await self.authenticate()
        await self.limiter.wait()
        url = f"{self._api_base()}/bot{self._token}/{method}"
        try:
            r = await self._http.post(url, json=payload or {})
        except (httpx.TimeoutException, httpx.NetworkError) as e:
            raise RetryableError(f"telegram_network:{type(e).__name__}") from None
        if r.status_code == 401:
            raise AccessBlocked("login_required", "telegram_bot_unauthorized")
        if r.status_code == 403:
            raise AccessBlocked("forbidden", "telegram_bot_forbidden")
        if r.status_code == 429:
            raise AccessBlocked("rate_limited_by_source", "telegram_http_429")
        if r.status_code >= 500:
            raise RetryableError(f"telegram_http_{r.status_code}")
        try:
            body = r.json()
        except ValueError as e:
            raise RetryableError("telegram_invalid_json") from e
        if not isinstance(body, dict) or not body.get("ok"):
            code = body.get("error_code") if isinstance(body, dict) else r.status_code
            if code in (401, 403):
                raise AccessBlocked("login_required", f"telegram_api_{code}")
            raise RetryableError(f"telegram_api_error_{code}")
        return body

    async def health_check(self) -> bool:
        # Engine calls health_check() before authenticate(), so ensure token exists first.
        await self.authenticate()
        body = await self._bot_post("getMe")
        return bool((body.get("result") or {}).get("id"))

    async def fetch_listings(self, cursor: str | None, checkpoint: dict[str, Any] | None) -> AdapterPage:
        offset = int(cursor) if cursor is not None else (checkpoint or {}).get("next_update_id")
        limit = max(1, min(int(self.config.options.get("limit") or 100), 100))
        req: dict[str, Any] = {
            "limit": limit,
            "timeout": 0,
            "allowed_updates": ["message", "channel_post"],
        }
        if offset is not None:
            req["offset"] = int(offset)

        body = await self._bot_post("getUpdates", req)
        updates = body.get("result") or []
        allowed = self._allowed_chats()
        posts: list[RawPost] = []
        batch_max_uid: int | None = None

        for upd in updates:
            uid = upd.get("update_id")
            if isinstance(uid, int):
                batch_max_uid = uid if batch_max_uid is None else max(batch_max_uid, uid)
                self._max_update_id = uid if self._max_update_id is None else max(self._max_update_id, uid)

            msg = upd.get("message") or upd.get("channel_post")
            if not isinstance(msg, dict):
                continue
            chat = msg.get("chat") or {}
            chat_id = str(chat.get("id") or "")
            if not chat_id or (allowed and chat_id not in allowed):
                continue
            text = N.clean_text(msg.get("text") or msg.get("caption"))
            if not text:
                continue

            msg_id = int(msg.get("message_id") or 0)
            if not msg_id:
                continue
            ts = msg.get("date")
            posted_at = datetime.fromtimestamp(int(ts), tz=UTC) if isinstance(ts, (int, float)) else None
            posts.append(
                RawPost(
                    external_id=f"tg-{chat_id}-{msg_id}",
                    url=_message_url(chat, msg_id),
                    payload={"update_id": uid, "chat": chat, "message": msg, "text": text},
                    posted_at=posted_at,
                )
            )

        posts.sort(key=lambda p: p.posted_at or datetime.min.replace(tzinfo=UTC), reverse=True)
        next_cursor = str(batch_max_uid + 1) if (len(updates) >= limit and batch_max_uid is not None) else None
        return AdapterPage(posts=posts, next_cursor=next_cursor)

    def next_checkpoint(self, old: dict[str, Any] | None, posts: list[RawPost]) -> dict[str, Any] | None:
        base = super().next_checkpoint(old, posts) or dict(old or {})
        if self._max_update_id is not None:
            prev = (old or {}).get("next_update_id")
            nxt = self._max_update_id + 1
            base["next_update_id"] = max(int(prev), nxt) if prev is not None else nxt
        return base or None

    def parse(self, post: RawPost) -> dict[str, Any]:
        p = post.payload
        chat = p.get("chat") or {}
        msg = p.get("message") or {}
        text = N.clean_text(p.get("text")) or ""

        origin, destination = N.extract_route(text)
        collect_contact = bool(self.config.options.get("collect_contact"))
        phones = N.extract_phones(text) if collect_contact else []

        sender = msg.get("from") or {}
        sender_name = " ".join(x for x in (sender.get("first_name"), sender.get("last_name")) if x).strip() or None
        sender_user = str(sender.get("username") or "").strip().lstrip("@")

        group_username = str(chat.get("username") or "").strip().lstrip("@")
        group_url = f"https://t.me/{group_username}" if group_username else None

        return {
            "title": text.splitlines()[0][:300] or None,
            "content": text,
            "group_name": N.clean_text(chat.get("title") or chat.get("username"), max_len=200),
            "group_url": group_url,
            "origin_province": origin,
            "destination_province": destination,
            "vehicle_capacity_tons": N.extract_vehicle_capacity_tons(text),
            "cargo_weight_kg": N.extract_cargo_weight_kg(text),
            "contact_name": sender_name if collect_contact else None,
            "contact_phone": phones[0] if phones else None,
            "contact_channel": "telegram" if (collect_contact and (phones or sender_user)) else None,
            "contact_url": f"https://t.me/{sender_user}" if (collect_contact and sender_user) else None,
        }
