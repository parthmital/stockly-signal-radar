"""Source registry dispatcher coordinating all job and non-job connectors."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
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

AtsFetcher = Callable[
    [FetchContext, list[dict[str, Any]], str, list[str] | None, int],
    Awaitable[list[RawDocument]],
]

_ATS_CONNECTORS: tuple[tuple[str, str, AtsFetcher], ...] = (
    ("greenhouse", "greenhouse_boards", fetch_greenhouse_documents),
    ("lever", "lever_boards", fetch_lever_documents),
    ("ashby", "ashby_boards", fetch_ashby_documents),
    ("smartrecruiters", "smartrecruiters_boards", fetch_smartrecruiters_documents),
)


def _derive_slug_candidates(domain_or_name: str) -> list[str]:
    cleaned = domain_or_name.strip().lower()
    if "." in cleaned:
        cleaned = cleaned.split(".", 1)[0]
    compact = re.sub(r"[^a-z0-9]+", "", cleaned)
    kebab = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    candidates: list[str] = []
    for cand in (compact, kebab):
        if cand and cand not in candidates:
            candidates.append(cand)
    return candidates


def _match_boards(boards: list[dict[str, Any]], target: str) -> list[dict[str, Any]]:
    return [
        board
        for board in boards
        if target in str(board.get("domain", "")).lower()
        or target in str(board.get("name", "")).lower()
        or target == str(board.get("slug", "")).lower()
    ]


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

    for source_key, cfg_key, fetcher in _ATS_CONNECTORS:
        if source_key in sources:
            active_sources.append(source_key)
            tasks.append(
                fetcher(
                    ctx,
                    cfg.get(cfg_key, []),
                    query,
                    company_filter,
                    max_companies_per_source,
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

    matched_by_source = {
        source_key: _match_boards(cfg.get(cfg_key, []), target)
        for source_key, cfg_key, _ in _ATS_CONNECTORS
    }

    # If company is not in config/sources.yaml, try heuristic ATS board slugs dynamically
    if not any(matched_by_source.values()):
        slugs = _derive_slug_candidates(domain_or_name)
        display = domain_or_name.split(".")[0].replace("-", " ").title()
        domain_guess = domain_or_name if "." in domain_or_name else ""
        guessed = [{"slug": s, "name": display, "domain": domain_guess} for s in slugs]
        for key in ("greenhouse", "lever", "ashby"):
            matched_by_source[key] = guessed

    clean_term = domain_or_name.split(".")[0].replace("-", " ")
    tasks = [
        fetcher(ctx, matched_by_source[source_key], "", None, 5)
        for source_key, _, fetcher in _ATS_CONNECTORS
    ]
    tasks.extend(
        [
            fetch_sec_edgar_documents(ctx, cfg.get("sec_edgar", {}), company_filter=[clean_term]),
            fetch_google_news_documents(
                ctx, cfg.get("google_news", {}), company_filter=[clean_term]
            ),
        ]
    )

    batches = await asyncio.gather(*tasks)
    docs = [doc for batch in batches for doc in batch]
    sources_hit = sorted({d.source_name for d in docs})
    return docs, sources_hit
