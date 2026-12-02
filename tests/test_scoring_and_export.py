"""Tests for explainable scoring invariants, tier caps, and safe CSV export."""

from __future__ import annotations

from datetime import UTC, datetime

from app.export.exporter import export_companies_csv, sanitize_csv_cell
from app.models import SignalMatch
from app.scoring.scorer import score_company_matches


def _match(
    match_id: str,
    signal_id: str,
    signal_name: str,
    strength: str,
    source_type: str = "job_posting",
    published_at: str = "2026-11-28",
    doc_id: str = "doc1",
) -> SignalMatch:
    return SignalMatch(
        match_id=match_id,
        company="Acme Manufacturing",
        canonical_company="Acme Manufacturing",
        domain="acmemfg.com",
        signal_id=signal_id,
        signal_name=signal_name,
        strength=strength,  # type: ignore[arg-type]
        match_type="direct",
        evidence_quote="Example verbatim evidence quote from source.",
        source_type=source_type,  # type: ignore[arg-type]
        source_name="greenhouse" if source_type == "job_posting" else "sec_edgar",
        source_url="https://example.com/1",
        published_at=published_at,
        confidence=0.9,
        reason="Test match.",
        stockly_alignment=["AI Control Tower"],
        doc_id=doc_id,
    )


def test_conditional_and_low_signals_never_reach_hot_tier() -> None:
    """Companies with only Conditional or Low signals are capped below Hot even at high scores."""
    now = datetime(2026, 12, 1, tzinfo=UTC)
    many_low = [
        _match(f"m{i}", "erp_modernization", "ERP modernization", "Conditional", doc_id=f"d{i}")
        for i in range(10)
    ] + [_match("m_ai", "corporate_ai_initiative", "Corporate AI initiative", "Low", doc_id="d99")]
    scored = score_company_matches(
        company_id="co_test",
        company_name="Acme Manufacturing",
        domain="acmemfg.com",
        location="Cleveland, OH",
        naics_code="332710",
        employee_estimate=400,
        matches=many_low,
        reference_now=now,
    )
    assert scored.tier != "Hot"
    assert scored.tier == "Watch" or scored.tier == "Warm"


def test_breadth_and_source_diversity_beat_repeated_single_signal() -> None:
    """Distinct signals and multi-source confirmation outscore repeating one signal."""
    now = datetime(2026, 12, 1, tzinfo=UTC)
    repeated = [
        _match(
            f"r{i}",
            "manual_daily_shortage_reports",
            "Manual daily shortage reports",
            "High",
            doc_id=f"dr{i}",
        )
        for i in range(3)
    ]
    diverse = [
        _match(
            "d1",
            "manual_daily_shortage_reports",
            "Manual daily shortage reports",
            "High",
            source_type="job_posting",
            doc_id="dd1",
        ),
        _match(
            "d2",
            "manual_daily_shortage_reports",
            "Manual daily shortage reports",
            "High",
            source_type="sec_filing",
            doc_id="dd2",
        ),
        _match(
            "d3",
            "pfep_or_kanban_implementation",
            "PFEP or Kanban implementation",
            "Very high",
            source_type="job_posting",
            doc_id="dd3",
        ),
    ]
    rep_scored = score_company_matches(
        "co_r", "Rep Co", "rep.com", "OH", "332710", 300, repeated, reference_now=now
    )
    div_scored = score_company_matches(
        "co_d", "Div Co", "div.com", "OH", "332710", 300, diverse, reference_now=now
    )
    assert div_scored.score > rep_scored.score
    assert div_scored.score_breakdown.corroboration_bonus > 0


def test_csv_sanitization_neutralizes_formula_injection() -> None:
    """Cells beginning with spreadsheet formula characters are prefixed safely."""
    assert sanitize_csv_cell('=HYPERLINK("http://evil")').startswith("'=")
    assert sanitize_csv_cell("+cmd|'/C calc'!A0").startswith("'+")
    assert sanitize_csv_cell("Normal Manufacturing Inc.") == "Normal Manufacturing Inc."

    now = datetime(2026, 12, 1, tzinfo=UTC)
    co = score_company_matches(
        "co_1",
        "=EvilMfg",
        "evil.com",
        "OH",
        "332710",
        300,
        [_match("m1", "pfep_or_kanban_implementation", "PFEP or Kanban", "Very high")],
        reference_now=now,
    )
    co.rank = 1
    csv_out = export_companies_csv([co])
    assert "'=EvilMfg" in csv_out
