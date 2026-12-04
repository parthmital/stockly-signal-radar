"""Google News RSS connector for manufacturing supply-chain and inventory news."""

from __future__ import annotations

import email.utils
import re
from typing import Any
from urllib.parse import quote_plus

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from app.connectors.base import FetchContext, build_raw_document, html_to_clean_text
from app.models import RawDocument

# Common headline patterns naming a manufacturer before a supply-chain action verb
_COMPANY_HEADLINE_RE = re.compile(
    r"^([A-Z][A-Za-z0-9&.'\-]+(?:\s+[A-Z][A-Za-z0-9&.'\-]+){0,3})\s+"
    r"(?:faces?|reports?|flags?|cuts?|reduces?|expands?|launches?|implements?|warns?|"
    r"battles?|tackles?|overhauls?|struggles?|announces?|ramps?)\b"
)
_KNOWN_BRAND_MAP: dict[str, tuple[str, str, str]] = {
    "rocket lab": ("Rocket Lab", "rocketlabusa.com", "336414"),
    "intuitive surgical": ("Intuitive Surgical", "intuitive.com", "339112"),
    "lucid": ("Lucid Motors", "lucidmotors.com", "336110"),
    "formlabs": ("Formlabs", "formlabs.com", "333249"),
    "redwood materials": ("Redwood Materials", "redwoodmaterials.com", "335910"),
    "western digital": ("Western Digital", "westerndigital.com", "334112"),
    "symbotic": ("Symbotic", "symbotic.com", "333922"),
    "boeing": ("Boeing", "boeing.com", "336411"),
    "caterpillar": ("Caterpillar", "caterpillar.com", "333120"),
    "john deere": ("John Deere", "deere.com", "333111"),
    "cummins": ("Cummins", "cummins.com", "333618"),
    "oshkosh": ("Oshkosh", "oshkoshcorp.com", "336120"),
    "eaton": ("Eaton", "eaton.com", "335313"),
    "emerson": ("Emerson", "emerson.com", "334513"),
    "rockwell automation": ("Rockwell Automation", "rockwellautomation.com", "335314"),
    "parker hannifin": ("Parker Hannifin", "parker.com", "332912"),
    "howmet": ("Howmet Aerospace", "howmet.com", "336412"),
    "danaher": ("Danaher", "danaher.com", "334516"),
    "dexcom": ("Dexcom", "dexcom.com", "339112"),
    "insulet": ("Insulet", "insulet.com", "339112"),
    "anduril": ("Anduril Industries", "anduril.com", "336411"),
    "rivian": ("Rivian", "rivian.com", "336110"),
}


def _parse_rss_date(pub_date: str) -> str:
    if not pub_date:
        return ""
    try:
        dt = email.utils.parsedate_to_datetime(pub_date)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return ""


def _infer_company_from_news(title: str, summary: str) -> tuple[str, str, str] | None:
    combined = f"{title} {summary}".lower()
    for key, info in _KNOWN_BRAND_MAP.items():
        if key in combined:
            return info
    head_match = _COMPANY_HEADLINE_RE.match(title.strip())
    if head_match:
        candidate = head_match.group(1).strip()
        stop_words = {"The", "How", "Why", "New", "Report", "Global", "Supply", "Manufacturing"}
        if candidate.split()[0] not in stop_words:
            return (candidate, "", "33")
    return None


async def fetch_google_news_documents(
    ctx: FetchContext,
    config: dict[str, Any],
    query: str = "",
    company_filter: list[str] | None = None,
) -> list[RawDocument]:
    """Fetch manufacturing supply-chain articles from public Google News RSS feeds."""
    queries: list[str] = list(config.get("queries", []))
    if query:
        queries = [f'"{query}" ("manufacturing" OR "inventory" OR "shortage") when:180d']
    if company_filter:
        queries = [
            f'"{name}" ("shortage" OR "inventory" OR "supply chain" OR "ERP") when:365d'
            for name in company_filter[:5]
        ]

    max_items = int(config.get("max_items_per_query", 20))
    seen_links: set[str] = set()
    docs: list[RawDocument] = []

    for q in queries:
        rss_url = (
            "https://news.google.com/rss/search" f"?q={quote_plus(q)}&hl=en-US&gl=US&ceid=US:en"
        )
        xml_text = await ctx.get_cached_or_fetch("google_news", rss_url, expect_json=False)
        if not isinstance(xml_text, str) or not xml_text:
            continue
        try:
            root = ElementTree.fromstring(xml_text)
        except (ElementTree.ParseError, DefusedXmlException):
            continue

        for item in root.findall(".//item")[:max_items]:
            link = (item.findtext("link") or "").strip()
            if not link or link in seen_links:
                continue
            seen_links.add(link)
            raw_title = (item.findtext("title") or "").strip()
            clean_title = raw_title.rsplit(" - ", 1)[0].strip()
            raw_desc = html_to_clean_text(item.findtext("description") or "")
            pub_date = _parse_rss_date(item.findtext("pubDate") or "")

            inferred = _infer_company_from_news(clean_title, raw_desc)
            if inferred:
                company_name, company_domain, naics_code = inferred
            elif company_filter:
                company_name, company_domain, naics_code = (company_filter[0], "", "33")
            else:
                continue

            body_text = f"{clean_title}\n{raw_desc}".strip()
            docs.append(
                build_raw_document(
                    source_name="google_news",
                    unique_key=link,
                    source_type="news",
                    company_name=company_name,
                    company_domain=company_domain,
                    title=clean_title,
                    body_text=body_text,
                    source_url=link,
                    location="United States",
                    published_at=pub_date,
                    naics_code=naics_code,
                )
            )
    return docs
