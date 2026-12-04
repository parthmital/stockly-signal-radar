"""Ashby public Job Posting API connector."""

from __future__ import annotations

from typing import Any

from app.connectors.base import (
    FetchContext,
    build_board_job_document,
    filter_relevant_job_text,
    gather_board_documents,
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
                build_board_job_document(
                    source_name="ashby",
                    board=board,
                    job_id=job.get("id"),
                    title=title,
                    body_text=body_text,
                    source_url=str(job.get("jobUrl", f"https://jobs.ashbyhq.com/{slug}")),
                    location=loc,
                    published_at=published,
                )
            )
        return docs

    return await gather_board_documents(boards, company_filter, max_companies, _fetch_board)
