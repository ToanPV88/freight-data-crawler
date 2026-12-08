"""Results passed between adapter, engine, API client and run report."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"  # some items rejected/retryable, the rest stored
    FAILED = "failed"
    BLOCKED = "blocked"  # CAPTCHA / access check / anti-bot: adapter stopped, nothing bypassed


@dataclass
class RawPost:
    """One post as fetched from the source, before parsing. Never persisted to Git, logs or artifacts."""

    external_id: str
    url: str
    payload: dict[str, Any]
    posted_at: datetime | None = None


@dataclass
class AdapterPage:
    posts: list[RawPost]
    next_cursor: str | None = None  # None = no more pages


@dataclass
class ImportOutcome:
    """Merged API responses for one run."""

    received: int = 0
    inserted: int = 0
    updated: int = 0
    duplicate: int = 0
    rejected: int = 0
    retryable: int = 0
    expired: int = 0
    filtered: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)  # codes only, no content

    def add(self, resp: dict[str, Any]) -> None:
        for k in ("received", "inserted", "updated", "duplicate", "rejected", "retryable", "expired", "filtered"):
            setattr(self, k, getattr(self, k) + int(resp.get(f"{k}_count", 0) or 0))
        self.errors.extend(resp.get("errors", [])[:50])


@dataclass
class RunReport:
    source_id: str
    run_id: str
    dry_run: bool
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None
    status: RunStatus = RunStatus.RUNNING
    fetched: int = 0
    parsed: int = 0
    valid: int = 0
    invalid: int = 0
    local_duplicates: int = 0
    sent: int = 0
    pages: int = 0
    outcome: ImportOutcome = field(default_factory=ImportOutcome)
    error_code: str | None = None
    error_message: str | None = None
    checkpoint_saved: bool = False

    @property
    def duration_ms(self) -> int:
        end = self.finished_at or datetime.now(UTC)
        return int((end - self.started_at).total_seconds() * 1000)

    def stats(self, interval_minutes: int | None = None) -> dict[str, int]:
        o = self.outcome
        s = {
            "fetched": self.fetched, "parsed": self.parsed, "valid": self.valid, "sent": self.sent,
            "inserted": o.inserted, "updated": o.updated, "duplicate": o.duplicate + self.local_duplicates,
            "expired": o.expired, "filtered": o.filtered, "rejected": o.rejected + self.invalid, "retryable": o.retryable,
            "errors": len(o.errors) + (1 if self.error_code else 0), "duration_ms": self.duration_ms,
        }
        if interval_minutes:
            s["expected_interval_minutes"] = interval_minutes
        return s
