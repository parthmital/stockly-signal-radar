# Architecture

Purpose: how the code is organised and why. Read when: adding a module, moving code, or changing dependencies between parts.
Last verified: 2026-12-03.

## Overview

Signal Radar runs as a two-process local modular monolith orchestrated by `scripts/dev.mjs`: a FastAPI backend (`backend/app/main.py`) serving REST endpoints and a React 19 Vite frontend (`frontend/src/App.tsx`) proxying `/api` to `127.0.0.1:8000`.

```text
Public APIs (ATS, SEC EDGAR, Google News)
  -> connectors/ (disk-cached fetch + HTML cleaning)
  -> resolution/ (staffing agency filter, ICP check, canonical company merge)
  -> detection/  (direct regex + indirect LLM/frames + cross-posting patterns + verbatim quote check)
  -> scoring/    (strength, confidence, recency, breadth, source diversity, Hot/Warm/Watch tier)
  -> export/ and storage.py (SQLite snapshot, CSV/JSON export, optional webhook)
```

## Module Map

| Module                           | Responsibility                         | Public Entry                                                    | May Depend On                                        |
| -------------------------------- | -------------------------------------- | --------------------------------------------------------------- | ---------------------------------------------------- |
| `backend/app/config.py`          | Settings and YAML loaders              | `get_settings`, `load_yaml_config`                              | Standard library, `pydantic`                         |
| `backend/app/models.py`          | Shared domain schemas                  | `RawDocument`, `SignalMatch`, `ScoredCompany`                   | `pydantic`                                           |
| `backend/app/connectors/`        | Public source fetch and caching        | `fetch_all_sources`, `fetch_single_company_sources`             | `config`, `models`, `httpx`, `bs4`                   |
| `backend/app/resolution/`        | Entity resolution, staffing, ICP       | `CompanyDirectory`, `resolve_staffing_client`, `passes_icp`     | `config`, `models`, `rapidfuzz`                      |
| `backend/app/detection/`         | Direct, indirect, pattern, quote check | `detect_signals_for_document`, `detect_company_pattern_signals` | `config`, `models`, `httpx`                          |
| `backend/app/scoring/`           | Explainable scoring and outreach       | `score_company_matches`                                         | `config`, `models`, `detection.signal_catalog`       |
| `backend/app/export/`            | CSV, JSON, and webhook push            | `export_companies_csv`, `export_companies_json`                 | `models`, `httpx`                                    |
| `backend/app/evaluation/`        | Labeled benchmark precision/recall     | `run_evaluation`                                                | `detection`, `resolution`, `models`                  |
| `backend/app/pipeline_runner.py` | Scan and lookup orchestration          | `execute_scan`, `execute_single_company_lookup`                 | All domain layers, `storage`                         |
| `backend/app/main.py`            | FastAPI HTTP endpoints                 | `app`                                                           | `pipeline_runner`, `export`, `evaluation`, `storage` |

## Dependency Rules

- `connectors`, `resolution`, `detection`, and `scoring` never import `main.py` or `storage.py`.
- All HTTP transport and disk caching live inside `backend/app/connectors/base.py` (`FetchContext`).
- Signal rules and ICP criteria live exclusively in `config/signals.yaml`, `config/icp.yaml`, and `config/sources.yaml`.

## Where New Code Goes

- New job or non-job public source: add one module under `backend/app/connectors/` using `FetchContext` and register it in `backend/app/connectors/registry.py`.
- New buying signal or keyword tweak: edit `config/signals.yaml`.
- New ICP country, NAICS, or staffing rule: edit `config/icp.yaml`.
- New UI control or panel: add a React component under `frontend/src/components/` consuming tokens from `frontend/src/styles/tokens.css`.

## Decisions

- Modular monolith with SQLite over microservices and Postgres: single-command `npm run dev` local startup with zero external database setup. See `RESEARCH.md`.
- Hybrid direct regex plus optional LLM and semantic-frame fallback: runs reproducibly with zero API keys while supporting OpenAI, Gemini, Anthropic, or Ollama when configured.

## Allowed Duplication

- Literal test fixtures in `tests/` and `data/eval/labeled_documents.json` repeat domain phrases intentionally to stay self-contained and falsifiable.

## Growth Signals

- Move SQLite to PostgreSQL with background task workers (`arq` or `celery`) if scheduled daily multi-tenant scans exceed single-process concurrency.
