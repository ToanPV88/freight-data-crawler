import json
from datetime import UTC, datetime, timedelta

import pytest
from tests.conftest import FIXTURES

from freight_crawler.models.freight_lead import FreightLead
from freight_crawler.processors import normalizer as N
from freight_crawler.processors import validator
from freight_crawler.processors.classifier import RuleBasedClassifier
from freight_crawler.processors.deduplicator import Deduplicator, canonical_url

NOW = datetime(2026, 12, 8, 3, 0, tzinfo=UTC)


@pytest.mark.parametrize("case", json.loads((FIXTURES / "classification.json").read_text("utf-8"))["cases"])
def test_classifier(case):
    c = RuleBasedClassifier().classify(case["text"])
    assert c.lead_type == case["type"]
    assert sorted(c.flags) == sorted(case["flags"])


def test_province_new_names_and_aliases():
    assert N.province("Sài Gòn") == "TP. Hồ Chí Minh"
    assert N.province("tp hcm") == "TP. Hồ Chí Minh"
    assert N.province("Bình Dương") == "TP. Hồ Chí Minh"  # merged since 12/06/2025
    assert N.province("Bắc Giang") == "Bắc Ninh"
    assert N.province("Đà Nẵng") == "Đà Nẵng"
    assert N.province("Atlantis") is None
    assert N.province(None) is None


def test_extract_route_only_when_explicit():
    assert N.extract_route("Cần xe từ Bắc Ninh đi Đà Nẵng") == ("Bắc Ninh", "Đà Nẵng")
    assert N.extract_route("chở nội thất Long An về Cần Thơ") == ("Tây Ninh", "Cần Thơ")  # Long An -> Tây Ninh (2025)
    assert N.extract_route("Cần xe chở hàng gấp") == (None, None)
    assert N.extract_route("Hà Nội hôm nay mưa") == (None, None)


def test_weights_distinguish_vehicle_and_cargo():
    t = "Cần xe 8 tấn, hàng nặng 6 tấn"
    assert N.extract_vehicle_capacity_tons(t) == 8
    assert N.extract_cargo_weight_kg(t) == 6000
    assert N.extract_cargo_weight_kg("khoảng 1,5 tấn hàng") == 1500
    assert N.extract_cargo_weight_kg("hàng 500kg") == 500
    # bare number: ambiguous -> no guess
    assert N.extract_vehicle_capacity_tons("cần chở 8 tấn") is None
    assert N.extract_cargo_weight_kg("cần chở 8 tấn") is None


def test_phone_never_guessed():
    assert N.normalize_phone("0912 345 678") == "0912345678"
    assert N.normalize_phone("+84 912.345.678") == "0912345678"
    assert N.normalize_phone("091234") is None
    assert N.normalize_phone("liên hệ inbox") is None
    assert N.extract_phones("gọi 0912345678 hoặc 0912345678") == ["0912345678"]


def test_parse_time_timezone_and_relative():
    assert N.parse_time("08/12/2026 10:00") == datetime(2026, 12, 8, 3, 0, tzinfo=UTC)  # VN local -> UTC
    assert N.parse_time("2026-12-08T10:00:00+07:00") == datetime(2026, 12, 8, 3, 0, tzinfo=UTC)
    assert N.parse_time("15 phút trước", now=NOW) == NOW - timedelta(minutes=15)
    assert N.parse_time("hôm qua", now=NOW) == NOW - timedelta(days=1)
    assert N.parse_time("không rõ") is None
    assert N.to_vn(NOW).hour == 10


def _lead(**kw):
    base = dict(source_id="example", external_id="1", source_url="https://example.com/1", content="Cần xe chở hàng")
    return FreightLead(**{**base, **kw})


def test_validator_freshness():
    assert validator.check(_lead(posted_at=NOW - timedelta(hours=2)), 24, now=NOW).ok
    assert validator.check(_lead(posted_at=NOW - timedelta(hours=30)), 24, now=NOW).code == "too_old"
    assert validator.check(_lead(expires_at=NOW - timedelta(minutes=1)), 24, now=NOW).code == "expired"
    assert validator.check(_lead(posted_at=NOW + timedelta(hours=3)), 24, now=NOW).code == "future_post"
    assert validator.check(_lead(posted_at=None), 24, now=NOW).ok  # unknown date is allowed; API decides notification


def test_dedupe_by_id_url_and_content():
    d = Deduplicator()
    assert not d.seen(_lead(external_id="a", source_url="https://example.com/a?utm_source=x"))
    assert d.seen(_lead(external_id="a", source_url="https://example.com/zzz", content="khác"))
    assert d.seen(_lead(external_id="b", source_url="https://example.com/a", content="khác nữa"))
    assert d.seen(_lead(external_id="c", source_url="https://example.com/c"))  # same content as "a"
    assert canonical_url("https://Example.com/p?id=1&fbclid=z#x") == "https://example.com/p?id=1"
