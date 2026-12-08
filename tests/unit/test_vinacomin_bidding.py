"""Unit tests for VinacominBiddingAdapter using synthetic fixtures only."""

from __future__ import annotations

import json
from importlib import resources

import httpx
import pytest
import respx
from tests.conftest import run

from freight_crawler.core.base_adapter import AccessBlocked
from freight_crawler.models.freight_lead import LeadType
from freight_crawler.models.source import SourceConfig
from freight_crawler.sources.vinacomin_bidding.adapter import (
    VinacominBiddingAdapter,
    is_cargo_freight_notice,
)


def _cfg(**over) -> SourceConfig:
    base = dict(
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
            "keywords": ["vận chuyển"],
            "page_size": 20,
        },
    )
    base.update(over)
    return SourceConfig(**base)


def _fixture_json() -> dict:
    text = (
        resources.files("freight_crawler.sources.vinacomin_bidding")
        .joinpath("fixtures/sample_pages.json")
        .read_text("utf-8")
    )
    return json.loads(text)


def test_filter_accepts_freight_and_rejects_noise():
    items = _fixture_json()["data"]["content"]
    kept = [it["bidInfoId"] for it in items if is_cargo_freight_notice(it)]
    # 900101 (truck hire) & 900102 (freight service) kept;
    # 900103 (result), 900104 (passenger bus), 900105 (spare parts), 900106 (waste) excluded.
    assert kept == ["900101", "900102"]


def test_validate_config_rejects_insecure_api_base():
    adapter = VinacominBiddingAdapter(_cfg(options={"api_base": "http://insecure.example.test/api"}))
    assert adapter.validate_config()


@respx.mock
def test_fetch_and_parse_synthetic_page():
    payload = _fixture_json()
    respx.get("https://vinacomin.example.test/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://vinacomin.example.test/api/app/bid/page").mock(return_value=httpx.Response(200, json=payload))

    async def go():
        adapter = VinacominBiddingAdapter(_cfg())
        await adapter.initialize()
        try:
            assert await adapter.health_check() is True
            page = await adapter.fetch_listings(None, None)
            leads = [adapter.to_lead(p, adapter.parse(p)) for p in page.posts]
            return page, leads
        finally:
            await adapter.close()

    page, leads = run(go())
    assert page.next_cursor is None
    assert [ld.external_id for ld in leads] == ["900101", "900102"]

    first = leads[0]
    assert first.lead_type == LeadType.TRANSPORT_TENDER
    assert str(first.source_url) == "https://vinacomin.example.test/vi/bidding/900101"
    # Old province alias Thái Bình -> Hưng Yên, destination Hải Phòng
    assert first.origin_province == "Hưng Yên"
    assert first.destination_province == "Hải Phòng"
    assert first.vehicle_type == "Xe tải"
    assert first.vehicle_capacity_tons == 8.0
    assert first.posted_at is not None and first.posted_at.tzinfo is not None
    assert first.expires_at is not None and first.expires_at.tzinfo is not None
    assert "HSMCG-van-chuyen-mau.pdf" in (first.content or "")

    second = leads[1]
    # Old province alias Đắk Nông -> Lâm Đồng
    assert second.origin_province == "Lâm Đồng"
    assert second.destination_province is None
    assert second.vehicle_capacity_tons is None


@respx.mock
def test_captcha_or_forbidden_raises_access_blocked():
    respx.get("https://vinacomin.example.test/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://vinacomin.example.test/api/app/bid/page").mock(
        return_value=httpx.Response(200, text="<html>g-recaptcha verify you are human</html>", headers={"content-type": "text/html"})
    )

    async def go():
        adapter = VinacominBiddingAdapter(_cfg())
        await adapter.initialize()
        try:
            await adapter.fetch_listings(None, None)
        finally:
            await adapter.close()

    with pytest.raises(AccessBlocked) as exc:
        run(go())
    assert exc.value.code == "captcha"
