from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from freight_crawler.clients.freight_api_client import FreightApiClient
from freight_crawler.core.source_registry import SourceRegistry
from freight_crawler.models.source import SourceConfig

FIXTURES = Path(__file__).parent / "fixtures"
KEY = "test-key-not-a-real-secret-000000"


async def no_sleep(_s: float) -> None:
    return None


class FakeApi:
    """In-memory stand-in for the website crawler API (same contract, simplified). Synthetic data only."""

    def __init__(self) -> None:
        self.posts: dict[tuple[str, str], dict] = {}
        self.checkpoints: dict[str, tuple[int, dict]] = {}
        self.runs: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.fail_next: list[int] = []  # HTTP statuses to return for the next N requests
        self.retryable_ids: set[str] = set()  # items reported as retryable (once)
        self.timeout_next = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/internal/crawler/v1")
        self.calls.append((request.method, path))
        if request.headers.get("authorization") != f"Bearer {KEY}":
            return httpx.Response(401, json={"error": "unauthorized"})
        if self.timeout_next:
            self.timeout_next -= 1
            raise httpx.ReadTimeout("timeout", request=request)
        if self.fail_next:
            return httpx.Response(self.fail_next.pop(0), json={"error": "server_error"})
        body = json.loads(request.content) if request.content else {}
        if path == "/health":
            return httpx.Response(200, json={"ok": True, "api_version": "1.0"})
        if path == "/leads/import":
            return httpx.Response(200, json=self._import(body))
        if path == "/runs":
            self.runs[body["run_id"]] = body
            return httpx.Response(201, json={"ok": True})
        if path == "/checkpoints" and request.method == "GET":
            sid = request.url.params["source_id"]
            v, d = self.checkpoints.get(sid, (0, None))
            return httpx.Response(200, json={"source_id": sid, "version": v, "checkpoint": d})
        if path == "/checkpoints":
            v, _ = self.checkpoints.get(body["source_id"], (0, None))
            if body.get("expected_version") is not None and body["expected_version"] != v:
                return httpx.Response(409, json={"error": "checkpoint_version_conflict", "current_version": v})
            self.checkpoints[body["source_id"]] = (v + 1, body["checkpoint"])
            return httpx.Response(200, json={"version": v + 1})
        return httpx.Response(404, json={"error": "not_found"})

    def _import(self, body: dict) -> dict:
        results = []
        for i, it in enumerate(body["items"]):
            ext = it.get("external_id")
            if not ext:
                results.append({"index": i, "external_id": None, "status": "rejected", "code": "missing_external_id"})
                continue
            if ext in self.retryable_ids:
                self.retryable_ids.discard(ext)
                results.append({"index": i, "external_id": ext, "status": "retryable", "code": "storage_error", "retryable": True})
                continue
            if it.get("lead_type") in ("ADVERTISEMENT", "IRRELEVANT"):
                results.append({"index": i, "external_id": ext, "status": "filtered"})
                continue
            key = (body["source_id"], ext)
            if body.get("dry_run"):
                results.append({"index": i, "external_id": ext, "status": "duplicate" if key in self.posts else "inserted"})
            elif key in self.posts:
                st = "updated" if self.posts[key].get("content") != it.get("content") else "duplicate"
                self.posts[key] = it
                results.append({"index": i, "external_id": ext, "status": st})
            else:
                self.posts[key] = it
                results.append({"index": i, "external_id": ext, "status": "inserted"})
        c = lambda s: sum(1 for r in results if r["status"] == s)  # noqa: E731
        return {"received_count": len(results), "inserted_count": c("inserted"), "updated_count": c("updated"),
                "duplicate_count": c("duplicate"), "rejected_count": c("rejected"), "retryable_count": c("retryable"),
                "filtered_count": c("filtered"), "expired_count": 0, "results": results,
                "errors": [{"index": r["index"], "code": r.get("code"), "retryable": r["status"] == "retryable"}
                           for r in results if r["status"] in ("rejected", "retryable")]}


@pytest.fixture
def fake_api():
    return FakeApi()


@pytest.fixture
def make_client(fake_api):
    def _make(key: str = KEY, **kw) -> FreightApiClient:
        return FreightApiClient("https://api.example.test", key, transport=httpx.MockTransport(fake_api.handler),
                                sleep=no_sleep, **kw)
    return _make


def example_config(**over) -> SourceConfig:
    base = dict(source_id="example", source_name="Example", category="test", integration_method="fixture",
                access_permission="ALLOWED", implementation_status="TESTING", enabled=True, test_only=True,
                adapter="freight_crawler.sources.example.adapter:ExampleAdapter", max_pages=5, timeout_seconds=60,
                rate_limit_per_minute=120)
    base.update(over)
    return SourceConfig(**base)


@pytest.fixture
def registry():
    return SourceRegistry([example_config()])


def run(coro):
    return asyncio.run(coro)
