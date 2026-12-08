"""Intent classification. Phase 1 = rules (free, offline). An AI classifier can implement the same Classifier protocol
later; paid AI APIs must be approved by the owner first (see AGENTS.md, cost rules)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol

from freight_crawler.models.freight_lead import Flag, LeadType
from freight_crawler.processors.normalizer import norm


@dataclass
class Classification:
    lead_type: LeadType
    flags: list[Flag] = field(default_factory=list)
    confidence: float = 0.0
    reasons: list[str] = field(default_factory=list)


class Classifier(Protocol):
    def classify(self, text: str) -> Classification: ...


def _rx(words: list[str]) -> re.Pattern:
    return re.compile(" (?:" + "|".join(re.escape(norm(w).strip()) for w in words) + ") ")


NEED = _rx([
    "cần xe", "can xe", "tìm xe", "cần tìm xe", "cần thuê xe", "thuê xe tải", "ai có xe", "ai chạy", "có hàng cần",
    "hàng cần xe", "cần chở", "cần chuyển hàng", "cần vận chuyển", "cần gửi hàng", "cần 1 xe", "cần một xe", "cần chành",
    "báo giá vận chuyển", "xin báo giá", "nhờ báo giá", "cần báo giá",
])
VEHICLE = _rx([
    "xe trống", "xe chiều về", "xe về", "xe rỗng", "nhận hàng chiều", "xe tìm hàng", "tìm hàng chiều", "cần hàng",
    "xe đang trống", "nhận hàng ghép chiều", "dư tải", "còn trống",
])
AD = _rx([
    "nhận vận chuyển", "chuyên nhận", "chuyên vận chuyển", "dịch vụ vận chuyển", "giá rẻ", "uy tín", "liên hệ ngay",
    "giá tốt nhất", "cho thuê xe tải", "nhận chở", "nhận ship", "hotline", "ưu đãi", "khuyến mãi",
])
TENDER = _rx(["mời thầu", "gói thầu", "mời chào giá", "đấu thầu", "hồ sơ mời thầu", "yêu cầu báo giá", "mời báo giá"])
FULL = _rx(["nguyên chuyến", "nguyên xe", "bao xe", "bao nguyên xe", "nguyên cont", "nguyên container"])
PARTIAL = _rx(["hàng ghép", "ghép hàng", "ghép xe", "đi ghép", "hàng lẻ"])
RETURN = _rx(["chiều về", "xe về", "xe chiều về", "chuyến về"])
URGENT = _rx(["gấp", "khẩn", "cần ngay", "trong ngày", "hôm nay", "sáng nay", "chiều nay", "tối nay"])
FREIGHT_WORDS = _rx(["xe", "hàng", "chở", "vận chuyển", "vận tải", "tấn", "chành", "container", "kho"])
SUSPICIOUS = _rx(["chuyển khoản trước", "đặt cọc trước", "phí giữ chỗ", "nạp tiền", "bit ly", "tinyurl", "việc nhẹ lương cao"])


class RuleBasedClassifier:
    """Deterministic keyword rules on accent-stripped text. Tune with fixtures in tests/fixtures/classification.json."""

    def classify(self, text: str) -> Classification:
        t = norm(text)
        need, veh, ad, tender = bool(NEED.search(t)), bool(VEHICLE.search(t)), bool(AD.search(t)), bool(TENDER.search(t))
        reasons: list[str] = []
        flags: list[Flag] = []
        if tender:
            lt, conf = LeadType.TRANSPORT_TENDER, 0.7
            reasons.append("tender keywords")
        elif need and not ad:
            lt, conf = LeadType.CARGO_REQUEST, 0.8 if not veh else 0.55
            reasons.append("shipper needs a truck")
        elif veh and not need:
            lt, conf = LeadType.VEHICLE_AVAILABLE, 0.7
            reasons.append("truck looking for cargo")
        elif ad and not need:
            lt, conf = LeadType.ADVERTISEMENT, 0.75
            reasons.append("service advertisement")
        elif need and ad:
            lt, conf = LeadType.CARGO_REQUEST, 0.4
            reasons.append("need + advertisement wording")
            flags.append(Flag.SUSPICIOUS)
        elif FREIGHT_WORDS.search(t):
            lt, conf = LeadType.UNKNOWN, 0.2
        else:
            lt, conf = LeadType.IRRELEVANT, 0.6
            reasons.append("no freight vocabulary")
        if FULL.search(t):
            flags.append(Flag.FULL_TRUCK_LOAD)
        if PARTIAL.search(t):
            flags.append(Flag.PARTIAL_LOAD)
        if RETURN.search(t):
            flags.append(Flag.RETURN_TRIP)
        if URGENT.search(t):
            flags.append(Flag.URGENT)
        if SUSPICIOUS.search(t) and Flag.SUSPICIOUS not in flags:
            flags.append(Flag.SUSPICIOUS)
            reasons.append("suspicious wording")
        return Classification(lt, flags, conf, reasons)
