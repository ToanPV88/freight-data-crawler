"""Normalization helpers. They only transform what the source explicitly says; they never invent values.

- Provinces map to the 34 provinces/cities in force since 12/06/2025 (old names kept as aliases).
- Weights: "xe 8 tấn" is a vehicle capacity, "hàng 5 tấn" / "nặng 500kg" is cargo weight; a bare "8 tấn" is ambiguous -> None.
- Phones: only numbers written in the text, normalized to 0xxxxxxxxx; anything that is not a valid VN number -> None.
- Times: naive times are interpreted in Asia/Ho_Chi_Minh (source local time) and returned timezone-aware (UTC).
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from importlib import resources
from zoneinfo import ZoneInfo

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def strip_accents(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "").replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def norm(s: str) -> str:
    """lowercase, no accents, only [a-z0-9] separated by single spaces, padded with spaces."""
    t = re.sub(r"[^a-z0-9]+", " ", strip_accents(s).lower()).strip()
    return f" {t} "


def clean_text(s: str | None, max_len: int = 5000) -> str | None:
    if not s:
        return None
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len] or None


# ---------- provinces ----------
_EXTRA_ALIASES = {
    "ho-chi-minh": ["tp hcm", "tphcm", "hcm", "sai gon", "sg", "ho chi minh", "thanh pho ho chi minh"],
    "ha-noi": ["ha noi", "hn"],
}


@lru_cache(maxsize=1)
def _province_index() -> tuple[dict[str, str], list[tuple[str, str]]]:
    data = json.loads(resources.files("freight_crawler.data").joinpath("provinces.json").read_text("utf-8"))
    exact: dict[str, str] = {}
    for p in data["provinces"]:
        names = [p["name"], *p["aliases"], *_EXTRA_ALIASES.get(p["id"], [])]
        for n in names:
            k = norm(n).strip()
            if k:
                exact.setdefault(k, p["name"])
        # "tinh X" / "tp X"
        base = norm(p["name"]).strip().removeprefix("tp ")
        for pre in ("tinh ", "tp ", "thanh pho "):
            exact.setdefault(pre + base, p["name"])
    # longest first for searching inside text; skip 2-letter abbreviations (too ambiguous in free text)
    phrases = sorted(((k, v) for k, v in exact.items() if len(k) > 3), key=lambda kv: -len(kv[0]))
    return exact, phrases


def province(name: str | None) -> str | None:
    """Canonical province name for an explicit province field, or None if unknown."""
    if not name:
        return None
    exact, _ = _province_index()
    return exact.get(norm(name).strip())


def find_provinces(text: str) -> list[str]:
    """Provinces mentioned in free text, in order of appearance (deduplicated)."""
    t = norm(text)
    _, phrases = _province_index()
    hits: list[tuple[int, str]] = []
    taken: list[tuple[int, int]] = []
    for k, v in phrases:
        for m in re.finditer(f" {re.escape(k)} ", t):
            s, e = m.start(), m.end()
            if any(s < te and e > ts for ts, te in taken):
                continue
            taken.append((s, e))
            hits.append((s, v))
    out: list[str] = []
    for _, v in sorted(hits):
        if v not in out:
            out.append(v)
    return out




def extract_route(text: str) -> tuple[str | None, str | None]:
    """Origin/destination only when the text says "<A> đi/ra/vào/về/đến <B>" with known provinces on both sides."""
    t = norm(text)
    for sep in (" di ", " ra ", " vao ", " ve ", " den ", " toi ", " sang ", " qua "):
        idx = 0
        while (i := t.find(sep, idx)) != -1:
            left, right = t[:i] + " ", " " + t[i + len(sep):]
            a = find_provinces(left[-40:])
            b = find_provinces(right[:40])
            if a and b and a[-1] != b[0]:
                return a[-1], b[0]
            idx = i + 1
    return None, None


# ---------- weights / vehicles ----------
_NUM = r"(\d+(?:[.,]\d+)?)"
_VEHICLE = re.compile(rf" xe (?:tai |tai thung |thung |container |cont )?{_NUM} ?(tan|t|tons?) ")
_CARGO_A = re.compile(rf" (?:hang|nang|khoi luong|trong luong|tong) (?:khoang |tam |chung |la )?{_NUM} ?(tan|kg|ky|ki|t) ")
_CARGO_B = re.compile(rf" {_NUM} ?(tan|kg) hang ")


def _norm_num(s: str) -> str:
    """Like norm() but keeps decimal separators inside numbers (1,5 tấn)."""
    t = re.sub(r"(?<=\d)[.,](?=\d)", "\x00", strip_accents(s).lower())
    t = re.sub(r"[^a-z0-9\x00]+", " ", t).replace("\x00", ".").strip()
    return f" {t} "


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def extract_vehicle_capacity_tons(text: str) -> float | None:
    m = _VEHICLE.search(_norm_num(text))
    return _num(m.group(1)) if m else None


def extract_cargo_weight_kg(text: str) -> float | None:
    t = _norm_num(text)
    m = _CARGO_A.search(t) or _CARGO_B.search(t)
    if not m:
        return None
    v, unit = _num(m.group(1)), m.group(2)
    return v * 1000 if unit in ("tan", "t") else v


# ---------- phones ----------
_PHONE = re.compile(r"(?<![\d])(\+?84|0)((?:[\s.\-]?\d){8,10})(?![\d])")


def normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    m = _PHONE.search(raw)
    if not m:
        return None
    digits = "0" + re.sub(r"\D", "", m.group(2))
    return digits if re.fullmatch(r"0[235789]\d{8}", digits) else None


def extract_phones(text: str) -> list[str]:
    out = []
    for m in _PHONE.finditer(text or ""):
        p = normalize_phone(m.group(0))
        if p and p not in out:
            out.append(p)
    return out


# ---------- time ----------
_REL = re.compile(r"(\d+)\s*(phut|gio|tieng|ngay|tuan) truoc")


def parse_time(value: str | datetime | None, now: datetime | None = None) -> datetime | None:
    """ISO strings, 'dd/mm/yyyy HH:MM', or relative Vietnamese ('5 phút trước', 'hôm qua'). Returns aware UTC or None."""
    if value is None or value == "":
        return None
    now = now or datetime.now(UTC)
    if isinstance(value, datetime):
        dt = value
    else:
        s = value.strip()
        t = norm(s).strip()
        if t in ("vua xong", "vua dang"):
            return now
        if t.startswith("hom qua"):
            return now - timedelta(days=1)
        m = _REL.search(t)
        if m:
            n, unit = int(m.group(1)), m.group(2)
            delta = {"phut": timedelta(minutes=n), "gio": timedelta(hours=n), "tieng": timedelta(hours=n),
                     "ngay": timedelta(days=n), "tuan": timedelta(weeks=n)}[unit]
            return now - delta
        dt = None
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%H:%M %d/%m/%Y", "%d/%m/%Y", "%d-%m-%Y"):
                try:
                    dt = datetime.strptime(s, fmt)  # noqa: DTZ007 - localized below
                    break
                except ValueError:
                    continue
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(UTC)


def to_vn(dt: datetime) -> datetime:
    """For display only (logs, Telegram are formatted by the website)."""
    return dt.astimezone(VN_TZ)
