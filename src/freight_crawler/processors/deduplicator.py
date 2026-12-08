"""In-run deduplication (cheap, avoids sending the same post twice in one run).
The website is the final authority for deduplication across runs and sources; do NOT keep a seen-list in Git."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from freight_crawler.models.freight_lead import FreightLead
from freight_crawler.processors.normalizer import norm

_TRACKING = re.compile(r"^(utm_|fbclid|gclid|ref|__)")


def canonical_url(url: str) -> str:
    p = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not _TRACKING.match(k)]
    return urlunsplit((p.scheme, p.netloc.lower(), p.path, urlencode(q), ""))


def fingerprint(lead: FreightLead) -> str:
    text = norm(re.sub(r"https?://\S+", " ", lead.content or lead.title or "")).strip()[:400]
    route = norm(f"{lead.origin_province or ''} {lead.destination_province or ''}").strip()
    return hashlib.sha256(f"{route}|{text}".encode()).hexdigest()[:32]


class Deduplicator:
    def __init__(self) -> None:
        self._ids: set[str] = set()
        self._urls: set[str] = set()
        self._fps: set[str] = set()

    def seen(self, lead: FreightLead) -> bool:
        url = canonical_url(str(lead.source_url))
        fp = lead.fingerprint or fingerprint(lead)
        if lead.external_id in self._ids or url in self._urls or fp in self._fps:
            return True
        self._ids.add(lead.external_id)
        self._urls.add(url)
        self._fps.add(fp)
        return False
