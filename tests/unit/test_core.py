import json
import logging

import httpx
import pytest
import respx
from tests.conftest import example_config, no_sleep, run

from freight_crawler.core.base_adapter import AccessBlocked
from freight_crawler.core.logger import JsonFormatter, redact
from freight_crawler.core.retry import PermanentError, RetryableError, retry_async
from freight_crawler.sources.example.adapter import ExampleAdapter


def test_retry_backoff_then_success_and_permanent_not_retried():
    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RetryableError("tmp")
        return "ok"

    assert run(retry_async(flaky, attempts=4, sleep=no_sleep)) == "ok"
    calls["n"] = 0

    async def bad():
        calls["n"] += 1
        raise PermanentError("no")

    with pytest.raises(PermanentError):
        run(retry_async(bad, attempts=4, sleep=no_sleep))
    assert calls["n"] == 1


def test_log_redaction():
    s = redact("Authorization: Bearer abc.def-123 phone 0912 345 678 api_key=xyz token: 'tt'")
    assert "abc.def" not in s and "0912" not in s and "xyz" not in s and "tt'" not in s
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "call 0912345678", None, None)
    rec.fields = {"note": "+84912345678"}
    out = json.loads(JsonFormatter().format(rec))
    assert "0912345678" not in json.dumps(out) and "912345678" not in out["note"]


def _http_adapter():
    return ExampleAdapter(example_config(options={"base_url": "https://src.example.test"}),
                          http=httpx.AsyncClient())


@respx.mock
def test_adapter_stops_on_captcha_forbidden_and_robots():
    respx.get("https://src.example.test/robots.txt").mock(return_value=httpx.Response(200, text="User-agent: *\nAllow: /\n"))
    respx.get("https://src.example.test/page/1.json").mock(
        return_value=httpx.Response(200, text="<html><div class='g-recaptcha'></div></html>", headers={"content-type": "text/html"}))
    with pytest.raises(AccessBlocked) as e:
        run(_http_adapter().fetch_listings(None, None))
    assert e.value.code == "captcha"

    respx.get("https://src.example.test/page/1.json").mock(return_value=httpx.Response(403))
    with pytest.raises(AccessBlocked) as e:
        run(_http_adapter().fetch_listings(None, None))
    assert e.value.code == "forbidden"


@respx.mock
def test_adapter_respects_robots_txt():
    respx.get("https://src.example.test/robots.txt").mock(return_value=httpx.Response(200, text="User-agent: *\nDisallow: /\n"))
    page = respx.get("https://src.example.test/page/1.json")
    with pytest.raises(AccessBlocked) as e:
        run(_http_adapter().fetch_listings(None, None))
    assert e.value.code == "robots_disallowed"
    assert not page.called


def test_example_parse_maps_fields_without_guessing():
    a = ExampleAdapter(example_config())
    page = run(a.fetch_listings(None, None))
    first = a.parse(page.posts[0])
    assert first["origin_province"] == "Bắc Ninh" and first["destination_province"] == "Đà Nẵng"
    assert first["vehicle_capacity_tons"] == 8 and first["cargo_weight_kg"] == 6000
    assert first["contact_phone"] is None
    assert page.posts[0].posted_at is not None and page.next_cursor == "2"
