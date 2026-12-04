"""Shared HTTP fetching, disk caching, retry logic, and HTML cleaning for connectors."""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.config import get_settings
from app.models import RawDocument, RunError
from app.security import sanitize_http_url, sanitize_slug_segment, scrub_sensitive_text

MAX_RESPONSE_BYTES = 16 * 1024 * 1024


def html_to_clean_text(html_or_text: str) -> str:
    """Convert HTML job descriptions or filing fragments to readable line-preserved text."""
    if not html_or_text:
        return ""
    unescaped = html.unescape(html_or_text)
    if "<" not in unescaped and ">" not in unescaped:
        return unescaped.strip()
    soup = BeautifulSoup(unescaped, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n").replace("\xa0", " ")
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


@dataclass
class FetchContext:
    """Shared connector runtime holding HTTP client, cache directory, and telemetry."""

    client: httpx.AsyncClient
    cache_dir: Path
    use_cache: bool = True
    sec_user_agent: str = ""
    errors: list[RunError] = field(default_factory=list)
    cache_hits: int = 0
    _semaphore: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(6))

    @classmethod
    def create(cls, client: httpx.AsyncClient, use_cache: bool = True) -> FetchContext:
        settings = get_settings()
        cache_dir = settings.resolve_path(settings.radar_cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cls(
            client=client,
            cache_dir=cache_dir,
            use_cache=use_cache,
            sec_user_agent=settings.radar_sec_user_agent,
            _semaphore=asyncio.Semaphore(settings.max_concurrent_requests),
        )

    def _cache_path(self, source_name: str, cache_key: str) -> Path:
        safe_source = sanitize_slug_segment(source_name, fallback="source")
        digest = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()[:16]
        folder = self.cache_dir / safe_source
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{digest}.json"

    async def get_cached_or_fetch(
        self,
        source_name: str,
        url: str,
        headers: dict[str, str] | None = None,
        expect_json: bool = True,
        max_retries: int = 2,
    ) -> dict | list | str | None:
        """Fetch URL with disk caching, size cap, and bounded exponential-backoff retries."""
        cache_file = self._cache_path(source_name, url)
        if self.use_cache and cache_file.exists():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                self.cache_hits += 1
                return cached["payload"]
            except (OSError, json.JSONDecodeError, KeyError):
                pass

        req_headers = {"User-Agent": self.sec_user_agent or "StocklySignalRadar/1.0"}
        if headers:
            req_headers.update(headers)

        retries_used = 0
        async with self._semaphore:
            for attempt in range(max_retries + 1):
                try:
                    resp = await self.client.get(url, headers=req_headers, timeout=15.0)
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                        retries_used += 1
                        await asyncio.sleep(0.8 * (2**attempt))
                        continue
                    resp.raise_for_status()
                    if len(resp.content) > MAX_RESPONSE_BYTES:
                        raise ValueError("Upstream response exceeded maximum allowed size.")
                    payload = resp.json() if expect_json else resp.text
                    cache_file.write_text(
                        json.dumps({"url": url, "payload": payload}),
                        encoding="utf-8",
                    )
                    return payload
                except Exception as exc:
                    if attempt < max_retries:
                        retries_used += 1
                        await asyncio.sleep(0.8 * (2**attempt))
                        continue
                    self.errors.append(
                        RunError(
                            source=source_name,
                            target=scrub_sensitive_text(url),
                            message=scrub_sensitive_text(str(exc)),
                            retries=retries_used,
                        )
                    )
                    return None
        return None


def filter_boards_by_company(
    boards: list[dict[str, Any]],
    company_filter: list[str] | None,
    max_companies: int,
) -> list[dict[str, Any]]:
    """Select boards matching an optional company name, slug, or domain filter."""
    filters = [f.lower() for f in (company_filter or []) if f.strip()]
    if not filters:
        return boards[:max_companies]
    selected = [
        b
        for b in boards
        if any(
            f in str(b.get("slug", "")).lower()
            or f in str(b.get("name", "")).lower()
            or f in str(b.get("domain", "")).lower()
            for f in filters
        )
    ]
    return selected[:max_companies]


async def gather_board_documents(
    boards: list[dict[str, Any]],
    company_filter: list[str] | None,
    max_companies: int,
    fetcher: Callable[[dict[str, Any]], Awaitable[list[RawDocument]]],
) -> list[RawDocument]:
    """Select matching boards, run async board fetchers concurrently, and flatten documents."""
    selected = filter_boards_by_company(boards, company_filter, max_companies)
    batches = await asyncio.gather(*(fetcher(board) for board in selected))
    return [doc for batch in batches for doc in batch]


def filter_relevant_job_text(title: str, body: str, query: str = "") -> bool:
    """Pre-filter huge boards to supply-chain/manufacturing/planning postings or query matches."""
    if query:
        q = query.lower().strip()
        if q in title.lower() or q in body.lower():
            return True
    t = title.lower()
    title_hits = (
        "supply",
        "material",
        "planner",
        "planning",
        "inventory",
        "procurement",
        "purchasing",
        "buyer",
        "kanban",
        "pfep",
        "production",
        "manufacturing",
        "scheduler",
        "scheduling",
        "warehouse",
        "logistics",
        "operations",
        "erp",
        "mrp",
        "s&op",
        "siop",
        "continuous improvement",
        "lean",
        "quality",
        "sourcing",
    )
    return any(k in t for k in title_hits)


def make_doc_id(source_name: str, unique_key: str) -> str:
    """Create a stable deterministic document ID using SHA-256."""
    digest = hashlib.sha256(f"{source_name}:{unique_key}".encode()).hexdigest()[:14]
    return f"doc_{digest}"


def build_raw_document(
    source_name: str,
    unique_key: str,
    source_type: str,
    company_name: str,
    company_domain: str,
    title: str,
    body_text: str,
    source_url: str,
    location: str = "",
    published_at: str = "",
    naics_code: str = "",
    sic_code: str = "",
    employee_estimate: int | None = None,
) -> RawDocument:
    """Construct a validated RawDocument instance with sanitized external URL."""
    return RawDocument(
        doc_id=make_doc_id(source_name, unique_key),
        source_name=source_name,
        source_type=source_type,  # type: ignore[arg-type]
        company_name=company_name,
        company_domain=company_domain,
        title=title,
        body_text=body_text,
        source_url=sanitize_http_url(source_url),
        location=location,
        published_at=published_at,
        naics_code=naics_code,
        sic_code=sic_code,
        employee_estimate=employee_estimate,
    )


def build_board_job_document(
    source_name: str,
    board: dict[str, Any],
    job_id: Any,
    title: str,
    body_text: str,
    source_url: str,
    location: str = "",
    published_at: str = "",
    company_name_override: str = "",
) -> RawDocument:
    """Build a RawDocument from normalized ATS board metadata and job posting fields."""
    slug = str(board["slug"])
    return build_raw_document(
        source_name=source_name,
        unique_key=f"{slug}:{job_id}",
        source_type="job_posting",
        company_name=company_name_override or str(board.get("name", slug)),
        company_domain=str(board.get("domain", "")),
        title=title,
        body_text=body_text,
        source_url=source_url,
        location=location or str(board.get("location", "")),
        published_at=published_at,
        naics_code=str(board.get("naics", "")),
        employee_estimate=board.get("employees"),
    )
