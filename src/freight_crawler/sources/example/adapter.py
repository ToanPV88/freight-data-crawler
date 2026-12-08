"""Example adapter: the reference implementation for every new source. Uses SYNTHETIC data only.

Modes:
- fixture (default): reads sources/example/fixtures/pages.json from the package.
- http: if options.base_url is set, GETs {base_url}/page/{n}.json through BaseAdapter.get() (robots.txt + rate limit +
  CAPTCHA/login detection). Used by integration tests with a mocked server.

Never report a real source as integrated based on this adapter's results.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from importlib import resources
from typing import Any

from freight_crawler.core.base_adapter import BaseAdapter
from freight_crawler.models.crawl_result import AdapterPage, RawPost
from freight_crawler.processors import normalizer as N


class ExampleAdapter(BaseAdapter):
    def validate_config(self) -> list[str]:
        problems = []
        if not self.config.test_only:
            problems.append("example source must be test_only")
        base = self.config.options.get("base_url")
        if base and not str(base).startswith(("https://", "http://localhost", "http://127.0.0.1")):
            problems.append("options.base_url must be https")
        return problems

    async def fetch_listings(self, cursor: str | None, checkpoint: dict[str, Any] | None) -> AdapterPage:
        page_no = int(cursor or "1")
        base = self.config.options.get("base_url")
        if base:
            r = await self.get(f"{base.rstrip('/')}/page/{page_no}.json")
            page = r.json()
        else:
            data = json.loads(resources.files("freight_crawler.sources.example").joinpath("fixtures/pages.json").read_text("utf-8"))
            page = data["pages"][page_no - 1]
        now = datetime.now(UTC)
        posts = [
            RawPost(external_id=p["id"], url=f"https://example.com/freight/{p['id']}", payload=p,
                    posted_at=N.parse_time(p.get("posted"), now=now))
            for p in page["posts"]
        ]
        return AdapterPage(posts=posts, next_cursor=page.get("next"))

    def parse(self, post: RawPost) -> dict[str, Any]:
        p = post.payload
        text = N.clean_text(p.get("text"))
        origin, destination = N.extract_route(text or "")
        phones = N.extract_phones(text or "")
        return {
            "title": (text or "").split(". ")[0][:300] or None,
            "content": text,
            "group_name": p.get("group"),
            "origin_province": origin,
            "destination_province": destination,
            "vehicle_capacity_tons": N.extract_vehicle_capacity_tons(text or ""),
            "cargo_weight_kg": N.extract_cargo_weight_kg(text or ""),
            # only a phone explicitly written in the post, and only if the source allows processing contact data
            "contact_phone": phones[0] if phones and self.config.options.get("collect_contact") else None,
            "contact_channel": "post" if phones and self.config.options.get("collect_contact") else None,
        }
