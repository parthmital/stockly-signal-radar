"""SmartRecruiters public Postings API connector."""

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


async def fetch_smartrecruiters_documents(
    ctx: FetchContext,
    boards: list[dict[str, Any]],
    query: str = "",
    company_filter: list[str] | None = None,
    max_companies: int = 20,
) -> list[RawDocument]:
    """Fetch public SmartRecruiters postings and full job descriptions."""
    selected = filter_boards_by_company(boards, company_filter, max_companies)

    async def _fetch_board(board: dict[str, Any]) -> list[RawDocument]:
        slug = str(board["slug"])
        list_url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=60"
        payload = await ctx.get_cached_or_fetch("smartrecruiters", list_url)
        if not isinstance(payload, dict):
            return []

        relevant_items: list[dict[str, Any]] = []
        for item in payload.get("content", []):
            title = str(item.get("name", "")).strip()
            if filter_relevant_job_text(title, "", query):
                relevant_items.append(item)

        async def _fetch_detail(item: dict[str, Any]) -> RawDocument | None:
            pid = str(item.get("id", ""))
            detail_url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{pid}"
            detail = await ctx.get_cached_or_fetch("smartrecruiters", detail_url)
            if not isinstance(detail, dict):
                return None
            sections = (detail.get("jobAd") or {}).get("sections", {})
            parts: list[str] = []
            section_keys = (
                "companyDescription",
                "jobDescription",
                "qualifications",
                "additionalInformation",
            )
            for sec_key in section_keys:
                sec = sections.get(sec_key)
                if isinstance(sec, dict) and sec.get("text"):
                    parts.append(html_to_clean_text(str(sec["text"])))
            body_text = "\n".join(p for p in parts if p).strip()
            loc_obj = item.get("location") or {}
            loc_parts = [
                str(loc_obj.get("city", "")),
                str(loc_obj.get("region", "")),
                str(loc_obj.get("country", "")).upper(),
            ]
            loc_str = ", ".join(p for p in loc_parts if p)
            company_obj = item.get("company") or {}
            company_name = str(company_obj.get("name") or board.get("name", slug))
            released = str(item.get("releasedDate", ""))[:10]
            posting_url = str(
                detail.get("postingUrl") or f"https://jobs.smartrecruiters.com/{slug}/{pid}"
            )
            return build_raw_document(
                source_name="smartrecruiters",
                unique_key=f"{slug}:{pid}",
                source_type="job_posting",
                company_name=company_name,
                company_domain=str(board.get("domain", "")),
                title=str(item.get("name", "")).strip(),
                body_text=body_text,
                source_url=posting_url,
                location=loc_str or str(board.get("location", "")),
                published_at=released,
                naics_code=str(board.get("naics", "")),
                employee_estimate=board.get("employees"),
            )

        docs = await asyncio.gather(*[_fetch_detail(it) for it in relevant_items[:15]])
        return [d for d in docs if d is not None]

    batches = await asyncio.gather(*[_fetch_board(b) for b in selected])
    return [doc for batch in batches for doc in batch]
