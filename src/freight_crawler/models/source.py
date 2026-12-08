"""Source registry entry (config/sources.yaml)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SourceStatus(StrEnum):
    NOT_RESEARCHED = "NOT_RESEARCHED"
    RESEARCHING = "RESEARCHING"
    ACCESS_VERIFIED = "ACCESS_VERIFIED"
    IMPLEMENTING = "IMPLEMENTING"
    TESTING = "TESTING"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    BLOCKED = "BLOCKED"
    NOT_PERMITTED = "NOT_PERMITTED"
    DEPRECATED = "DEPRECATED"


# A source may only run (even in dry-run) in these states.
RUNNABLE = {SourceStatus.ACCESS_VERIFIED, SourceStatus.IMPLEMENTING, SourceStatus.TESTING, SourceStatus.ACTIVE}
# Only these may run on a schedule and send data to the production API.
SCHEDULABLE = {SourceStatus.ACTIVE}
FREQUENCIES = {"manual": None, "5m": 5, "10m": 10, "15m": 15, "30m": 30, "60m": 60, "daily": 1440}


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,39}$")
    source_name: str
    source_url: str | None = None
    category: str  # marketplace | social | website | tender | other | test
    integration_method: str  # html | api | rss | email | webhook | manual | fixture | none
    authentication_required: bool = False
    access_permission: str = "UNKNOWN"  # UNKNOWN | ALLOWED | ALLOWED_WITH_LIMITS | NOT_ALLOWED
    terms_of_use: str | None = None
    estimated_volume: str | None = None
    update_frequency: str | None = None
    data_quality: str | None = None
    cost: str = "0"
    priority: str = "P3"
    implementation_status: SourceStatus = SourceStatus.NOT_RESEARCHED
    verification_status: str = "UNVERIFIED"
    last_success_at: str | None = None  # live values are served by the API (GET /sources); kept null in Git
    last_error_at: str | None = None
    notes: str | None = None

    # runtime
    enabled: bool = False
    adapter: str | None = None  # "package.module:ClassName"
    schedule: str = "manual"
    test_only: bool = False  # synthetic data: never notified, refused by the production API
    max_age_hours: int = Field(default=168, ge=1, le=2160)
    concurrency: int = Field(default=1, ge=1, le=4)
    rate_limit_per_minute: int = Field(default=20, ge=1, le=120)
    timeout_seconds: int = Field(default=600, ge=10, le=3300)
    max_pages: int = Field(default=5, ge=1, le=200)
    options: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _consistent(self) -> SourceConfig:
        if self.schedule not in FREQUENCIES:
            raise ValueError(f"schedule must be one of {sorted(FREQUENCIES)}")
        if self.enabled and not self.adapter:
            raise ValueError("enabled source needs an adapter")
        if self.enabled and self.implementation_status not in RUNNABLE:
            raise ValueError(f"source in status {self.implementation_status} cannot be enabled")
        if self.schedule != "manual" and self.implementation_status not in SCHEDULABLE:
            raise ValueError("only ACTIVE sources may have an automatic schedule")
        if self.enabled and self.access_permission in ("UNKNOWN", "NOT_ALLOWED") and not self.test_only:
            raise ValueError("enabled real source needs a verified access_permission")
        return self

    @property
    def interval_minutes(self) -> int | None:
        return FREQUENCIES[self.schedule]
