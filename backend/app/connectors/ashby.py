"""Ashby public Job Posting API connector."""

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


async def fetch_ashby_documents(
    ctx: FetchContext,
    boards: list[dict[str, Any]],
    query: str = "",
    company_filter: list[str] | None = None,
    max_companies: int = 30,
) -> list[RawDocument]:
    """Fetch public Ashby job postings for configured manufacturing boards."""
    selected = filter_boards_by_company(boards, company_filter, max_companies)

    async def _fetch_board(board: dict[str, Any]) -> list[RawDocument]:
        slug = str(board["slug"])
        url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
        payload = await ctx.get_cached_or_fetch("ashby", url)
        if not isinstance(payload, dict):
            return []
        docs: list[RawDocument] = []
        for job in payload.get("jobs", []):
            title = str(job.get("title", "")).strip()
            body_text = str(job.get("descriptionPlain", "")).strip()
            if not body_text:
                body_text = html_to_clean_text(str(job.get("descriptionHtml", "")))
            if not filter_relevant_job_text(title, body_text, query):
                continue
            loc = str(job.get("location", ""))
            published = str(job.get("publishedAt", ""))[:10]
            docs.append(
                build_raw_document(
                    source_name="ashby",
                    unique_key=f"{slug}:{job.get('id')}",
                    source_type="job_posting",
                    company_name=str(board.get("name", slug)),
                    company_domain=str(board.get("domain", "")),
                    title=title,
                    body_text=body_text,
                    source_url=str(job.get("jobUrl", f"https://jobs.ashbyhq.com/{slug}")),
                    location=loc or str(board.get("location", "")),
                    published_at=published,
                    naics_code=str(board.get("naics", "")),
                    employee_estimate=board.get("employees"),
                )
            )
        return docs

    batches = await asyncio.gather(*[_fetch_board(b) for b in selected])
    return [doc for batch in batches for doc in batch]
