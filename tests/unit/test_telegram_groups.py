"""Unit and engine tests for official TelegramGroupsAdapter using synthetic fixtures."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from importlib import resources

import httpx
import pytest
import respx
from tests.conftest import no_sleep, run

from freight_crawler.core.base_adapter import AccessBlocked
from freight_crawler.core.checkpoint import ApiCheckpointStore
from freight_crawler.core.crawler_engine import CrawlerEngine, EngineOptions
from freight_crawler.core.source_registry import SourceRegistry
from freight_crawler.models.crawl_result import RunStatus
from freight_crawler.models.source import SourceConfig
from freight_crawler.sources.telegram_groups.adapter import TelegramGroupsAdapter


def _cfg(**over) -> SourceConfig:
    base = dict(
        source_id="telegram_groups",
        source_name="Telegram Test",
        source_url="https://core.telegram.org/bots/api",
        category="social",
        integration_method="api",
        authentication_required=True,
        access_permission="ALLOWED_WITH_LIMITS",
        implementation_status="IMPLEMENTING",
        enabled=True,
        adapter="freight_crawler.sources.telegram_groups.adapter:TelegramGroupsAdapter",
        max_age_hours=48,
        max_pages=2,
        rate_limit_per_minute=120,
        options={
            "api_base": "https://tg.example.test",
            "token_env": "TEST_TG_BOT_TOKEN",
            "allowed_chat_ids": [-1001234567890],
            "collect_contact": False,
        },
    )
    base.update(over)
    return SourceConfig(**base)


def _fresh_updates() -> dict:
    text = (
        resources.files("freight_crawler.sources.telegram_groups")
        .joinpath("fixtures/sample_updates.json")
        .read_text("utf-8")
    )
    data = json.loads(text)
    now_ts = int(datetime.now(UTC).timestamp()) - 300
    for idx, upd in enumerate(data["result"]):
        upd["message"]["date"] = now_ts + idx * 60
    return data


def test_missing_token_raises_access_blocked(monkeypatch):
    monkeypatch.delenv("TEST_TG_BOT_TOKEN", raising=False)

    async def go():
        adapter = TelegramGroupsAdapter(_cfg())
        await adapter.initialize()
        try:
            await adapter.authenticate()
        finally:
            await adapter.close()

    with pytest.raises(AccessBlocked) as exc:
        run(go())
    assert exc.value.code == "login_required"


@respx.mock
def test_telegram_adapter_filters_chats_classifies_and_advances_offset(monkeypatch, make_client, fake_api):
    monkeypatch.setenv("TEST_TG_BOT_TOKEN", "dummy-synthetic-token-for-test")
    updates = _fresh_updates()
    respx.post("https://tg.example.test/botdummy-synthetic-token-for-test/getMe").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"id": 42, "is_bot": True}})
    )
    route = respx.post("https://tg.example.test/botdummy-synthetic-token-for-test/getUpdates").mock(
        return_value=httpx.Response(200, json=updates)
    )

    reg = SourceRegistry([_cfg()])
    api = make_client()
    eng = CrawlerEngine(reg, api, ApiCheckpointStore(api), options=EngineOptions(), sleep=no_sleep)
    [report] = run(eng.run(["telegram_groups"]))

    assert report.status == RunStatus.SUCCESS
    # Chat -1009999999999 excluded; 2 messages fetched from allowed chat, 1 CARGO_REQUEST inserted, 1 AD filtered
    assert report.fetched == 2
    assert report.outcome.inserted == 1
    assert report.outcome.filtered == 1
    assert report.checkpoint_saved is True
    assert fake_api.checkpoints["telegram_groups"][1]["next_update_id"] == 500004

    lead = fake_api.posts[("telegram_groups", "tg--1001234567890-101")]
    assert lead["lead_type"] == "CARGO_REQUEST"
    assert lead["origin_province"] == "Bắc Ninh"
    assert lead["destination_province"] == "Đà Nẵng"
    assert lead["vehicle_capacity_tons"] == 8.0
    assert lead["cargo_weight_kg"] == 6000.0
    assert "URGENT" in lead["flags"]
    assert "contact_phone" not in lead
    assert route.called
