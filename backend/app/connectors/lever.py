"""Lever public Postings API connector."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.connectors.base import (
    FetchContext,
    build_board_job_document,
    filter_relevant_job_text,
    gather_board_documents,
    html_to_clean_text,
)
from app.models import RawDocument


def _epoch_ms_to_date(created_at: Any) -> str:
    if not isinstance(created_at, (int, float)) or created_at <= 0:
        return ""
    return datetime.fromtimestamp(created_at / 1000.0, tz=UTC).strftime("%Y-%m-%d")


async def fetch_lever_documents(
    ctx: FetchContext,
    boards: list[dict[str, Any]],
    query: str = "",
    company_filter: list[str] | None = None,
    max_companies: int = 30,
) -> list[RawDocument]:
    """Fetch public Lever job postings for configured manufacturing boards."""

    async def _fetch_board(board: dict[str, Any]) -> list[RawDocument]:
        slug = str(board["slug"])
        url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
        payload = await ctx.get_cached_or_fetch("lever", url)
        if not isinstance(payload, list):
            return []
        docs: list[RawDocument] = []
        for job in payload:
            title = str(job.get("text", "")).strip()
            raw_desc = str(
                job.get("descriptionPlain", "")
                or html_to_clean_text(str(job.get("description", "")))
            )
            desc_parts = [raw_desc]
            for lst in job.get("lists", []):
                heading = str(lst.get("text", "")).strip()
                items = html_to_clean_text(str(lst.get("content", "")))
                if heading or items:
                    desc_parts.append(f"{heading}\n{items}".strip())
            desc_parts.append(str(job.get("additionalPlain", "")))
            body_text = "\n".join(p for p in desc_parts if p).strip()
            if not filter_relevant_job_text(title, body_text, query):
                continue
            cats = job.get("categories") or {}
            loc_name = str(cats.get("location", "")) if isinstance(cats, dict) else ""
            docs.append(
                build_board_job_document(
                    source_name="lever",
                    board=board,
                    job_id=job.get("id"),
                    title=title,
                    body_text=body_text,
                    source_url=str(job.get("hostedUrl", f"https://jobs.lever.co/{slug}")),
                    location=loc_name,
                    published_at=_epoch_ms_to_date(job.get("createdAt")),
                )
            )
        return docs

    return await gather_board_documents(boards, company_filter, max_companies, _fetch_board)
