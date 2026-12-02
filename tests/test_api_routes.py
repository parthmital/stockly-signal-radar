"""Integration tests for FastAPI endpoints using an isolated SQLite store."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app import main as api_main
from app.models import RunLog, SignalMatch
from app.scoring.scorer import score_company_matches
from app.storage import RadarStorage


def test_api_endpoints_serve_companies_drilldown_and_exports(tmp_path: Path, monkeypatch) -> None:
    """Companies, drill-down, run logs, config, and CSV/JSON exports behave consistently."""
    db_file = tmp_path / "test_radar.db"
    monkeypatch.setattr(api_main, "RadarStorage", lambda: RadarStorage(db_path=db_file))

    store = RadarStorage(db_path=db_file)
    match = SignalMatch(
        match_id="m_api_1",
        company="Rocket Lab",
        canonical_company="Rocket Lab",
        domain="rocketlabusa.com",
        signal_id="pfep_or_kanban_implementation",
        signal_name="PFEP or Kanban implementation",
        strength="Very high",
        match_type="direct",
        evidence_quote="Lead our Kanban and PFEP rollout across production lines.",
        source_type="job_posting",
        source_name="greenhouse",
        source_url="https://boards.greenhouse.io/rocketlab/jobs/1",
        published_at="2026-11-25",
        confidence=0.92,
        reason="Direct mention.",
        stockly_alignment=["ERP Write-Back & Optimization"],
        doc_id="doc_1",
    )
    co = score_company_matches(
        "co_rocket_lab", "Rocket Lab", "rocketlabusa.com", "Long Beach, CA", "336414", 1800, [match]
    )
    co.rank = 1
    run = RunLog(
        run_id="run_test_1",
        mode="on_demand",
        status="completed",
        sources_hit=["greenhouse"],
        documents_fetched=10,
        documents_after_icp=8,
        matches_found=1,
        companies_ranked=1,
    )
    store.save_run(run, [co])

    client = TestClient(api_main.app)
    assert client.get("/api/health").status_code == 200
    assert len(client.get("/api/config/signals").json()["signals"]) == 15

    companies_resp = client.get("/api/companies", params={"tier": co.tier})
    assert companies_resp.status_code == 200
    assert len(companies_resp.json()) == 1

    detail_resp = client.get("/api/companies/co_rocket_lab")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["matches"][0]["signal_id"] == "pfep_or_kanban_implementation"

    csv_resp = client.get("/api/export/csv")
    assert csv_resp.status_code == 200
    assert "Rocket Lab" in csv_resp.text

    json_resp = client.get("/api/export/json")
    assert json_resp.status_code == 200
    assert "rocketlabusa.com" in json_resp.text
