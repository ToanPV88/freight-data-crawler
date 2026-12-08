"""Client for the website's crawler API (see docs/api-contract.md, docs/openapi.yaml).

- Auth: Authorization: Bearer <FREIGHT_API_KEY>. The key is never logged.
- Retries only temporary failures (timeouts, network, 429, 5xx) with exponential backoff.
- Sends at most `max_batch` items per request and returns per-item results so only failed items are re-sent.
- Never logs request/response bodies (they contain post content and contact data).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import httpx

from freight_crawler import SCHEMA_VERSION, __version__
from freight_crawler.core.logger import get_logger
from freight_crawler.core.retry import PermanentError, RetryableError, retry_async

API_PREFIX = "/api/internal/crawler/v1"
log = get_logger("api_client")


class ApiNotConfigured(Exception):
    pass


class FreightApiClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = 30.0,
        max_batch: int = 50,
        attempts: int = 4,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep=None,
    ):
        if not base_url or not api_key:
            raise ApiNotConfigured("FREIGHT_API_BASE_URL and FREIGHT_API_KEY are required")
        u = urlsplit(base_url)
        if u.scheme != "https" and u.hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("FREIGHT_API_BASE_URL must use https (http only for localhost)")
        self.base_url = base_url.rstrip("/")
        self.max_batch = min(max_batch, 100)
        self.attempts = attempts
        self._sleep = sleep
        self._http = httpx.AsyncClient(
            base_url=self.base_url + API_PREFIX,
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": f"freight-data-crawler/{__version__}"},
            timeout=httpx.Timeout(timeout, connect=10.0),
            transport=transport,
        )

    async def __aenter__(self) -> FreightApiClient:
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close()

    async def close(self) -> None:
        await self._http.aclose()

    # ---------- low level ----------
    async def _request(self, method: str, path: str, **kw) -> dict[str, Any]:
        async def once() -> dict[str, Any]:
            try:
                r = await self._http.request(method, path, **kw)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as e:
                raise RetryableError(f"network:{type(e).__name__}") from None
            if r.status_code == 429 or r.status_code >= 500:
                ra = r.headers.get("retry-after")
                raise RetryableError(f"http_{r.status_code}", float(ra) if ra and ra.isdigit() else None)
            try:
                data = r.json()
            except ValueError:
                data = {}
            if r.status_code >= 400:
                raise PermanentError(f"http_{r.status_code}:{data.get('error', 'error')}")
            return data

        kwargs = {"attempts": self.attempts, "on_retry": self._on_retry}
        if self._sleep:
            kwargs["sleep"] = self._sleep
        return await retry_async(once, **kwargs)

    @staticmethod
    def _on_retry(attempt: int, err: BaseException, delay: float) -> None:
        log.warning("api_retry", fields={"attempt": attempt, "reason": str(err), "delay_s": round(delay, 2)})

    # ---------- endpoints ----------
    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/health")

    async def sources(self) -> dict[str, Any]:
        return await self._request("GET", "/sources")

    async def import_batch(
        self, source_id: str, run_id: str, items: list[dict[str, Any]], *, dry_run: bool = False,
        max_age_hours: int | None = None, test: bool = False,
    ) -> dict[str, Any]:
        if len(items) > self.max_batch:
            raise ValueError("batch too large; use import_items")
        body: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "source_id": source_id, "run_id": run_id,
                                "dry_run": dry_run, "items": items}
        if max_age_hours:
            body["max_age_hours"] = max_age_hours
        if test:
            body["test"] = True
        return await self._request("POST", "/leads/import", json=body)

    async def import_items(self, source_id: str, run_id: str, items: list[dict[str, Any]], **kw) -> list[dict[str, Any]]:
        """Split into batches; returns one response per batch. A batch that keeps failing raises RetryableError."""
        out = []
        for i in range(0, len(items), self.max_batch):
            out.append(await self.import_batch(source_id, run_id, items[i : i + self.max_batch], **kw))
        return out

    async def report_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/runs", json=payload)

    async def get_checkpoint(self, source_id: str) -> dict[str, Any]:
        return await self._request("GET", "/checkpoints", params={"source_id": source_id})

    async def save_checkpoint(self, source_id: str, checkpoint: dict[str, Any], expected_version: int, run_id: str):
        from freight_crawler.core.checkpoint import CheckpointConflict

        try:
            return await self._request("POST", "/checkpoints", json={
                "source_id": source_id, "checkpoint": checkpoint, "expected_version": expected_version, "run_id": run_id,
            })
        except PermanentError as e:
            if "http_409" in str(e):
                raise CheckpointConflict(str(e)) from None
            raise
