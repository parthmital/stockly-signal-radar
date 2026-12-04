"""Tests for strict verbatim quote verification, direct/indirect detection, and patterns."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.detection.indirect_detector import (
    LlmUsageStats,
    detect_cross_posting_patterns,
)
from app.detection.pipeline import detect_signals_for_document
from app.detection.quote_verifier import verify_quote_in_source
from app.models import RawDocument


def _make_doc(doc_id: str, title: str, body: str, published_at: str = "2026-11-18") -> RawDocument:
    return RawDocument(
        doc_id=doc_id,
        source_name="greenhouse",
        source_type="job_posting",
        company_name="Acme Manufacturing",
        company_domain="acmemfg.com",
        title=title,
        body_text=body,
        source_url="https://boards.greenhouse.io/acme/jobs/1",
        location="Cleveland, OH",
        published_at=published_at,
        naics_code="332710",
        employee_estimate=400,
    )


def test_quote_verifier_rejects_fabricated_quote() -> None:
    """Any quote not present word-for-word in source text must be rejected."""
    src = "Own the morning hot list of short parts for production lines."
    assert verify_quote_in_source("Own the morning hot list of short parts", src) is not None
    assert verify_quote_in_source("Manage daily inventory spreadsheets for plants", src) is None


@pytest.mark.anyio
async def test_direct_and_indirect_signal_detection(monkeypatch) -> None:
    """Direct Kanban and indirect hot-list signals yield verbatim quotes, blocking Jira."""
    monkeypatch.setattr(
        "app.detection.indirect_detector.get_settings",
        lambda: SimpleNamespace(radar_llm_provider="disabled"),
    )
    doc = _make_doc(
        "d1",
        "Materials Planner",
        "Lead our Kanban and PFEP rollout across 3 plants. "
        "Own the morning hot list of short parts for production.",
    )
    usage = LlmUsageStats()
    matches = await detect_signals_for_document(doc, "Acme Manufacturing", "acmemfg.com", usage)
    by_id = {m.signal_id: m for m in matches}

    assert "pfep_or_kanban_implementation" in by_id
    assert by_id["pfep_or_kanban_implementation"].match_type == "direct"
    assert by_id["pfep_or_kanban_implementation"].evidence_quote in f"{doc.title}\n{doc.body_text}"

    assert "manual_daily_shortage_reports" in by_id
    assert by_id["manual_daily_shortage_reports"].match_type == "indirect"
    assert by_id["manual_daily_shortage_reports"].evidence_quote in f"{doc.title}\n{doc.body_text}"


@pytest.mark.anyio
async def test_negative_exclusions_block_software_kanban_and_labor_shortage(monkeypatch) -> None:
    """Software Jira Kanban and labor shortage must not trigger manufacturing signals."""
    monkeypatch.setattr(
        "app.detection.indirect_detector.get_settings",
        lambda: SimpleNamespace(radar_llm_provider="disabled"),
    )
    doc = _make_doc(
        "d2",
        "Engineering Lead",
        "Manage Jira Kanban board for software sprint tickets and mitigate "
        "labor shortage in recruiting.",
    )
    usage = LlmUsageStats()
    matches = await detect_signals_for_document(doc, "Acme Manufacturing", "acmemfg.com", usage)
    signal_ids = {m.signal_id for m in matches}
    assert "pfep_or_kanban_implementation" not in signal_ids
    assert "material_shortages_disrupt_production" not in signal_ids


def test_cross_posting_pattern_detects_multiple_or_aged_planners() -> None:
    """Concurrent planner roles or an aged planner role trigger planner hiring difficulty."""
    now = datetime(2026, 12, 1, tzinfo=UTC)
    fresh_date = (now - timedelta(days=5)).strftime("%Y-%m-%d")
    old_date = (now - timedelta(days=95)).strftime("%Y-%m-%d")

    single_fresh = [_make_doc("p1", "Material Planner", "Manage MRP.", published_at=fresh_date)]
    assert (
        detect_cross_posting_patterns(
            single_fresh, "Acme Manufacturing", "acmemfg.com", reference_now=now
        )
        == []
    )

    multi_docs = [
        _make_doc("p1", "Material Planner", "Manage MRP.", published_at=fresh_date),
        _make_doc("p2", "Production Planner", "Manage scheduling.", published_at=fresh_date),
    ]
    multi_res = detect_cross_posting_patterns(
        multi_docs, "Acme Manufacturing", "acmemfg.com", reference_now=now
    )
    assert len(multi_res) == 1
    assert multi_res[0].signal_id == "difficulty_hiring_experienced_planners"

    aged_docs = [_make_doc("p3", "Supply Planner", "Manage MRP.", published_at=old_date)]
    aged_res = detect_cross_posting_patterns(
        aged_docs, "Acme Manufacturing", "acmemfg.com", reference_now=now
    )
    assert len(aged_res) == 1
    assert "95+" in aged_res[0].reason
