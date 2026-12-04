"""SEC EDGAR Full-Text Search (EFTS) connector for 10-K and 10-Q manufacturing filings."""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote_plus

from app.connectors.base import FetchContext, build_raw_document, html_to_clean_text
from app.models import RawDocument

# Coarse 2-digit SIC prefix -> representative NAICS sector inside 31-33 Manufacturing
_SIC_TO_NAICS_PREFIX: dict[str, str] = {
    "20": "311",
    "21": "312",
    "22": "313",
    "23": "315",
    "24": "321",
    "25": "337",
    "26": "322",
    "27": "323",
    "28": "325",
    "29": "324",
    "30": "326",
    "31": "316",
    "32": "327",
    "33": "331",
    "34": "332",
    "35": "333",
    "36": "335",
    "37": "336",
    "38": "334",
    "39": "339",
}

_DISPLAY_NAME_RE = re.compile(r"^(.*?)\s*(?:\([A-Z.\-]+\))?\s*\(CIK\s*\d+\)\s*$")
_RELEVANT_FILING_LINE_RE = re.compile(
    r"(?:shortage|excess\s+inventory|obsolete|working\s+capital|inventory\s+(?:turns|reduction)|"
    r"supplier\s+delay|lead\s+time|safety\s+stock|expedit|backlog|supply\s+chain|erp|kanban)",
    re.IGNORECASE,
)


_KNOWN_SEC_DOMAINS: dict[str, str] = {
    "Intuitive Surgical": "intuitive.com",
    "Rocket Lab": "rocketlabusa.com",
    "Lucid": "lucidmotors.com",
    "Western Digital": "westerndigital.com",
}


def _clean_sec_company_name(raw_name: str) -> tuple[str, str]:
    match = _DISPLAY_NAME_RE.match(raw_name.strip())
    name = match.group(1).strip() if match else raw_name.strip()
    display = name.title() if name.isupper() else name
    domain = ""
    low = display.lower()
    for key, dom in _KNOWN_SEC_DOMAINS.items():
        if key.lower() in low:
            domain = dom
            break
    return display, domain


def _is_manufacturing_sic(sics: list[str]) -> tuple[bool, str, str]:
    for sic in sics:
        digits = "".join(ch for ch in str(sic) if ch.isdigit())
        if len(digits) == 4:
            val = int(digits)
            if 2000 <= val <= 3999 and not (2711 <= val <= 2741):
                return True, digits, _SIC_TO_NAICS_PREFIX.get(digits[:2], "33")
    return False, "", ""


def _extract_relevant_filing_excerpt(raw_html: str) -> str:
    # Scan up to 1.8 MB of the filing for paragraphs near supply/inventory terms
    sample = raw_html[:1_800_000]
    windows: list[str] = []
    last_end = -1
    for m in _RELEVANT_FILING_LINE_RE.finditer(sample):
        start = max(0, m.start() - 600)
        end = min(len(sample), m.end() + 600)
        if start <= last_end:
            windows[-1] = windows[-1] + sample[last_end:end]
        else:
            windows.append(sample[start:end])
        last_end = end
        if len(windows) >= 35:
            break

    cleaned = html_to_clean_text("\n".join(windows) if windows else sample[:200_000])
    matched_lines: list[str] = []
    seen_lines: set[str] = set()
    for line in cleaned.splitlines():
        if len(line) < 35 or line in seen_lines:
            continue
        if _RELEVANT_FILING_LINE_RE.search(line):
            seen_lines.add(line)
            matched_lines.append(line)
        if len(matched_lines) >= 35:
            break
    if matched_lines:
        return "\n".join(matched_lines)
    return cleaned[:4000]


async def fetch_sec_edgar_documents(
    ctx: FetchContext,
    config: dict[str, Any],
    query: str = "",
    company_filter: list[str] | None = None,
) -> list[RawDocument]:
    """Search SEC EDGAR 10-K/10-Q filings and extract manufacturing supply-chain disclosures."""
    queries: list[str] = list(config.get("queries", []))
    if query:
        queries = [f'"{query}"']
    if company_filter:
        queries = [
            f'"{name}" AND ("inventory" OR "shortage" OR "supply chain")'
            for name in company_filter[:5]
        ]

    forms = str(config.get("forms", "10-K,10-Q"))
    lookback = int(config.get("lookback_days", 365))
    max_per_query = int(config.get("max_filings_per_query", 10))

    end_dt = datetime.now(UTC).strftime("%Y-%m-%d")
    start_dt = (datetime.now(UTC) - timedelta(days=lookback)).strftime("%Y-%m-%d")

    seen_ids: set[str] = set()
    candidates: list[dict[str, Any]] = []

    for q in queries:
        url = (
            "https://efts.sec.gov/LATEST/search-index"
            f"?q={quote_plus(q)}&forms={quote_plus(forms)}"
            f"&startdt={start_dt}&enddt={end_dt}"
        )
        payload = await ctx.get_cached_or_fetch(
            "sec_edgar",
            url,
            headers={"Accept-Encoding": "gzip, deflate"},
        )
        if not isinstance(payload, dict):
            continue
        hits = payload.get("hits", {}).get("hits", [])
        taken = 0
        for hit in hits:
            hit_id = str(hit.get("_id", ""))
            if not hit_id or hit_id in seen_ids:
                continue
            src = hit.get("_source", {})
            is_mfg, sic_code, naics_prefix = _is_manufacturing_sic(src.get("sics", []))
            if not is_mfg:
                continue
            seen_ids.add(hit_id)
            candidates.append(
                {
                    "hit_id": hit_id,
                    "src": src,
                    "sic_code": sic_code,
                    "naics_prefix": naics_prefix,
                }
            )
            taken += 1
            if taken >= max_per_query:
                break
        # Respect SEC 10 req/s policy
        await asyncio.sleep(0.15)

    async def _fetch_filing_doc(cand: dict[str, Any]) -> RawDocument | None:
        hit_id = cand["hit_id"]
        src = cand["src"]
        if ":" not in hit_id:
            return None
        adsh, filename = hit_id.split(":", 1)
        if not re.fullmatch(r"[0-9-]+", adsh) or not re.fullmatch(r"[A-Za-z0-9._-]+", filename):
            return None
        ciks = src.get("ciks", [])
        if not ciks:
            return None
        cik_num = str(int(str(ciks[0])))
        adsh_clean = adsh.replace("-", "")
        filing_url = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{adsh_clean}/{filename}"
        raw_html = await ctx.get_cached_or_fetch(
            "sec_edgar_docs",
            filing_url,
            headers={"Accept-Encoding": "gzip, deflate"},
            expect_json=False,
        )
        if not isinstance(raw_html, str) or not raw_html:
            return None
        excerpt = _extract_relevant_filing_excerpt(raw_html)
        if len(excerpt) < 60:
            return None
        names = src.get("display_names", [])
        company_name, company_domain = (
            _clean_sec_company_name(str(names[0])) if names else (f"CIK {cik_num}", "")
        )
        form = str(src.get("form", "10-K"))
        file_date = str(src.get("file_date", ""))[:10]
        return build_raw_document(
            source_name="sec_edgar",
            unique_key=hit_id,
            source_type="sec_filing",
            company_name=company_name,
            company_domain=company_domain,
            title=f"SEC {form} Filing ({file_date})",
            body_text=excerpt,
            source_url=filing_url,
            location="United States",
            published_at=file_date,
            naics_code=cand["naics_prefix"],
            sic_code=cand["sic_code"],
        )

    docs = await asyncio.gather(*[_fetch_filing_doc(c) for c in candidates[:24]])
    return [d for d in docs if d is not None]
