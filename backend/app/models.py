"""Domain models shared across connectors, detection, resolution, scoring, and API."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ALLOWED_SOURCES = (
    "greenhouse",
    "lever",
    "ashby",
    "smartrecruiters",
    "sec_edgar",
    "google_news",
)

SignalStrength = Literal["Very high", "High", "Medium-high", "Conditional", "Low"]
MatchType = Literal["direct", "indirect"]
Tier = Literal["Hot", "Warm", "Watch"]
SourceType = Literal["job_posting", "sec_filing", "news"]


class RawDocument(BaseModel):
    """Normalized document fetched from a public source and cached on disk."""

    doc_id: str
    source_name: str
    source_type: SourceType
    company_name: str
    company_domain: str = ""
    title: str
    body_text: str
    source_url: str
    location: str = ""
    published_at: str = ""
    naics_code: str = ""
    sic_code: str = ""
    employee_estimate: int | None = None
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class SignalMatch(BaseModel):
    """Single verified buying-signal match tied to a word-for-word quote."""

    match_id: str
    company: str
    canonical_company: str
    domain: str
    signal_id: str
    signal_name: str
    strength: SignalStrength
    match_type: MatchType
    evidence_quote: str
    source_type: SourceType
    source_name: str
    source_url: str
    published_at: str
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    stockly_alignment: list[str]
    doc_id: str


class ScoreContribution(BaseModel):
    """Per-signal contribution entry for transparent score explainability."""

    signal_id: str
    signal_name: str
    strength: SignalStrength
    match_type: MatchType
    base_weight: float
    confidence: float
    recency_factor: float
    repeat_multiplier: float
    effective_points: float
    source_types: list[str]


class ScoreBreakdown(BaseModel):
    """Full arithmetic breakdown explaining how a company score and tier were computed."""

    signal_points_sum: float
    source_diversity_multiplier: float
    corroboration_bonus: float
    breadth_count: int
    distinct_source_types: list[str]
    has_high_or_very_high: bool
    tier_rule_note: str
    contributions: list[ScoreContribution]


class ScoredCompany(BaseModel):
    """Ranked manufacturing account with aggregated signals, score breakdown, and sales hand-off."""

    rank: int = 0
    company_id: str
    company: str
    domain: str
    location: str
    naics_code: str = ""
    industry_label: str = "Manufacturing"
    employee_range: str = "50-5,000"
    score: float
    tier: Tier
    signal_count: int
    distinct_signal_count: int
    top_signals: list[str]
    matched_stockly_modules: list[str]
    date_last_seen: str
    likely_buyer_persona: str
    outreach_angle: str
    score_breakdown: ScoreBreakdown
    matches: list[SignalMatch]


class RunError(BaseModel):
    """Structured error recorded during a connector or detection step."""

    source: str
    target: str
    message: str
    retries: int = 0


class RunLog(BaseModel):
    """Observability record for a single Signal Radar scan."""

    run_id: str
    mode: Literal["on_demand", "single_company", "scheduled"]
    status: Literal["running", "completed", "failed"]
    started_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    finished_at: str = ""
    query: str = ""
    region: str = "US"
    sources_hit: list[str] = Field(default_factory=list)
    documents_fetched: int = 0
    documents_cached_hits: int = 0
    documents_after_icp: int = 0
    staffing_dropped: int = 0
    staffing_resolved: int = 0
    matches_found: int = 0
    companies_ranked: int = 0
    llm_mode: str = "semantic_frame_fallback"
    llm_tokens_input: int = 0
    llm_tokens_output: int = 0
    llm_cost_usd: float = 0.0
    cost_per_100_docs_usd: float = 0.0
    errors: list[RunError] = Field(default_factory=list)


class ScanRequest(BaseModel):
    """Request payload to start an on-demand or single-company Signal Radar scan."""

    query: str = Field(default="", max_length=200)
    region: str = Field(default="US", max_length=32)
    company_filter: list[str] = Field(default_factory=list, max_length=50)
    sources: list[str] = Field(default_factory=lambda: list(ALLOWED_SOURCES))
    use_cache: bool = True
    max_companies_per_source: int = Field(default=30, ge=1, le=100)

    @field_validator("sources")
    @classmethod
    def validate_sources(cls, values: list[str]) -> list[str]:
        """Accept only registered connector source identifiers."""
        cleaned = [s.strip().lower() for s in values if s.strip()]
        invalid = [s for s in cleaned if s not in ALLOWED_SOURCES]
        if invalid:
            raise ValueError(f"Unsupported source names: {', '.join(invalid)}")
        if not cleaned:
            raise ValueError("Select at least one public source.")
        return cleaned


class SingleCompanyLookupRequest(BaseModel):
    """Request payload for single-company domain/name signal lookup."""

    domain_or_name: str = Field(max_length=160)
    use_cache: bool = True


class WebhookPushRequest(BaseModel):
    """Target webhook URL for CRM sync."""

    webhook_url: str = Field(default="", max_length=512)
    tier_filter: str = Field(default="", max_length=32)
