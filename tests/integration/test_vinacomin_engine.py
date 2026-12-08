"""Integration tests for VinacominBiddingAdapter running through CrawlerEngine and FakeApi."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from importlib import resources

import httpx
import respx
from tests.conftest import no_sleep, run

from freight_crawler.core.checkpoint import ApiCheckpointStore
from freight_crawler.core.crawler_engine import CrawlerEngine, EngineOptions
from freight_crawler.core.source_registry import SourceRegistry
from freight_crawler.models.crawl_result import RunStatus
from freight_crawler.models.source import SourceConfig


def _fresh_fixture() -> dict:
    text = (
        resources.files("freight_crawler.sources.vinacomin_bidding")
        .joinpath("fixtures/sample_pages.json")
        .read_text("utf-8")
    )
    data = json.loads(text)
    now_vn = datetime.now(UTC) + timedelta(hours=7)
    for idx, item in enumerate(data["data"]["content"]):
        item["publishTime"] = (now_vn - timedelta(hours=idx + 1)).strftime("%Y-%m-%d %H:%M:%S")
        if item.get("endTime"):
            item["endTime"] = (now_vn + timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
    return data


def _source_cfg() -> SourceConfig:
    return SourceConfig(
        source_id="vinacomin_bidding",
        source_name="Vinacomin Test",
        source_url="https://vinacomin.example.test/vi/bidding",
        category="tender",
        integration_method="api",
        access_permission="ALLOWED",
        implementation_status="TESTING",
        enabled=True,
        adapter="freight_crawler.sources.vinacomin_bidding.adapter:VinacominBiddingAdapter",
        max_age_hours=720,
        max_pages=2,
        rate_limit_per_minute=120,
        options={
            "api_base": "https://vinacomin.example.test/api",
            "web_base": "https://vinacomin.example.test/vi/bidding",
            "keywords": ["vận chuyển", "thuê xe"],
            "page_size": 20,
        },
    )


@respx.mock
def test_engine_runs_vinacomin_and_dedupes_across_keywords_and_reruns(make_client, fake_api):
    payload = _fresh_fixture()
    respx.get("https://vinacomin.example.test/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://vinacomin.example.test/api/app/bid/page").mock(return_value=httpx.Response(200, json=payload))

    reg = SourceRegistry([_source_cfg()])
    api = make_client()
    eng = CrawlerEngine(reg, api, ApiCheckpointStore(api), options=EngineOptions(), sleep=no_sleep)

    [r1] = run(eng.run(["vinacomin_bidding"]))
    assert r1.status == RunStatus.SUCCESS
    assert r1.fetched == 2
    assert r1.outcome.inserted == 2
    assert r1.checkpoint_saved is True
    assert set(fake_api.posts) == {("vinacomin_bidding", "900101"), ("vinacomin_bidding", "900102")}
    assert fake_api.posts[("vinacomin_bidding", "900101")]["lead_type"] == "TRANSPORT_TENDER"

    # Re-run uses saved checkpoint and inserts nothing new
    [r2] = run(eng.run(["vinacomin_bidding"]))
    assert r2.status == RunStatus.SUCCESS
    assert r2.sent == 0
    assert len(fake_api.posts) == 2
