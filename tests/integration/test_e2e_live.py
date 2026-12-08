"""End-to-end against a real website API (local `wrangler dev` or staging). Skipped unless configured:

    E2E_API_BASE_URL=http://127.0.0.1:8787 E2E_API_KEY=... pytest tests/integration/test_e2e_live.py

Uses only the synthetic `example` source, which the API never notifies and production refuses (except dry-run).
Each run uses fresh external ids so it can be repeated against the same database.
"""

import os
import uuid

import pytest
from tests.conftest import run

from freight_crawler.clients.freight_api_client import FreightApiClient
from freight_crawler.core.retry import PermanentError

BASE, KEY = os.environ.get("E2E_API_BASE_URL"), os.environ.get("E2E_API_KEY")
pytestmark = pytest.mark.skipif(not (BASE and KEY), reason="E2E_API_BASE_URL / E2E_API_KEY not set")


def _item(ext, **kw):
    return {"external_id": ext, "lead_type": "CARGO_REQUEST", "title": f"Synthetic: cần xe 8 tấn Bắc Ninh đi Đà Nẵng {ext}",
            "content": f"Synthetic E2E test {ext}: cần xe tải 8 tấn chở máy móc từ Bắc Ninh đi Đà Nẵng",
            "origin_province": "Bắc Ninh", "destination_province": "Đà Nẵng", "source_url": f"https://example.com/e2e/{ext}", **kw}


def test_live_contract():
    tag = uuid.uuid4().hex[:8]

    async def go():
        async with FreightApiClient(BASE, KEY) as c:
            h = await c.health()
            assert h["ok"] and h["api_version"] == "1.0"
            # single + batch + duplicates + partial failure
            r1 = await c.import_batch("example", f"e2e-{tag}", [_item(f"{tag}-1")], test=True)
            assert r1["inserted_count"] == 1
            items = [_item(f"{tag}-1"), _item(f"{tag}-2"), {"lead_type": "CARGO_REQUEST", "content": "no id",
                                                            "source_url": "https://example.com/x"},
                     _item(f"{tag}-3", lead_type="ADVERTISEMENT", title="Nhận vận chuyển giá rẻ", content="Nhận vận chuyển giá rẻ uy tín")]
            r2 = await c.import_batch("example", f"e2e-{tag}", items, test=True)
            assert (r2["inserted_count"], r2["duplicate_count"], r2["rejected_count"], r2["filtered_count"]) == (1, 1, 1, 1)
            r3 = await c.import_batch("example", f"e2e-{tag}", [_item(f"{tag}-1", content="Synthetic edited content")], test=True)
            assert r3["updated_count"] == 1
            # checkpoint round trip + conflict
            ck = await c.get_checkpoint("example-e2e")
            v = await c.save_checkpoint("example-e2e", {"tag": tag}, ck["version"], f"e2e-{tag}")
            assert v["version"] == ck["version"] + 1
            await c.report_run({"source_id": "example", "run_id": f"e2e-{tag}", "status": "success", "stats": {"fetched": 4}})
            assert any(s["source_id"] == "example" for s in (await c.sources())["sources"])
        async with FreightApiClient(BASE, "wrong-key-wrong-key-wrong-key") as bad:
            with pytest.raises(PermanentError, match="401"):
                await bad.health()

    run(go())
