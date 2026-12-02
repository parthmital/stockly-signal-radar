"""Runs the Signal Radar evaluation benchmark on labeled documents.

Purpose: Compute direct and indirect precision/recall and surface failure cases.
Inputs: data/eval/labeled_documents.json
Outputs: data/eval/evaluation_report.json and stdout metrics summary.
Run: .venv/Scripts/python scripts/run_evaluation.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.evaluation.evaluator import run_evaluation  # noqa: E402


async def main() -> None:
    """Execute evaluation and print direct, indirect, and failure summaries."""
    report = await run_evaluation()
    print(
        f"Documents evaluated: {report['total_documents']} "
        f"(negatives: {report['negative_controls']})"
    )
    print(f"Detector mode: {report['detector_mode']}")
    print(f"ICP filter accuracy: {report['icp_filter_accuracy']:.2%}")
    d = report["direct_metrics"]
    ind = report["indirect_metrics"]
    ov = report["overall_metrics"]
    print(
        f"Direct   -> P={d['precision']:.2%}, R={d['recall']:.2%}, F1={d['f1']:.2%} "
        f"(TP={d['true_positives']}, FP={d['false_positives']}, FN={d['false_negatives']})"
    )
    print(
        f"Indirect -> P={ind['precision']:.2%}, R={ind['recall']:.2%}, F1={ind['f1']:.2%} "
        f"(TP={ind['true_positives']}, FP={ind['false_positives']}, FN={ind['false_negatives']})"
    )
    print(f"Overall  -> P={ov['precision']:.2%}, R={ov['recall']:.2%}, F1={ov['f1']:.2%}")
    print(f"Failure cases ({report['failure_count']}):")
    for fc in report["failure_cases"]:
        print(
            f"  - {fc['doc_id']} ({fc['company_name']}): "
            f"missed={fc['missed_signal_ids']} fp={fc['false_positive_signal_ids']}"
        )


if __name__ == "__main__":
    asyncio.run(main())
