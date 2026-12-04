"""Evaluation harness computing direct and indirect precision/recall on labeled documents."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.config import REPO_ROOT, get_settings
from app.detection.indirect_detector import LlmUsageStats
from app.detection.pipeline import detect_signals_for_document
from app.detection.signal_catalog import get_signal_catalog
from app.models import MatchType, RawDocument, SourceType
from app.resolution.company_resolver import resolve_staffing_client
from app.resolution.icp_filter import passes_icp

DEFAULT_EVAL_DATASET_PATH = REPO_ROOT / "data" / "eval" / "labeled_documents.json"
DEFAULT_EVAL_REPORT_PATH = REPO_ROOT / "data" / "eval" / "evaluation_report.json"


class LabeledExpectedSignal(BaseModel):
    """Single gold-standard label inside an evaluation document."""

    signal_id: str
    match_type: MatchType


class LabeledDocument(BaseModel):
    """Hand-labeled evaluation fixture covering positives and negative controls."""

    doc_id: str
    source_name: str
    source_type: SourceType
    company_name: str
    company_domain: str = ""
    title: str
    body_text: str
    source_url: str
    location: str = "United States"
    published_at: str = "2026-11-18"
    naics_code: str = ""
    sic_code: str = ""
    employee_estimate: int | None = 400
    is_icp_expected: bool = True
    expected_signals: list[LabeledExpectedSignal] = Field(default_factory=list)
    notes: str = ""


def _compute_pr(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 1.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 1.0
    f1 = (
        round(2 * precision * recall / (precision + recall), 4) if (precision + recall) > 0 else 0.0
    )
    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


async def run_evaluation(
    dataset_path: Path = DEFAULT_EVAL_DATASET_PATH,
    report_path: Path = DEFAULT_EVAL_REPORT_PATH,
) -> dict[str, Any]:
    """Evaluate direct and indirect detection separately against labeled_documents.json."""
    raw_items = json.loads(dataset_path.read_text(encoding="utf-8"))
    fixtures = [LabeledDocument.model_validate(item) for item in raw_items]
    catalog = get_signal_catalog()
    usage = LlmUsageStats()

    counts: dict[str, dict[str, int]] = {
        "direct": {"tp": 0, "fp": 0, "fn": 0},
        "indirect": {"tp": 0, "fp": 0, "fn": 0},
        "overall": {"tp": 0, "fp": 0, "fn": 0},
    }
    icp_correct = 0
    failure_cases: list[dict[str, Any]] = []
    per_doc_results: list[dict[str, Any]] = []

    async with httpx.AsyncClient() as client:
        sem = asyncio.Semaphore(max(1, get_settings().max_concurrent_requests))
        prepared: list[tuple[LabeledDocument, RawDocument, bool]] = []
        for fx in fixtures:
            raw_doc = RawDocument(
                doc_id=fx.doc_id,
                source_name=fx.source_name,
                source_type=fx.source_type,
                company_name=fx.company_name,
                company_domain=fx.company_domain,
                title=fx.title,
                body_text=fx.body_text,
                source_url=fx.source_url,
                location=fx.location,
                published_at=fx.published_at,
                naics_code=fx.naics_code,
                sic_code=fx.sic_code,
                employee_estimate=fx.employee_estimate,
            )

            keep, resolved_name = resolve_staffing_client(raw_doc)
            if keep and resolved_name != raw_doc.company_name:
                raw_doc = raw_doc.model_copy(update={"company_name": resolved_name})
            icp_ok, _ = passes_icp(raw_doc, region="US") if keep else (False, "staffing_dropped")
            if icp_ok == fx.is_icp_expected:
                icp_correct += 1
            prepared.append((fx, raw_doc, icp_ok))

        async def _eval_one(
            fx_item: LabeledDocument, doc_item: RawDocument, is_icp: bool
        ) -> list[Any]:
            if not is_icp:
                return []
            async with sem:
                return await detect_signals_for_document(
                    doc=doc_item,
                    canonical_company=doc_item.company_name,
                    domain=fx_item.company_domain,
                    usage=usage,
                    catalog=catalog,
                    client=client,
                )

        all_predictions = await asyncio.gather(
            *(_eval_one(fx, raw_doc, icp_ok) for fx, raw_doc, icp_ok in prepared)
        )

        for (fx, _raw_doc, icp_ok), predicted_matches in zip(
            prepared, all_predictions, strict=True
        ):

            expected_by_sig = {e.signal_id: e.match_type for e in fx.expected_signals}
            pred_by_sig = {m.signal_id: m for m in predicted_matches}

            # Evaluate direct & indirect separately by signal_id + match_type
            for sig_id, exp_type in expected_by_sig.items():
                pred = pred_by_sig.get(sig_id)
                if pred is not None:
                    counts["overall"]["tp"] += 1
                    if pred.match_type == exp_type:
                        counts[exp_type]["tp"] += 1
                    else:
                        # Detected under the opposite match_type
                        counts[exp_type]["fn"] += 1
                        counts[pred.match_type]["fp"] += 1
                else:
                    counts["overall"]["fn"] += 1
                    counts[exp_type]["fn"] += 1

            for sig_id, pred in pred_by_sig.items():
                if sig_id not in expected_by_sig:
                    counts["overall"]["fp"] += 1
                    counts[pred.match_type]["fp"] += 1

            missed = [s for s in expected_by_sig if s not in pred_by_sig]
            spurious = [s for s in pred_by_sig if s not in expected_by_sig]
            if missed or spurious or (icp_ok != fx.is_icp_expected):
                failure_cases.append(
                    {
                        "doc_id": fx.doc_id,
                        "company_name": fx.company_name,
                        "title": fx.title,
                        "expected_icp": fx.is_icp_expected,
                        "predicted_icp": icp_ok,
                        "expected_signals": [e.model_dump() for e in fx.expected_signals],
                        "predicted_signals": [
                            {
                                "signal_id": m.signal_id,
                                "match_type": m.match_type,
                                "quote": m.evidence_quote,
                            }
                            for m in predicted_matches
                        ],
                        "missed_signal_ids": missed,
                        "false_positive_signal_ids": spurious,
                        "notes": fx.notes,
                    }
                )

            per_doc_results.append(
                {
                    "doc_id": fx.doc_id,
                    "company": fx.company_name,
                    "expected_count": len(fx.expected_signals),
                    "predicted_count": len(predicted_matches),
                    "icp_match": icp_ok == fx.is_icp_expected,
                }
            )

    negative_count = sum(1 for f in fixtures if not f.expected_signals)
    report = {
        "total_documents": len(fixtures),
        "negative_controls": negative_count,
        "detector_mode": usage.mode,
        "icp_filter_accuracy": round(icp_correct / max(1, len(fixtures)), 4),
        "direct_metrics": _compute_pr(**counts["direct"]),
        "indirect_metrics": _compute_pr(**counts["indirect"]),
        "overall_metrics": _compute_pr(**counts["overall"]),
        "failure_count": len(failure_cases),
        "failure_cases": failure_cases,
        "per_document_summary": per_doc_results,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
