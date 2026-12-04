"""FastAPI entrypoint exposing Signal Radar scan, company lookup, export, and eval APIs."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Annotated, Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings, load_yaml_config, validate_startup_settings
from app.evaluation.evaluator import DEFAULT_EVAL_REPORT_PATH, run_evaluation
from app.export.exporter import (
    export_companies_csv,
    export_companies_json,
    push_companies_to_webhook,
)
from app.models import (
    RunLog,
    ScanRequest,
    ScoredCompany,
    SingleCompanyLookupRequest,
    WebhookPushRequest,
)
from app.pipeline_runner import execute_scan, execute_single_company_lookup
from app.storage import RadarStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("signal_radar.api")
_SCAN_LOCK = asyncio.Lock()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate configuration and initialize directories on application startup."""
    validate_startup_settings()
    yield


app = FastAPI(
    title="Stockly Signal Radar API",
    version="0.1.0",
    description="AI-powered buying-signal intelligence for Stockly by Analytos Labs.",
    lifespan=lifespan,
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Apply hardened HTTP security headers on every API response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)


def _company_filter_params(
    tier: str = Query(default="", max_length=32),
    signal: str = Query(default="", max_length=80),
    source: str = Query(default="", max_length=64),
    search: str = Query(default="", max_length=160),
) -> dict[str, str]:
    return {"tier": tier, "signal": signal, "source": source, "search": search}


CompanyFilters = Annotated[dict[str, str], Depends(_company_filter_params)]


def _filter_companies(
    companies: list[ScoredCompany],
    tier: str = "",
    signal: str = "",
    source: str = "",
    search: str = "",
) -> list[ScoredCompany]:
    filtered = companies
    if tier:
        t_low = tier.strip().lower()
        filtered = [c for c in filtered if c.tier.lower() == t_low]
    if signal:
        s_low = signal.strip().lower()
        filtered = [
            c
            for c in filtered
            if any(
                m.signal_id.lower() == s_low or s_low in m.signal_name.lower() for m in c.matches
            )
        ]
    if source:
        src_low = source.strip().lower()
        filtered = [
            c
            for c in filtered
            if any(
                m.source_type.lower() == src_low or m.source_name.lower() == src_low
                for m in c.matches
            )
        ]
    if search:
        q = search.strip().lower()
        filtered = [
            c
            for c in filtered
            if q in c.company.lower()
            or q in c.domain.lower()
            or q in c.location.lower()
            or any(q in m.evidence_quote.lower() for m in c.matches)
        ]
    return filtered


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok", "service": "stockly-signal-radar"}


@app.post("/api/scans")
async def start_scan(request: ScanRequest) -> dict[str, Any]:
    """Execute an on-demand Signal Radar scan and persist ranked companies."""
    if _SCAN_LOCK.locked():
        raise HTTPException(status_code=409, detail="A scan is already running.")
    async with _SCAN_LOCK:
        storage = RadarStorage()
        run_log, companies = await execute_scan(request, storage=storage, persist=True)
        return {"run": run_log.model_dump(), "companies": [c.model_dump() for c in companies]}


@app.post("/api/lookup")
async def lookup_single_company(request: SingleCompanyLookupRequest) -> dict[str, Any]:
    """Scan a single company by domain or name without overwriting the main ranked table."""
    if not request.domain_or_name.strip():
        raise HTTPException(status_code=400, detail="Company domain or name is required.")
    if _SCAN_LOCK.locked():
        raise HTTPException(status_code=409, detail="A scan is already running.")
    async with _SCAN_LOCK:
        storage = RadarStorage()
        run_log, companies = await execute_single_company_lookup(
            domain_or_name=request.domain_or_name.strip(),
            use_cache=request.use_cache,
            storage=storage,
        )
        return {"run": run_log.model_dump(), "companies": [c.model_dump() for c in companies]}


@app.get("/api/runs", response_model=list[RunLog])
def list_runs(limit: int = Query(default=15, ge=1, le=100)) -> list[RunLog]:
    """List recent Signal Radar scan logs."""
    return RadarStorage().list_runs(limit=limit)


@app.get("/api/runs/{run_id}", response_model=RunLog)
def get_run(run_id: str) -> RunLog:
    """Fetch a single run log by ID."""
    run = RadarStorage().get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run log not found.")
    return run


@app.get("/api/companies", response_model=list[ScoredCompany])
def list_companies(filters: CompanyFilters) -> list[ScoredCompany]:
    """Return ranked companies filtered by tier, signal ID, source, or search text."""
    return _filter_companies(RadarStorage().list_companies(), **filters)


@app.get("/api/companies/{company_id}", response_model=ScoredCompany)
def get_company(company_id: str) -> ScoredCompany:
    """Return full drill-down evidence and score breakdown for one company."""
    company = RadarStorage().get_company(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found.")
    return company


@app.get("/api/export/csv")
def export_csv(filters: CompanyFilters) -> PlainTextResponse:
    """Export filtered ranked companies to CSV."""
    companies = _filter_companies(RadarStorage().list_companies(), **filters)
    csv_body = export_companies_csv(companies)
    return PlainTextResponse(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="stockly-signal-radar.csv"'},
    )


@app.get("/api/export/json")
def export_json(filters: CompanyFilters) -> PlainTextResponse:
    """Export filtered ranked companies with full match evidence to JSON."""
    companies = _filter_companies(RadarStorage().list_companies(), **filters)
    json_body = export_companies_json(companies)
    return PlainTextResponse(
        content=json_body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="stockly-signal-radar.json"'},
    )


@app.post("/api/export/webhook")
async def export_webhook(payload: WebhookPushRequest) -> dict[str, Any]:
    """Push ranked companies to a validated HTTPS CRM webhook."""
    settings = get_settings()
    target = payload.webhook_url.strip() or settings.radar_crm_webhook_url
    if not target:
        raise HTTPException(status_code=400, detail="No webhook URL provided or configured.")
    companies = _filter_companies(RadarStorage().list_companies(), tier=payload.tier_filter)
    try:
        return await push_companies_to_webhook(target, companies)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        logger.warning("Webhook delivery failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Webhook delivery failed.") from exc


@app.get("/api/evaluation")
def get_evaluation_report() -> dict[str, Any]:
    """Return the latest committed evaluation report JSON."""
    if not DEFAULT_EVAL_REPORT_PATH.exists():
        raise HTTPException(status_code=404, detail="Evaluation report has not been generated yet.")
    return json.loads(DEFAULT_EVAL_REPORT_PATH.read_text(encoding="utf-8"))


@app.post("/api/evaluation/run")
async def trigger_evaluation() -> dict[str, Any]:
    """Re-run evaluation metrics against the hand-labeled benchmark dataset."""
    return await run_evaluation()


@app.get("/api/config/signals")
def get_signals_config() -> dict[str, Any]:
    """Expose signal definitions from config/signals.yaml."""
    raw = load_yaml_config("signals.yaml")
    return {
        "version": raw.get("version"),
        "strength_weights": raw.get("strength_weights", {}),
        "signals": [
            {
                "id": s["id"],
                "name": s["name"],
                "strength": s["strength"],
                "stockly_modules": s.get("stockly_modules", []),
                "buyer_personas": s.get("buyer_personas", []),
            }
            for s in raw.get("signals", [])
        ],
    }


@app.get("/api/config/icp")
def get_icp_config() -> dict[str, Any]:
    """Expose ICP and scoring rules from config/icp.yaml."""
    return load_yaml_config("icp.yaml")
