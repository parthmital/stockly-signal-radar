"""End-to-end Signal Radar orchestrator linking connectors, resolution, detection, and scoring."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Literal

import httpx

from app.config import get_settings
from app.connectors.base import FetchContext
from app.connectors.registry import fetch_all_sources, fetch_single_company_sources
from app.detection.indirect_detector import LlmUsageStats
from app.detection.pipeline import (
    detect_company_pattern_signals,
    detect_signals_for_document,
)
from app.detection.signal_catalog import get_signal_catalog
from app.models import (
    RawDocument,
    RunError,
    RunLog,
    ScanRequest,
    ScoredCompany,
    SignalMatch,
)
from app.resolution.company_resolver import CompanyDirectory, resolve_staffing_client
from app.resolution.icp_filter import passes_icp
from app.scoring.scorer import score_company_matches
from app.security import scrub_sensitive_text
from app.storage import RadarStorage

logger = logging.getLogger("signal_radar.pipeline")


async def _process_documents(
    docs: list[RawDocument],
    region: str,
    run_log: RunLog,
    client: httpx.AsyncClient,
) -> list[ScoredCompany]:
    catalog = get_signal_catalog()
    directory = CompanyDirectory()
    usage = LlmUsageStats()

    docs_by_company: dict[str, list[RawDocument]] = defaultdict(list)
    company_meta: dict[str, dict] = {}
    matches_by_company: dict[str, list[SignalMatch]] = defaultdict(list)
    pending_docs: list[tuple[str, str, RawDocument]] = []

    for doc in docs:
        keep, resolved_name = resolve_staffing_client(doc)
        if not keep:
            run_log.staffing_dropped += 1
            continue
        if resolved_name != doc.company_name:
            run_log.staffing_resolved += 1
            doc = doc.model_copy(update={"company_name": resolved_name})

        is_icp, _reason = passes_icp(doc, region=region)
        if not is_icp:
            continue

        run_log.documents_after_icp += 1
        company_id, canonical_name, domain = directory.resolve(doc.company_name, doc.company_domain)
        docs_by_company[company_id].append(doc)
        meta = company_meta.setdefault(
            company_id,
            {
                "name": canonical_name,
                "domain": domain,
                "location": doc.location,
                "naics": doc.naics_code,
                "employees": doc.employee_estimate,
            },
        )
        if not meta["domain"] and domain:
            meta["domain"] = domain
        if doc.location and meta["location"] in ("", "United States"):
            meta["location"] = doc.location
        if not meta["naics"] and doc.naics_code:
            meta["naics"] = doc.naics_code
        if meta["employees"] is None and doc.employee_estimate is not None:
            meta["employees"] = doc.employee_estimate

        pending_docs.append((company_id, canonical_name, doc))

    sem = asyncio.Semaphore(max(1, get_settings().max_concurrent_requests))

    async def _detect_one(
        company_id: str, canonical_name: str, item_doc: RawDocument
    ) -> tuple[str, list[SignalMatch]]:
        async with sem:
            doc_matches = await detect_signals_for_document(
                doc=item_doc,
                canonical_company=canonical_name,
                domain=company_meta[company_id]["domain"],
                usage=usage,
                catalog=catalog,
                client=client,
            )
            return company_id, doc_matches

    detected_batches = await asyncio.gather(
        *(_detect_one(cid, cname, item_doc) for cid, cname, item_doc in pending_docs)
    )
    for company_id, doc_matches in detected_batches:
        matches_by_company[company_id].extend(doc_matches)

    for company_id, comp_docs in docs_by_company.items():
        meta = company_meta[company_id]
        pattern_matches = detect_company_pattern_signals(
            company_docs=comp_docs,
            canonical_company=meta["name"],
            domain=meta["domain"],
            existing_matches=matches_by_company[company_id],
            catalog=catalog,
        )
        matches_by_company[company_id].extend(pattern_matches)

    scored: list[ScoredCompany] = []
    for company_id, comp_matches in matches_by_company.items():
        if not comp_matches:
            continue
        meta = company_meta[company_id]
        scored.append(
            score_company_matches(
                company_id=company_id,
                company_name=meta["name"],
                domain=meta["domain"],
                location=meta["location"],
                naics_code=meta["naics"],
                employee_estimate=meta["employees"],
                matches=comp_matches,
                catalog=catalog,
            )
        )

    scored.sort(key=lambda c: (c.score, c.distinct_signal_count, c.signal_count), reverse=True)
    for idx, company in enumerate(scored, start=1):
        company.rank = idx

    run_log.matches_found = sum(len(c.matches) for c in scored)
    run_log.companies_ranked = len(scored)
    run_log.llm_mode = usage.mode
    run_log.llm_tokens_input = usage.tokens_input
    run_log.llm_tokens_output = usage.tokens_output
    run_log.llm_cost_usd = round(usage.cost_usd, 6)
    if run_log.documents_after_icp > 0:
        run_log.cost_per_100_docs_usd = round(
            (usage.cost_usd / run_log.documents_after_icp) * 100.0, 4
        )
    return scored


async def _execute_pipeline_run(
    mode: Literal["on_demand", "single_company", "scheduled"],
    query: str,
    region: str,
    use_cache: bool,
    fetch_fn: Callable[[FetchContext], Awaitable[tuple[list[RawDocument], list[str]]]],
    storage: RadarStorage | None,
    persist_companies: bool,
) -> tuple[RunLog, list[ScoredCompany]]:
    run_id = f"run_{uuid.uuid4().hex[:10]}"
    run_log = RunLog(
        run_id=run_id,
        mode=mode,
        status="running",
        query=query,
        region=region,
    )

    async with httpx.AsyncClient(follow_redirects=True) as client:
        ctx = FetchContext.create(client=client, use_cache=use_cache)
        try:
            docs, active_sources = await fetch_fn(ctx)
            run_log.sources_hit = active_sources
            run_log.documents_fetched = len(docs)
            run_log.documents_cached_hits = ctx.cache_hits
            run_log.errors = ctx.errors
            scored = await _process_documents(docs, region, run_log, client)
            run_log.status = "completed"
            logger.info(
                "Run %s (%s) completed: %d docs -> %d ranked companies",
                run_id,
                mode,
                len(docs),
                len(scored),
            )
        except Exception as exc:
            run_log.status = "failed"
            run_log.errors.extend(ctx.errors)
            run_log.errors.append(
                RunError(
                    source="pipeline",
                    target=mode,
                    message=scrub_sensitive_text(str(exc)),
                    retries=0,
                )
            )
            scored = []
            logger.exception("Run %s (%s) failed", run_id, mode)
        finally:
            run_log.finished_at = datetime.now(UTC).isoformat()

    if storage is not None:
        storage.save_run(
            run_log,
            scored if (persist_companies and run_log.status == "completed") else None,
        )
    return run_log, scored


async def execute_scan(
    request: ScanRequest,
    storage: RadarStorage | None = None,
    persist: bool = True,
) -> tuple[RunLog, list[ScoredCompany]]:
    """Run an on-demand Signal Radar scan across configured public sources."""
    store = storage or (RadarStorage() if persist else None)
    return await _execute_pipeline_run(
        mode="on_demand",
        query=request.query,
        region=request.region,
        use_cache=request.use_cache,
        fetch_fn=lambda ctx: fetch_all_sources(
            ctx=ctx,
            sources=request.sources,
            query=request.query,
            company_filter=request.company_filter,
            max_companies_per_source=request.max_companies_per_source,
        ),
        storage=store,
        persist_companies=persist,
    )


async def execute_single_company_lookup(
    domain_or_name: str,
    use_cache: bool = True,
    storage: RadarStorage | None = None,
) -> tuple[RunLog, list[ScoredCompany]]:
    """Run a targeted lookup for one company by domain or name across public sources."""
    return await _execute_pipeline_run(
        mode="single_company",
        query=domain_or_name,
        region="US",
        use_cache=use_cache,
        fetch_fn=lambda ctx: fetch_single_company_sources(ctx, domain_or_name),
        storage=storage,
        persist_companies=False,
    )
