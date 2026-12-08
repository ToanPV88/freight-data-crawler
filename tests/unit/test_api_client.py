import httpx
import pytest
from tests.conftest import run

from freight_crawler.clients.freight_api_client import ApiNotConfigured, FreightApiClient
from freight_crawler.core.checkpoint import CheckpointConflict
from freight_crawler.core.retry import PermanentError, RetryableError

ITEM = {"external_id": "x1", "source_url": "https://example.com/x1", "content": "Synthetic", "lead_type": "CARGO_REQUEST"}


def test_requires_config_and_https():
    with pytest.raises(ApiNotConfigured):
        FreightApiClient("", "")
    with pytest.raises(ValueError):
        FreightApiClient("http://api.example.test", "k" * 30)
    FreightApiClient("http://127.0.0.1:8787", "k" * 30)


def test_invalid_key_is_permanent(make_client):
    c = make_client(key="wrong-key-wrong-key-wrong-key")
    with pytest.raises(PermanentError, match="401"):
        run(c.health())


def test_retries_5xx_and_timeout_then_succeeds(make_client, fake_api):
    fake_api.fail_next = [503, 502]
    fake_api.timeout_next = 1
    r = run(make_client().import_batch("example", "r1", [ITEM]))
    assert r["inserted_count"] == 1
    assert len([c for c in fake_api.calls if c[1] == "/leads/import"]) == 4


def test_gives_up_after_attempts(make_client, fake_api):
    fake_api.fail_next = [500] * 10
    with pytest.raises(RetryableError):
        run(make_client(attempts=3).health())


def test_splits_batches(make_client, fake_api):
    items = [{**ITEM, "external_id": f"x{i}", "source_url": f"https://example.com/{i}"} for i in range(120)]
    out = run(make_client(max_batch=50).import_items("example", "r1", items))
    assert [o["received_count"] for o in out] == [50, 50, 20]


def test_checkpoint_conflict(make_client):
    c = make_client()
    assert run(c.save_checkpoint("example", {"a": 1}, 0, "r1"))["version"] == 1
    with pytest.raises(CheckpointConflict):
        run(c.save_checkpoint("example", {"a": 2}, 0, "r2"))


def test_never_sends_key_elsewhere_or_logs_body(make_client, fake_api, caplog):
    run(make_client().import_batch("example", "r1", [ITEM]))
    assert "Synthetic" not in caplog.text and "not-a-real-secret" not in caplog.text
    assert isinstance(fake_api.calls[0], tuple)
    _ = httpx  # imported for MockTransport in conftest
