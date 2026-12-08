"""Business validation before sending. Pydantic checks types; this checks freshness and usefulness."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from freight_crawler.models.freight_lead import FreightLead


@dataclass
class Verdict:
    ok: bool
    code: str | None = None  # expired | too_old | future_post | no_text


def check(lead: FreightLead, max_age_hours: int, now: datetime | None = None) -> Verdict:
    now = now or datetime.now(UTC)
    if lead.expires_at and lead.expires_at < now:
        return Verdict(False, "expired")
    if lead.posted_at:
        if lead.posted_at > now + timedelta(hours=1):
            return Verdict(False, "future_post")  # wrong timezone/parse: do not pretend it is fresh
        if now - lead.posted_at > timedelta(hours=max_age_hours):
            return Verdict(False, "too_old")
    if not (lead.title or lead.content):
        return Verdict(False, "no_text")
    return Verdict(True)
