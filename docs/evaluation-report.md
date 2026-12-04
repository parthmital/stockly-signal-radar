# Evaluation Report

Purpose: benchmark precision, recall, ICP filter accuracy, and failure-case analysis on hand-labeled documents. Read when: tuning detection rules, evaluating LLM vs fallback performance, or reviewing signal quality.
Last verified: 2026-12-04.

## Benchmark Dataset

- Dataset path: `data/eval/labeled_documents.json`
- Report output: `data/eval/evaluation_report.json`
- Total hand-labeled documents: `44` across `job_posting`, `sec_filing`, and `news`
- Negative controls: `13` (unattributed staffing agencies, pure SaaS, non-US manufacturing, out-of-band headcounts, software Jira Kanban false friends, labor-shortage false friends, and non-supply manufacturing roles)

## Metrics

Measured with `.venv/Scripts/python scripts/run_evaluation.py` in `semantic_frame_fallback` mode:

| Segment                   | True Positives | False Positives | False Negatives | Precision | Recall |     F1 |
| ------------------------- | -------------: | --------------: | --------------: | --------: | -----: | -----: |
| Direct signals            |             31 |               6 |               1 |    83.78% | 96.88% | 89.86% |
| Indirect signals          |             26 |               1 |               8 |    96.30% | 76.47% | 85.25% |
| Overall (signal ID match) |             63 |               1 |               3 |    98.44% | 95.45% | 96.92% |

- ICP and staffing filter accuracy: `100.00%` (44 / 44 documents).
- Note on direct vs indirect boundary: 5 ground-truth indirect phrases were promoted to `direct` by our explicit regex patterns, which reduces per-segment direct precision (`83.78%`) and indirect recall (`76.47%`) while overall signal identification stays at `98.44%` precision and `95.45%` recall.

## Failure Cases and Root Causes

1. **`eval_26` (`Delta Staffing Solutions` resolved to `Wolverine Hydraulics`)**
   - **What happened**: Staffing client resolution succeeded (`Wolverine Hydraulics`), and `manual_daily_shortage_reports` was detected, but `pfep_or_kanban_implementation` was missed.
   - **Why**: The text reads `"manage Kanban replenishment"`. In `config/signals.yaml`, `kanban` followed by `manage` was permitted, whereas `manage` preceding `kanban` was missing from the verb-before-noun alternation.
2. **`eval_41` (`Boreal Marine Fabrication`, SEC 10-Q)**
   - **What happened**: Missed `inventory_reduction_mandate` (indirect).
   - **Why**: The filing states `"dedicating extra warehouse bays to hold extra raw aluminum plates because inbound mill shipments arrive unpredictably, tying up quarterly cash flow"`. Without explicit `"working capital"` or `"inventory turns"` terminology, the sentence-frame detector cannot infer cash-flow tie-up without an LLM pass.
3. **`eval_42` (`Crestview Metalworks`, News)**
   - **What happened**: False positive for `manual_daily_shortage_reports`.
   - **Why**: The headline reads `"How Crestview Metalworks eliminated daily shortage spreadsheets two years ago"`. Deterministic patterns match `"daily shortage spreadsheets"` without temporal negation (`"eliminated ... two years ago"`).
4. **`eval_43` (`Harbor Valve & Pump Inc.`, Job posting)**
   - **What happened**: Missed `manual_daily_shortage_reports` (indirect).
   - **Why**: The workflow is split across two sentences (`"Export open work order tables every morning at 6 AM. Distribute red-flag part lists to assembly supervisors before shift huddle."`). Sentence-level co-occurrence misses cross-sentence context.
