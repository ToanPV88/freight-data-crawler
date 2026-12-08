"""Decides which ACTIVE sources are due on a given tick of the 5-minute GitHub Actions cron.

GitHub schedules can be delayed or skipped under load, so this is best-effort, not realtime. A source is due when the
tick falls in the first 5 minutes of its interval (aligned to UTC midnight). Daily sources run at options.daily_at_utc
(default 00 = 07:00 Vietnam time).
"""

from __future__ import annotations

from datetime import UTC, datetime

from freight_crawler.models.source import SCHEDULABLE, SourceConfig

TICK_MINUTES = 5


def is_due(cfg: SourceConfig, now: datetime | None = None) -> bool:
    if not cfg.enabled or cfg.implementation_status not in SCHEDULABLE or cfg.test_only:
        return False
    interval = cfg.interval_minutes
    if not interval:
        return False
    now = (now or datetime.now(UTC)).astimezone(UTC)
    minute_of_day = now.hour * 60 + now.minute
    if interval == 1440:
        at = int(cfg.options.get("daily_at_utc", 0)) * 60
        return at <= minute_of_day < at + TICK_MINUTES
    return minute_of_day % interval < TICK_MINUTES


def due_sources(sources: list[SourceConfig], now: datetime | None = None) -> list[str]:
    return [s.source_id for s in sources if is_due(s, now)]
