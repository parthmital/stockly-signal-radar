"""Company entity resolution, domain normalization, and staffing-agency filtering."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlparse

from rapidfuzz import fuzz

from app.config import load_yaml_config
from app.models import RawDocument

_SUFFIX_RE = re.compile(
    r"\b(?:inc\.?|incorporated|llc|l\.l\.c\.|ltd\.?|limited|corp\.?|corporation|co\.?|company|"
    r"lp|llp|plc|gmbh|holdings?|group|enterprises?|international|intl)\b",
    re.IGNORECASE,
)
_PUNCT_RE = re.compile(r"[^a-z0-9\s]")
_SPACE_RE = re.compile(r"\s+")

_ABBR_REPLACEMENTS = (
    (re.compile(r"\bmfg\.?\b", re.IGNORECASE), "manufacturing"),
    (re.compile(r"\bmfr\.?\b", re.IGNORECASE), "manufacturer"),
    (re.compile(r"\bind\.?\b", re.IGNORECASE), "industries"),
    (re.compile(r"\bsys\.?\b", re.IGNORECASE), "systems"),
    (re.compile(r"\btech\.?\b", re.IGNORECASE), "technologies"),
)


@dataclass(frozen=True)
class StaffingRules:
    """Compiled staffing agency detection and client extraction rules."""

    known_names: tuple[str, ...]
    name_patterns: tuple[re.Pattern[str], ...]
    client_extraction_patterns: tuple[re.Pattern[str], ...]


@lru_cache(maxsize=1)
def get_staffing_rules() -> StaffingRules:
    """Load staffing agency rules from config/icp.yaml."""
    raw = load_yaml_config("icp.yaml").get("staffing_agencies", {})
    return StaffingRules(
        known_names=tuple(str(n).lower() for n in raw.get("known_names", [])),
        name_patterns=tuple(re.compile(str(p)) for p in raw.get("name_patterns", [])),
        client_extraction_patterns=tuple(
            re.compile(str(p)) for p in raw.get("client_extraction_patterns", [])
        ),
    )


def normalize_company_name(name: str) -> str:
    """Canonicalize company names so legal suffixes and abbreviations collapse cleanly."""
    cleaned = name.strip()
    for pattern, replacement in _ABBR_REPLACEMENTS:
        cleaned = pattern.sub(replacement, cleaned)
    cleaned = _SUFFIX_RE.sub(" ", cleaned)
    cleaned = _PUNCT_RE.sub(" ", cleaned.lower())
    return _SPACE_RE.sub(" ", cleaned).strip()


def extract_domain(url_or_domain: str) -> str:
    """Extract normalized root domain from a URL or bare domain string."""
    raw = url_or_domain.strip().lower()
    if not raw:
        return ""
    if "://" not in raw:
        raw = f"https://{raw}"
    host = urlparse(raw).hostname or ""
    if host.startswith("www."):
        host = host[4:]
    # Ignore ATS host domains when trying to infer a company domain
    ats_hosts = (
        "boards.greenhouse.io",
        "job-boards.greenhouse.io",
        "jobs.lever.co",
        "jobs.ashbyhq.com",
        "careers.smartrecruiters.com",
        "sec.gov",
        "news.google.com",
    )
    if any(host == ats or host.endswith(f".{ats}") for ats in ats_hosts):
        return ""
    return host


def is_staffing_agency(company_name: str, rules: StaffingRules | None = None) -> bool:
    """Return True if the posting organization appears to be a staffing or recruiting firm."""
    active = rules or get_staffing_rules()
    lowered = company_name.strip().lower()
    if any(known in lowered for known in active.known_names):
        return True
    return any(pat.search(company_name) for pat in active.name_patterns)


def resolve_staffing_client(
    doc: RawDocument,
    rules: StaffingRules | None = None,
) -> tuple[bool, str]:
    """Handle staffing agency postings: resolve client name if named, else mark to drop.

    Returns (keep_document, resolved_company_name).
    """
    active = rules or get_staffing_rules()
    if not is_staffing_agency(doc.company_name, active):
        return True, doc.company_name

    combined = f"{doc.title}\n{doc.body_text}"
    for pattern in active.client_extraction_patterns:
        match = pattern.search(combined)
        if match:
            client = match.group(1).strip(" ,.;:-")
            if client and not is_staffing_agency(client, active) and len(client) >= 3:
                return True, client
    return False, doc.company_name


class CompanyDirectory:
    """Mutable session directory resolving company aliases and domains to one record."""

    def __init__(self) -> None:
        self._records: list[dict[str, str]] = []

    def resolve(self, company_name: str, domain_hint: str = "") -> tuple[str, str, str]:
        """Resolve company_name and domain_hint into (company_id, display_name, domain)."""
        norm = normalize_company_name(company_name)
        clean_domain = extract_domain(domain_hint)

        for rec in self._records:
            if clean_domain and rec["domain"] and clean_domain == rec["domain"]:
                if not rec["display_name"]:
                    rec["display_name"] = company_name
                return rec["id"], rec["display_name"], rec["domain"]
            if norm and rec["norm"] == norm:
                if clean_domain and not rec["domain"]:
                    rec["domain"] = clean_domain
                return rec["id"], rec["display_name"], rec["domain"]
            if norm and rec["norm"] and fuzz.token_sort_ratio(norm, rec["norm"]) >= 92:
                if clean_domain and not rec["domain"]:
                    rec["domain"] = clean_domain
                return rec["id"], rec["display_name"], rec["domain"]

        slug = re.sub(r"[^a-z0-9]+", "-", norm).strip("-") or "unknown"
        company_id = f"co_{slug}"
        display_name = company_name.strip() or norm.title()
        self._records.append(
            {
                "id": company_id,
                "norm": norm,
                "display_name": display_name,
                "domain": clean_domain,
            }
        )
        return company_id, display_name, clean_domain
