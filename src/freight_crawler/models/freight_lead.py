"""Unified data model (schema_version 1.0). Every source adapter maps its posts to FreightLead.

Rules (enforced here and in the API):
- Unknown values are None. Never guess phone numbers, prices, addresses or weights.
- cargo_weight_kg (weight of the goods) is NOT vehicle_capacity_tons (size of the truck asked for / offered).
- posted_at (when the author posted) is NOT crawled_at (when we saw it). Datetimes are timezone-aware, sent as UTC ISO 8601.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from freight_crawler import SCHEMA_VERSION


class LeadType(StrEnum):
    CARGO_REQUEST = "CARGO_REQUEST"  # shipper looking for a truck (P0)
    VEHICLE_AVAILABLE = "VEHICLE_AVAILABLE"  # truck looking for cargo (P1)
    TRANSPORT_TENDER = "TRANSPORT_TENDER"  # tender / request for quotation (P2)
    ADVERTISEMENT = "ADVERTISEMENT"  # service advertisement, never notified
    IRRELEVANT = "IRRELEVANT"
    UNKNOWN = "UNKNOWN"


class Flag(StrEnum):
    FULL_TRUCK_LOAD = "FULL_TRUCK_LOAD"
    PARTIAL_LOAD = "PARTIAL_LOAD"
    RETURN_TRIP = "RETURN_TRIP"
    URGENT = "URGENT"
    SUSPICIOUS = "SUSPICIOUS"


PRIORITY = {LeadType.CARGO_REQUEST: "P0", LeadType.VEHICLE_AVAILABLE: "P1", LeadType.TRANSPORT_TENDER: "P2"}


class FreightLead(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, use_enum_values=False)

    schema_version: str = SCHEMA_VERSION

    # 7.1 source
    source_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,39}$")
    source_name: str | None = Field(default=None, max_length=120)
    source_type: str | None = Field(default=None, max_length=40)
    external_id: str = Field(min_length=1, max_length=200)
    source_url: HttpUrl
    group_name: str | None = Field(default=None, max_length=200)
    group_url: HttpUrl | None = None

    # 7.2 freight need
    lead_type: LeadType = LeadType.UNKNOWN
    flags: list[Flag] = Field(default_factory=list)
    title: str | None = Field(default=None, max_length=300)
    content: str | None = Field(default=None, max_length=5000)
    origin_province: str | None = Field(default=None, max_length=80)
    origin_district: str | None = Field(default=None, max_length=80)
    origin_address: str | None = Field(default=None, max_length=300)
    destination_province: str | None = Field(default=None, max_length=80)
    destination_district: str | None = Field(default=None, max_length=80)
    destination_address: str | None = Field(default=None, max_length=300)
    cargo_type: str | None = Field(default=None, max_length=120)
    cargo_weight_kg: float | None = Field(default=None, ge=0, le=1_000_000)
    cargo_volume_m3: float | None = Field(default=None, ge=0, le=10_000)
    vehicle_type: str | None = Field(default=None, max_length=80)
    vehicle_capacity_tons: float | None = Field(default=None, ge=0, le=200)
    vehicle_quantity: int | None = Field(default=None, ge=0, le=1000)
    transport_date: str | None = Field(default=None, max_length=40, description="As written or ISO date; never invented")
    pickup_time: str | None = Field(default=None, max_length=40)
    expected_price: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    distance_km: float | None = Field(default=None, ge=0, le=5000)
    urgency: str | None = Field(default=None, max_length=20)

    # 7.3 contact (internal only, never published; only when the source allows it)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = Field(default=None, max_length=40)
    contact_channel: str | None = Field(default=None, max_length=40)
    contact_url: HttpUrl | None = None

    # 7.4 management
    posted_at: datetime | None = None
    crawled_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    updated_at: datetime | None = None
    expires_at: datetime | None = None
    fingerprint: str | None = Field(default=None, max_length=64)
    status: str | None = Field(default=None, max_length=20)
    confidence_score: float | None = Field(default=None, ge=0, le=1)

    @field_validator("posted_at", "crawled_at", "first_seen_at", "last_seen_at", "updated_at", "expires_at")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("datetime must be timezone-aware (use freight_crawler.processors.normalizer.parse_time)")
        return v.astimezone(UTC) if v else v

    @model_validator(mode="after")
    def _has_text(self) -> FreightLead:
        if not (self.title or self.content):
            raise ValueError("title or content is required")
        if self.expected_price is not None and not self.currency:
            raise ValueError("currency is required when expected_price is set")
        return self

    @property
    def priority(self) -> str | None:
        return PRIORITY.get(self.lead_type)

    def to_api_item(self) -> dict:
        """JSON-ready dict for the import API (batch fields like source_id/schema_version are sent once per batch)."""
        data = self.model_dump(mode="json", exclude={"schema_version", "source_id"}, exclude_none=True)
        return data
