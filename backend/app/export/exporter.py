"""CSV and JSON exporters with formula-injection sanitization and SSRF-safe webhook push."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

import httpx

from app.config import get_settings
from app.models import ScoredCompany
from app.security import validate_webhook_url

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula-injection prefixes on untrusted string cells."""
    text = str(value) if value is not None else ""
    stripped = text.lstrip(" \t\r\n")
    starts_formula = text and (
        text[0] in _FORMULA_PREFIXES or (stripped and stripped[0] in ("=", "+", "-", "@"))
    )
    if starts_formula:
        return "'" + text
    return text


def export_companies_csv(companies: list[ScoredCompany]) -> str:
    """Serialize ranked companies and top evidence to safe RFC-4180 CSV."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "rank",
            "company",
            "domain",
            "location",
            "naics_code",
            "score",
            "tier",
            "signal_count",
            "distinct_signal_count",
            "top_signals",
            "matched_stockly_modules",
            "date_last_seen",
            "likely_buyer_persona",
            "outreach_angle",
            "top_evidence_quote",
            "top_source_url",
        ]
    )
    for co in companies:
        top_match = co.matches[0] if co.matches else None
        writer.writerow(
            [
                co.rank,
                sanitize_csv_cell(co.company),
                sanitize_csv_cell(co.domain),
                sanitize_csv_cell(co.location),
                sanitize_csv_cell(co.naics_code),
                co.score,
                co.tier,
                co.signal_count,
                co.distinct_signal_count,
                sanitize_csv_cell(" | ".join(co.top_signals)),
                sanitize_csv_cell(" | ".join(co.matched_stockly_modules)),
                sanitize_csv_cell(co.date_last_seen),
                sanitize_csv_cell(co.likely_buyer_persona),
                sanitize_csv_cell(co.outreach_angle),
                sanitize_csv_cell(top_match.evidence_quote if top_match else ""),
                sanitize_csv_cell(top_match.source_url if top_match else ""),
            ]
        )
    return output.getvalue()


def export_companies_json(companies: list[ScoredCompany]) -> str:
    """Serialize ranked companies with full drill-down evidence to JSON."""
    payload = [co.model_dump() for co in companies]
    return json.dumps(payload, indent=2)


async def push_companies_to_webhook(
    webhook_url: str,
    companies: list[ScoredCompany],
) -> dict[str, Any]:
    """Push ranked companies to a validated HTTPS CRM or automation webhook."""
    settings = get_settings()
    validated_url = validate_webhook_url(
        webhook_url,
        allowed_hosts=settings.webhook_allowed_hosts,
    )
    payload = {
        "source": "stockly-signal-radar",
        "count": len(companies),
        "companies": [co.model_dump() for co in companies],
    }
    async with httpx.AsyncClient(follow_redirects=False) as client:
        resp = await client.post(validated_url, json=payload, timeout=15.0)
        resp.raise_for_status()
        return {"status_code": resp.status_code, "pushed_count": len(companies)}
