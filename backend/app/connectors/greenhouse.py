"""Greenhouse public Job Board API connector."""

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


async def fetch_greenhouse_documents(
    ctx: FetchContext,
    boards: list[dict[str, Any]],
    query: str = "",
    company_filter: list[str] | None = None,
    max_companies: int = 30,
) -> list[RawDocument]:
    """Fetch public Greenhouse job postings for configured manufacturing boards."""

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
                build_board_job_document(
                    source_name="greenhouse",
                    board=board,
                    job_id=job.get("id"),
                    title=title,
                    body_text=content_text,
                    source_url=str(job.get("absolute_url", f"https://boards.greenhouse.io/{slug}")),
                    location=loc_name,
                    published_at=updated,
                )
            )
        return docs

    return await gather_board_documents(boards, company_filter, max_companies, _fetch_board)
