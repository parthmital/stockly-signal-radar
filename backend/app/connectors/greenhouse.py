"""Greenhouse public Job Board API connector."""

from __future__ import annotations

import asyncio
from typing import Any

from app.connectors.base import (
    FetchContext,
    build_raw_document,
    filter_boards_by_company,
    filter_relevant_job_text,
    html_to_clean_text,
)
from app.models import RawDocument


async def fetch_greenhouse_documents(
    ctx: FetchContext,
    boards: list[dict[str, Any]],
    query: str = "",
    company_filter: list[str] | None = None,
    max_companies: int = 30,
) -> list[RawDocument]:
    """Fetch public Greenhouse job postings for configured manufacturing boards."""
    selected = filter_boards_by_company(boards, company_filter, max_companies)

    async def _fetch_board(board: dict[str, Any]) -> list[RawDocument]:
        slug = str(board["slug"])
        url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
        payload = await ctx.get_cached_or_fetch("greenhouse", url)
        if not isinstance(payload, dict):
            return []
        docs: list[RawDocument] = []
        for job in payload.get("jobs", []):
            title = str(job.get("title", "")).strip()
            content_text = html_to_clean_text(str(job.get("content", "")))
            if not filter_relevant_job_text(title, content_text, query):
                continue
            loc_obj = job.get("location") or {}
            loc_name = str(loc_obj.get("name", "")) if isinstance(loc_obj, dict) else ""
            updated = str(job.get("updated_at", "") or job.get("first_published", ""))[:10]
            docs.append(
                build_raw_document(
                    source_name="greenhouse",
                    unique_key=f"{slug}:{job.get('id')}",
                    source_type="job_posting",
                    company_name=str(board.get("name", slug)),
                    company_domain=str(board.get("domain", "")),
                    title=title,
                    body_text=content_text,
                    source_url=str(job.get("absolute_url", f"https://boards.greenhouse.io/{slug}")),
                    location=loc_name or str(board.get("location", "")),
                    published_at=updated,
                    naics_code=str(board.get("naics", "")),
                    employee_estimate=board.get("employees"),
                )
            )
        return docs

    batches = await asyncio.gather(*[_fetch_board(b) for b in selected])
    return [doc for batch in batches for doc in batch]
