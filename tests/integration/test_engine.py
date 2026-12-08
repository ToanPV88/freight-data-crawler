"""Engine + example adapter + API client against an in-memory API with the same contract."""

import asyncio

import httpx
import pytest
import respx
from tests.conftest import example_config, no_sleep, run

from freight_crawler.core.base_adapter import AccessBlocked
from freight_crawler.core.checkpoint import ApiCheckpointStore
from freight_crawler.core.crawler_engine import CrawlerEngine, EngineOptions
from freight_crawler.core.source_registry import SourceRegistry
from freight_crawler.models.crawl_result import RunStatus
from freight_crawler.sources.example.adapter import ExampleAdapter


def engine(make_client, registry, **opts):
    api = make_client()
    return CrawlerEngine(registry, api, ApiCheckpointStore(api), options=EngineOptions(**opts), sleep=no_sleep)


def test_full_run_imports_classifies_and_saves_checkpoint(make_client, fake_api, registry):
    [r] = run(engine(make_client, registry).run(["example"]))
    assert r.status == RunStatus.SUCCESS
    assert r.fetched == 8 and r.local_duplicates == 1 and r.outcome.expired == 1
    sent = {ext: it for (_, ext), it in fake_api.posts.items()}
    assert set(sent) == {"ex-001", "ex-002", "ex-004", "ex-006"}  # ad + small talk filtered by API, repost deduped
    assert sent["ex-001"]["lead_type"] == "CARGO_REQUEST" and "URGENT" in sent["ex-001"]["flags"]
    assert sent["ex-002"]["lead_type"] == "VEHICLE_AVAILABLE"
    assert sent["ex-004"]["lead_type"] == "TRANSPORT_TENDER"
    assert sent["ex-001"]["vehicle_capacity_tons"] == 8 and sent["ex-001"]["cargo_weight_kg"] == 6000
    assert r.outcome.filtered == 2
    assert fake_api.checkpoints["example"][0] == 1 and r.checkpoint_saved
    statuses = [fake_api.runs[r.run_id]["status"]]
    assert statuses == ["success"] and fake_api.runs[r.run_id]["stats"]["inserted"] == 4


def test_rerun_is_incremental_and_creates_nothing_new(make_client, fake_api, registry):
    run(engine(make_client, registry).run(["example"]))
    before = dict(fake_api.posts)
    [r2] = run(engine(make_client, registry).run(["example"]))
    assert r2.status == RunStatus.SUCCESS
    assert r2.sent == 0 and fake_api.posts == before  # checkpoint stopped at already-seen posts


def test_retry_import_resends_only_failed_items(make_client, fake_api, registry):
    fake_api.retryable_ids = {"ex-006"}
    [r] = run(engine(make_client, registry).run(["example"]))
    assert r.status == RunStatus.SUCCESS and ("example", "ex-006") in fake_api.posts
    bodies = [c for c in fake_api.calls if c[1] == "/leads/import"]
    assert len(bodies) == 3  # page 1, page 2, then only the retryable item


def test_retry_exhausted_keeps_checkpoint_for_recovery(make_client, fake_api, registry):
    class Always(set):
        def discard(self, _x):  # keep failing
            pass
    fake_api.retryable_ids = Always({"ex-006"})
    [r] = run(engine(make_client, registry, item_retry_rounds=1).run(["example"]))
    assert r.status == RunStatus.PARTIAL and r.outcome.retryable == 1
    assert "example" not in fake_api.checkpoints  # not advanced -> next run re-reads
    fake_api.retryable_ids = set()
    [r2] = run(engine(make_client, registry).run(["example"]))
    assert r2.status == RunStatus.SUCCESS and ("example", "ex-006") in fake_api.posts
    assert r2.outcome.inserted == 1 and r2.outcome.duplicate >= 3  # the rest dedupes server-side


def test_interrupted_run_does_not_advance_checkpoint(make_client, fake_api, registry):
    e = engine(make_client, registry)
    orig = ExampleAdapter.fetch_listings

    async def stop_after_first(self, cursor, ck):
        page = await orig(self, cursor, ck)
        e.request_stop()
        return page

    ExampleAdapter.fetch_listings = stop_after_first
    try:
        [r] = run(e.run(["example"]))
    finally:
        ExampleAdapter.fetch_listings = orig
    assert r.status == RunStatus.PARTIAL and r.error_code == "interrupted"
    assert "example" not in fake_api.checkpoints
    [r2] = run(engine(make_client, registry).run(["example"]))
    assert ("example", "ex-006") in fake_api.posts and r2.checkpoint_saved


def test_concurrent_runs_one_checkpoint_wins(make_client, fake_api, registry):
    async def both():
        return await asyncio.gather(engine(make_client, registry).run(["example"]), engine(make_client, registry).run(["example"]))
    a, b = run(both())
    assert fake_api.checkpoints["example"][0] == 1  # exactly one save succeeded
    assert sorted([a[0].error_code or "", b[0].error_code or ""]) == ["", "checkpoint_conflict"]
    assert len(fake_api.posts) == 4  # no duplicates created


def test_api_down_fails_source_but_reports(make_client, fake_api, registry):
    fake_api.fail_next = [503] * 50
    [r] = run(engine(make_client, registry).run(["example"]))
    assert r.status == RunStatus.FAILED and r.error_code.startswith("http_503")


def test_dry_run_writes_nothing(make_client, fake_api, registry):
    [r] = run(engine(make_client, registry, dry_run=True).run(["example"]))
    assert r.status == RunStatus.SUCCESS and r.outcome.inserted == 4
    assert fake_api.posts == {} and fake_api.checkpoints == {} and fake_api.runs == {}


def test_one_blocked_source_does_not_stop_others(make_client, fake_api):
    class Blocked(ExampleAdapter):
        async def fetch_listings(self, cursor, ck):
            raise AccessBlocked("captcha", "test")

    import freight_crawler.sources.example.adapter as mod
    mod.BlockedForTest = Blocked
    reg = SourceRegistry([
        example_config(),
        example_config(source_id="example-blocked", adapter="freight_crawler.sources.example.adapter:BlockedForTest"),
    ])
    reports = run(engine(make_client, reg).run(["example-blocked", "example"]))
    by = {r.source_id: r for r in reports}
    assert by["example-blocked"].status == RunStatus.BLOCKED and by["example-blocked"].error_code == "captcha"
    assert by["example"].status == RunStatus.SUCCESS
    assert fake_api.runs[by["example-blocked"].run_id]["status"] == "blocked"


def test_source_timeout(make_client, fake_api):
    class Slow(ExampleAdapter):
        async def fetch_listings(self, cursor, ck):
            await asyncio.sleep(5)

    import freight_crawler.sources.example.adapter as mod
    mod.SlowForTest = Slow
    cfg = example_config(adapter="freight_crawler.sources.example.adapter:SlowForTest", timeout_seconds=10)
    cfg = cfg.model_copy(update={"timeout_seconds": 0.2})
    [r] = run(engine(make_client, SourceRegistry([cfg])).run(["example"]))
    assert r.status == RunStatus.FAILED and r.error_code == "timeout"


@respx.mock
def test_http_mode_through_rate_limit_and_robots(make_client, fake_api):
    import json
    from importlib import resources
    pages = json.loads(resources.files("freight_crawler.sources.example").joinpath("fixtures/pages.json").read_text("utf-8"))["pages"]
    respx.get("https://src.example.test/robots.txt").mock(return_value=httpx.Response(404))
    for i, p in enumerate(pages, 1):
        respx.get(f"https://src.example.test/page/{i}.json").mock(return_value=httpx.Response(200, json=p))
    reg = SourceRegistry([example_config(options={"base_url": "https://src.example.test"})])
    [r] = run(engine(make_client, reg).run(["example"]))
    assert r.status == RunStatus.SUCCESS and len(fake_api.posts) == 4


@pytest.mark.parametrize("bad", ["not-a-source"])
def test_unknown_source(make_client, registry, bad):
    from freight_crawler.core.source_registry import RegistryError
    with pytest.raises(RegistryError):
        registry.get(bad)
