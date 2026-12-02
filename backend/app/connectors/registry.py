"""Source registry dispatcher coordinating all job and non-job connectors."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from app.config import load_yaml_config
from app.connectors.ashby import fetch_ashby_documents
from app.connectors.base import FetchContext
from app.connectors.google_news import fetch_google_news_documents
from app.connectors.greenhouse import fetch_greenhouse_documents
from app.connectors.lever import fetch_lever_documents
from app.connectors.sec_edgar import fetch_sec_edgar_documents
from app.connectors.smartrecruiters import fetch_smartrecruiters_documents
from app.models import RawDocument


def _derive_slug_candidates(domain_or_name: str) -> list[str]:
    cleaned = domain_or_name.strip().lower()
    if "." in cleaned:
        cleaned = cleaned.split(".", 1)[0]
    compact = re.sub(r"[^a-z0-9]+", "", cleaned)
    kebab = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    candidates = []
    for c in (compact, kebab):
        if c and c not in candidates:
            candidates.append(c)
    return candidates


async def fetch_all_sources(
    ctx: FetchContext,
    sources: list[str],
    query: str = "",
    company_filter: list[str] | None = None,
    max_companies_per_source: int = 30,
) -> tuple[list[RawDocument], list[str]]:
    """Fetch documents concurrently across requested public connectors."""
    cfg: dict[str, Any] = load_yaml_config("sources.yaml")
    active_sources: list[str] = []
    tasks = []

    if "greenhouse" in sources:
        active_sources.append("greenhouse")
        tasks.append(
            fetch_greenhouse_documents(
                ctx,
                cfg.get("greenhouse_boards", []),
                query=query,
                company_filter=company_filter,
                max_companies=max_companies_per_source,
            )
        )
    if "lever" in sources:
        active_sources.append("lever")
        tasks.append(
            fetch_lever_documents(
                ctx,
                cfg.get("lever_boards", []),
                query=query,
                company_filter=company_filter,
                max_companies=max_companies_per_source,
            )
        )
    if "ashby" in sources:
        active_sources.append("ashby")
        tasks.append(
            fetch_ashby_documents(
                ctx,
                cfg.get("ashby_boards", []),
                query=query,
                company_filter=company_filter,
                max_companies=max_companies_per_source,
            )
        )
    if "smartrecruiters" in sources:
        active_sources.append("smartrecruiters")
        tasks.append(
            fetch_smartrecruiters_documents(
                ctx,
                cfg.get("smartrecruiters_boards", []),
                query=query,
                company_filter=company_filter,
                max_companies=max_companies_per_source,
            )
        )
    if "sec_edgar" in sources:
        active_sources.append("sec_edgar")
        tasks.append(
            fetch_sec_edgar_documents(
                ctx,
                cfg.get("sec_edgar", {}),
                query=query,
                company_filter=company_filter,
            )
        )
    if "google_news" in sources:
        active_sources.append("google_news")
        tasks.append(
            fetch_google_news_documents(
                ctx,
                cfg.get("google_news", {}),
                query=query,
                company_filter=company_filter,
            )
        )

    batches = await asyncio.gather(*tasks)
    docs = [doc for batch in batches for doc in batch]
    return docs, active_sources


async def fetch_single_company_sources(
    ctx: FetchContext,
    domain_or_name: str,
) -> tuple[list[RawDocument], list[str]]:
    """Lookup one company across configured boards or dynamic ATS slug guesses plus SEC and News."""
    cfg: dict[str, Any] = load_yaml_config("sources.yaml")
    target = domain_or_name.strip().lower()

    matched_gh = [
        b
        for b in cfg.get("greenhouse_boards", [])
        if target in str(b.get("domain", "")).lower()
        or target in str(b.get("name", "")).lower()
        or target == str(b.get("slug", "")).lower()
    ]
    matched_lv = [
        b
        for b in cfg.get("lever_boards", [])
        if target in str(b.get("domain", "")).lower()
        or target in str(b.get("name", "")).lower()
        or target == str(b.get("slug", "")).lower()
    ]
    matched_ab = [
        b
        for b in cfg.get("ashby_boards", [])
        if target in str(b.get("domain", "")).lower()
        or target in str(b.get("name", "")).lower()
        or target == str(b.get("slug", "")).lower()
    ]
    matched_sr = [
        b
        for b in cfg.get("smartrecruiters_boards", [])
        if target in str(b.get("domain", "")).lower()
        or target in str(b.get("name", "")).lower()
        or target == str(b.get("slug", "")).lower()
    ]

    # If company is not in config/sources.yaml, try heuristic ATS board slugs dynamically
    if not (matched_gh or matched_lv or matched_ab or matched_sr):
        slugs = _derive_slug_candidates(domain_or_name)
        display = domain_or_name.split(".")[0].replace("-", " ").title()
        domain_guess = domain_or_name if "." in domain_or_name else ""
        matched_gh = [{"slug": s, "name": display, "domain": domain_guess} for s in slugs]
        matched_lv = [{"slug": s, "name": display, "domain": domain_guess} for s in slugs]
        matched_ab = [{"slug": s, "name": display, "domain": domain_guess} for s in slugs]

    clean_term = domain_or_name.split(".")[0].replace("-", " ")
    batches = await asyncio.gather(
        fetch_greenhouse_documents(ctx, matched_gh, query="", max_companies=5),
        fetch_lever_documents(ctx, matched_lv, query="", max_companies=5),
        fetch_ashby_documents(ctx, matched_ab, query="", max_companies=5),
        fetch_smartrecruiters_documents(ctx, matched_sr, query="", max_companies=5),
        fetch_sec_edgar_documents(ctx, cfg.get("sec_edgar", {}), company_filter=[clean_term]),
        fetch_google_news_documents(ctx, cfg.get("google_news", {}), company_filter=[clean_term]),
    )
    docs = [doc for batch in batches for doc in batch]
    sources_hit = sorted({d.source_name for d in docs})
    return docs, sources_hit
