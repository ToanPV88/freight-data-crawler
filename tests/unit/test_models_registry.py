from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from tests.conftest import example_config

from freight_crawler.core.scheduler import due_sources, is_due
from freight_crawler.core.source_registry import RegistryError, SourceRegistry
from freight_crawler.models.freight_lead import FreightLead, LeadType
from freight_crawler.models.source import SourceConfig
from freight_crawler.settings import ROOT


def test_lead_requires_ids_and_aware_times():
    with pytest.raises(ValidationError):
        FreightLead(source_id="example", source_url="https://example.com/1", content="x")  # no external_id
    with pytest.raises(ValidationError):
        FreightLead(source_id="example", external_id="1", source_url="https://example.com/1", content="x",
                    posted_at=datetime(2026, 1, 1))  # naive datetime
    with pytest.raises(ValidationError):
        FreightLead(source_id="example", external_id="1", source_url="https://example.com/1")  # no text
    with pytest.raises(ValidationError):
        FreightLead(source_id="example", external_id="1", source_url="https://example.com/1", content="x", expected_price=1)


def test_lead_api_item_has_no_nulls_and_unknowns_stay_null():
    ld = FreightLead(source_id="example", external_id="1", source_url="https://example.com/1", content="x",
                     posted_at=datetime(2026, 12, 8, 3, tzinfo=UTC))
    item = ld.to_api_item()
    assert "contact_phone" not in item and "cargo_weight_kg" not in item
    assert item["posted_at"].endswith("Z") or item["posted_at"].endswith("+00:00")
    assert item["lead_type"] == LeadType.UNKNOWN


def test_repository_registry_is_valid_and_safe():
    reg = SourceRegistry.from_yaml(ROOT / "config" / "sources.yaml")
    enabled = reg.enabled()
    assert [s.source_id for s in enabled] == ["example", "vinacomin_bidding"]
    assert all(s.schedule == "manual" for s in reg.all())  # no automatic schedule yet
    for s in reg.all():
        if s.implementation_status in ("NOT_PERMITTED", "BLOCKED"):
            assert s.adapter is None  # no adapter for sources we may not access
        if s.enabled:
            assert s.access_permission in ("ALLOWED", "ALLOWED_WITH_LIMITS")
        if s.adapter:
            SourceRegistry.adapter_class(s)


def test_registry_refuses_unsafe_configs():
    with pytest.raises(ValidationError):
        example_config(source_id="fb", implementation_status="NOT_PERMITTED")  # enabled + not permitted
    with pytest.raises(ValidationError):
        example_config(schedule="15m")  # schedule needs ACTIVE
    with pytest.raises(ValidationError):
        example_config(test_only=False, access_permission="UNKNOWN")
    with pytest.raises(RegistryError):
        SourceRegistry([example_config(), example_config()])
    with pytest.raises(RegistryError):
        SourceRegistry.adapter_class(example_config(adapter="os:system"))


def test_scheduler():
    active = SourceConfig(source_id="s15", source_name="x", category="website", integration_method="html",
                          access_permission="ALLOWED", implementation_status="ACTIVE", enabled=True,
                          adapter="freight_crawler.sources.example.adapter:ExampleAdapter", schedule="15m")
    daily = active.model_copy(update={"source_id": "sd", "schedule": "daily", "options": {"daily_at_utc": 1}})
    assert is_due(active, datetime(2026, 12, 8, 3, 30, tzinfo=UTC))
    assert not is_due(active, datetime(2026, 12, 8, 3, 35, tzinfo=UTC))
    assert due_sources([active, daily], datetime(2026, 12, 8, 1, 2, tzinfo=UTC)) == ["s15", "sd"]
    assert not is_due(example_config(), datetime(2026, 12, 8, 0, 0, tzinfo=UTC))  # manual / test_only
