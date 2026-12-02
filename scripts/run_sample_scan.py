"""Runs a full live Signal Radar scan and exports ranked CSV and JSON outputs.

Purpose: Execute end-to-end live pipeline across job boards, SEC EDGAR, and Google News RSS.
Inputs: Uses config/sources.yaml, config/signals.yaml, and config/icp.yaml.
Outputs: Writes exports/sample_signal_radar.csv, sample_signal_radar.json, and data/radar.db.
Run: .venv/Scripts/python scripts/run_sample_scan.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.export.exporter import export_companies_csv, export_companies_json  # noqa: E402
from app.models import ScanRequest  # noqa: E402
from app.pipeline_runner import execute_scan  # noqa: E402
from app.storage import RadarStorage  # noqa: E402


async def main() -> None:
    """Run live Signal Radar scan and verify sample-run criteria."""
    storage = RadarStorage()
    request = ScanRequest(
        query="",
        region="US",
        use_cache=True,
        max_companies_per_source=40,
    )
    print("Starting live Signal Radar scan across public ATS, SEC EDGAR, and Google News...")
    run_log, companies = await execute_scan(request, storage=storage, persist=True)

    exports_dir = REPO_ROOT / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    csv_path = exports_dir / "sample_signal_radar.csv"
    json_path = exports_dir / "sample_signal_radar.json"
    run_path = exports_dir / "sample_run_log.json"

    csv_path.write_text(export_companies_csv(companies), encoding="utf-8")
    json_path.write_text(export_companies_json(companies), encoding="utf-8")
    run_path.write_text(json.dumps(run_log.model_dump(), indent=2), encoding="utf-8")

    strong_companies = [
        c for c in companies if any(m.strength in ("Very high", "High") for m in c.matches)
    ]
    print(f"Run ID: {run_log.run_id} ({run_log.status})")
    print(f"Sources hit: {', '.join(run_log.sources_hit)}")
    print(
        f"Documents fetched: {run_log.documents_fetched} "
        f"(cache hits: {run_log.documents_cached_hits}, after ICP: {run_log.documents_after_icp})"
    )
    print(
        f"Staffing dropped: {run_log.staffing_dropped}, "
        f"resolved to client: {run_log.staffing_resolved}"
    )
    print(
        f"Signals matched: {run_log.matches_found}, "
        f"ranked companies: {run_log.companies_ranked}, "
        f"with Very high/High signal: {len(strong_companies)}"
    )
    print(f"Detector mode: {run_log.llm_mode}, errors: {len(run_log.errors)}")
    print(f"Exported CSV to {csv_path}")

    for co in companies[:12]:
        print(
            f"  #{co.rank} {co.company} [{co.tier}] score={co.score} "
            f"signals={co.distinct_signal_count}/{co.signal_count} "
            f"sources={','.join(co.score_breakdown.distinct_source_types)}"
        )


if __name__ == "__main__":
    asyncio.run(main())
