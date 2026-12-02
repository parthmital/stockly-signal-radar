"""Configurable Ideal Customer Profile (ICP) filter for US mid-market manufacturing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from app.config import load_yaml_config
from app.models import RawDocument

_NON_US_COUNTRY_RE = re.compile(
    r"\b(?:united kingdom|uk|england|london|germany|munich|berlin|france|paris|canada|"
    r"toronto|vancouver|montreal|australia|sydney|melbourne|india|bangalore|china|"
    r"shanghai|japan|tokyo|singapore|brazil|mexico|netherlands|switzerland|poland|ireland|"
    r"saudi arabia|king abdullah|riyadh|jeddah|dubai|abu dhabi|uae|korea|taiwan|italy|spain)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class IcpRules:
    """Compiled ICP settings loaded from config/icp.yaml."""

    us_state_re: re.Pattern[str]
    us_city_keywords: tuple[str, ...]
    employee_min: int
    employee_max: int
    naics_prefixes: tuple[str, ...]
    sic_min: int
    sic_max: int
    manufacturing_keywords: tuple[str, ...]
    non_manufacturing_exclusions: tuple[str, ...]


@lru_cache(maxsize=1)
def get_icp_rules() -> IcpRules:
    """Load ICP rules from config/icp.yaml."""
    raw = load_yaml_config("icp.yaml").get("icp", {})
    states = [str(s) for s in raw.get("us_state_codes", [])]
    state_alt = "|".join(re.escape(s) for s in states)
    us_state_re = re.compile(rf"(?:,\s*(?:{state_alt})\b|\b(?:{state_alt})\s+\d{{5}}\b)")
    return IcpRules(
        us_state_re=us_state_re,
        us_city_keywords=tuple(str(k).lower() for k in raw.get("us_city_keywords", [])),
        employee_min=int(raw.get("employee_min", 50)),
        employee_max=int(raw.get("employee_max", 5000)),
        naics_prefixes=tuple(str(p) for p in raw.get("naics_prefixes", ["31", "32", "33"])),
        sic_min=int(raw.get("sic_min", 2000)),
        sic_max=int(raw.get("sic_max", 3999)),
        manufacturing_keywords=tuple(str(k).lower() for k in raw.get("manufacturing_keywords", [])),
        non_manufacturing_exclusions=tuple(
            str(k).lower() for k in raw.get("non_manufacturing_exclusions", [])
        ),
    )


def is_us_location(location: str, source_type: str, rules: IcpRules | None = None) -> bool:
    """Return True if location matches the US target region or is an SEC filing."""
    active = rules or get_icp_rules()
    if source_type == "sec_filing":
        return True
    loc = location.strip()
    if not loc:
        return True
    loc_lower = loc.lower()
    has_us = (
        bool(active.us_state_re.search(loc))
        or any(city in loc_lower for city in active.us_city_keywords)
        or "usa" in loc_lower
        or "u.s." in loc_lower
    )
    if has_us:
        return True
    return not _NON_US_COUNTRY_RE.search(loc)


def is_manufacturing_company(doc: RawDocument, rules: IcpRules | None = None) -> bool:
    """Check whether a document belongs to a manufacturing company (NAICS 31-33 / SIC 2000-3999)."""
    active = rules or get_icp_rules()
    if doc.naics_code:
        return any(doc.naics_code.startswith(prefix) for prefix in active.naics_prefixes)

    if doc.sic_code and doc.sic_code.isdigit():
        sic_val = int(doc.sic_code)
        # Exclude pure newspaper/book publishing (2711-2741) inside 27xx
        if 2711 <= sic_val <= 2741:
            return False
        return active.sic_min <= sic_val <= active.sic_max

    text = f"{doc.company_name} {doc.title} {doc.body_text[:1800]}".lower()
    if any(excl in text for excl in active.non_manufacturing_exclusions):
        return False
    hits = sum(1 for kw in active.manufacturing_keywords if kw in text)
    return hits >= 2


def matches_employee_band(
    employee_estimate: int | None,
    rules: IcpRules | None = None,
) -> bool:
    """Check whether known headcount fits inside the configured ICP employee band."""
    if employee_estimate is None:
        return True
    active = rules or get_icp_rules()
    return active.employee_min <= employee_estimate <= active.employee_max


def passes_icp(
    doc: RawDocument,
    region: str = "US",
    rules: IcpRules | None = None,
) -> tuple[bool, str]:
    """Evaluate all configurable ICP filters on a document."""
    active = rules or get_icp_rules()
    if region.upper() in ("US", "USA", "UNITED STATES") and not is_us_location(
        doc.location, doc.source_type, active
    ):
        return False, "non_us_location"
    if not matches_employee_band(doc.employee_estimate, active):
        return False, "outside_employee_band"
    if not is_manufacturing_company(doc, active):
        return False, "non_manufacturing"
    return True, "ok"
