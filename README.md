# Stockly Signal Radar

Signal Radar is a buying-signal intelligence workbench built for Stockly by Analytos Labs. It scans public US manufacturing job boards, SEC EDGAR filings, and Google News RSS feeds, detects direct and indirect inventory or supply-planning pain backed by verbatim quotes, resolves and filters companies to the manufacturing ICP, and ranks accounts with explainable scores and sales hand-off angles.

## Table of Contents

- [Screenshots](#screenshots)
- [Quick Start](#quick-start)
- [Tech Stack](#tech-stack)
- [Structure](#structure)
- [How to Add a Source](#how-to-add-a-source)
- [How to Add or Edit a Signal](#how-to-add-or-edit-a-signal)
- [Scoring Logic](#scoring-logic)
- [Cost Per 100 Documents](#cost-per-100-documents)
- [Sample Run and Evaluation](#sample-run-and-evaluation)
- [API](#api)
- [Scripts](#scripts)
- [Environment Variables](#environment-variables)
- [Troubleshooting](#troubleshooting)
- [Known Limitations](#known-limitations)
- [Documentation](#documentation)

## Screenshots

| Screen            | 375px                                                                    | 768px                                                                    | 1440px                                                                     |
| ----------------- | ------------------------------------------------------------------------ | ------------------------------------------------------------------------ | -------------------------------------------------------------------------- |
| Accounts, light   | ![Accounts, light, 375px](docs/screenshots/accounts-375px-light.png)     | ![Accounts, light, 768px](docs/screenshots/accounts-768px-light.png)     | ![Accounts, light, 1440px](docs/screenshots/accounts-1440px-light.png)     |
| Accounts, dark    | ![Accounts, dark, 375px](docs/screenshots/accounts-375px-dark.png)       | ![Accounts, dark, 768px](docs/screenshots/accounts-768px-dark.png)       | ![Accounts, dark, 1440px](docs/screenshots/accounts-1440px-dark.png)       |
| Run logs, light   | ![Run logs, light, 375px](docs/screenshots/logs-375px-light.png)         | ![Run logs, light, 768px](docs/screenshots/logs-768px-light.png)         | ![Run logs, light, 1440px](docs/screenshots/logs-1440px-light.png)         |
| Run logs, dark    | ![Run logs, dark, 375px](docs/screenshots/logs-375px-dark.png)           | ![Run logs, dark, 768px](docs/screenshots/logs-768px-dark.png)           | ![Run logs, dark, 1440px](docs/screenshots/logs-1440px-dark.png)           |
| Evaluation, light | ![Evaluation, light, 375px](docs/screenshots/evaluation-375px-light.png) | ![Evaluation, light, 768px](docs/screenshots/evaluation-768px-light.png) | ![Evaluation, light, 1440px](docs/screenshots/evaluation-1440px-light.png) |
| Evaluation, dark  | ![Evaluation, dark, 375px](docs/screenshots/evaluation-375px-dark.png)   | ![Evaluation, dark, 768px](docs/screenshots/evaluation-768px-dark.png)   | ![Evaluation, dark, 1440px](docs/screenshots/evaluation-1440px-dark.png)   |

## Quick Start

Prerequisites: Python 3.12+ (tested on 3.13.18) and Node.js 22+ (tested on v24.15.0).

1. Run `npm run dev` in the repository root.
   - First run copies `.env.example` to `.env`, creates `.venv/`, installs Python and frontend dependencies into repo-local caches (`.cache/`), starts FastAPI on `http://127.0.0.1:8000` and Vite on `http://localhost:5173`, and opens the browser. Subsequent runs reuse `.cache/setup-stamps.json` and start immediately.
2. Run `.venv/Scripts/python scripts/run_sample_scan.py` (on Linux or macOS `.venv/bin/python`) to execute a live scan and refresh `exports/sample_signal_radar.csv` and `data/radar.db`.
3. Run `npm test` to verify `ruff`, `import-linter`, `jscpd`, `eslint`, `pytest`, and `tsc -b && vite build`.

## Tech Stack

| Layer    | Technology                                   | Version          | Where Used               |
| -------- | -------------------------------------------- | ---------------- | ------------------------ |
| Backend  | Python, FastAPI, Pydantic, httpx, defusedxml | 3.13 / 0.165     | `backend/app/`           |
| Storage  | SQLite 3, JSON file cache                    | Stdlib           | `backend/app/storage.py` |
| Frontend | React, TypeScript, Vite, Radix UI, Lucide    | 19.0 / 5.9 / 8.4 | `frontend/src/`          |
| Quality  | ruff, import-linter, jscpd, eslint, pytest   | Current dev      | `scripts/run_checks.mjs` |

## Structure

```text
.
|-- backend/app/          # FastAPI API, connectors, resolution, detection, scoring, export, security
|-- config/               # YAML catalogs for signals, ICP rules, and public sources
|-- data/eval/            # Hand-labeled benchmark documents and evaluation report JSON
|-- docs/                 # Evaluation report and viewport screenshots
|-- exports/              # Committed sample CSV, JSON, and run log outputs
|-- frontend/             # React 19 Vite workbench UI
|-- scripts/              # Local dev launcher, verification suite, scan, eval, and screenshot tools
\-- tests/                # Pytest behavioural and security regression tests
```

See `ARCHITECTURE.md#module-map` for dependency rules and module boundaries.

## How to Add a Source

1. **Add an existing ATS board or query**: Append an entry under `greenhouse_boards`, `lever_boards`, `ashby_boards`, `smartrecruiters_boards`, `sec_edgar.queries`, or `google_news.queries` in `config/sources.yaml`. No Python changes are needed.
2. **Add a new connector type**: Implement an async fetcher under `backend/app/connectors/` accepting `FetchContext` (`backend/app/connectors/base.py`), build documents with `build_raw_document`, and register it in `backend/app/connectors/registry.py`.

## How to Add or Edit a Signal

All 15 Stockly buying signals live in `config/signals.yaml`:

- Edit `strength` (`Very high`, `High`, `Medium-high`, `Conditional`, `Low`), `stockly_modules`, `buyer_personas`, or `outreach_template`.
- Add regexes to `direct_patterns`, anchor-plus-context pairs to `indirect_frames`, and false-friend guards to `negative_exclusions`.
- Restart the backend (or run a scan) for updated YAML rules to take effect.

## Scoring Logic

Implemented in `backend/app/scoring/scorer.py` and configured in `config/icp.yaml`:

- **Base signal points**: `strength_weight * confidence * recency_factor * repeat_multiplier`, where strength weights are `Very high = 5.0`, `High = 4.0`, `Medium-high = 3.0`, `Conditional = 1.0`, `Low = 0.5`.
- **Recency decay**: Exponential half-life of 90 days clamped to `[0.25, 1.0]`.
- **Breadth over repetition**: Repeated matches for the same `signal_id` decay geometrically (`0.45^k`).
- **Source diversity and corroboration**: Each additional distinct `source_type` adds `20%` (`1.20x` for two source types, `1.40x` for three), and each `signal_id` corroborated across two or more source types receives a `+2.0` bonus.
- **Tiers and hard rule**: `Hot >= 14.0`, `Warm >= 6.0`, `Watch < 6.0`. Companies with only `Conditional` or `Low` signals are capped at `Warm`.

## Cost Per 100 Documents

- **Default zero-key mode (`semantic_frame_fallback`)**: Measured `$0.0000` per 100 documents in `exports/sample_run_log.json`.
- **Optional LLM indirect classifier (`openai` / `gemini` / `anthropic` / `deepseek` / `ollama`)**: Pre-filtering skips non-supply-chain roles before LLM calls (~15-25% pass `_is_supply_chain_relevant`). For cloud providers at ~1,200 input tokens and ~180 output tokens per screened document, estimated API cost is `$0.004` to `$0.007` per 100 fetched documents.

## Sample Run and Evaluation

- **Live sample run (`exports/sample_signal_radar.csv`)**: Fetched `1,062` documents across 6 sources, dropped `35` unattributed staffing-agency postings, resolved `2` to client companies, retained `950` ICP documents, and ranked `32` US manufacturing companies (`31` with a `Very high` or `High` signal, `194` verified quotes, `0` fetch errors).
- **Evaluation benchmark (`data/eval/labeled_documents.json`)**: `44` hand-labeled documents (`13` negative controls). Direct precision `83.78%` / recall `96.88%`, indirect precision `96.30%` / recall `76.47%`, overall precision `98.44%` / recall `95.45%`, ICP accuracy `100.00%`, with 4 documented edge cases in `docs/evaluation-report.md`.

## API

All routes run on `http://127.0.0.1:8000` (proxied from `/api` in Vite) with no user authentication for single-user local execution.

| Method | Route                         | Purpose                                            | Parameters / Body                                              | Status Codes               |
| ------ | ----------------------------- | -------------------------------------------------- | -------------------------------------------------------------- | -------------------------- |
| `GET`  | `/api/health`                 | Service liveness check                             | None                                                           | `200`                      |
| `POST` | `/api/scans`                  | Run an on-demand scan and persist snapshot         | JSON `ScanRequest` (`query`, `region`, `sources`, `use_cache`) | `200`, `409`, `422`        |
| `POST` | `/api/lookup`                 | Single-company signal lookup                       | JSON `domain_or_name`, `use_cache`                             | `200`, `400`, `409`, `422` |
| `GET`  | `/api/companies`              | List ranked companies                              | Query `tier`, `signal`, `source`, `search`                     | `200`                      |
| `GET`  | `/api/companies/{company_id}` | Full company drill-down and score breakdown        | Path `company_id`                                              | `200`, `404`               |
| `GET`  | `/api/runs`                   | Recent scan logs with telemetry                    | Query `limit` (1 to 100)                                       | `200`                      |
| `GET`  | `/api/runs/{run_id}`          | Fetch one scan log                                 | Path `run_id`                                                  | `200`, `404`               |
| `GET`  | `/api/export/csv`             | Download formula-safe CSV                          | Query `tier`, `signal`, `source`, `search`                     | `200`                      |
| `GET`  | `/api/export/json`            | Download full evidence JSON                        | Query `tier`, `signal`, `source`, `search`                     | `200`                      |
| `POST` | `/api/export/webhook`         | Push ranked payload to validated HTTPS webhook     | JSON `webhook_url`, `tier_filter`                              | `200`, `400`, `502`        |
| `GET`  | `/api/evaluation`             | Read latest evaluation report                      | None                                                           | `200`, `404`               |
| `POST` | `/api/evaluation/run`         | Re-run benchmark evaluation                        | None                                                           | `200`                      |
| `GET`  | `/api/config/signals`         | Read signal metadata from `config/signals.yaml`    | None                                                           | `200`                      |
| `GET`  | `/api/config/icp`             | Read ICP and scoring config from `config/icp.yaml` | None                                                           | `200`                      |

Example request and response (`POST /api/lookup`):

```json
// Request
{ "domain_or_name": "Saronic", "use_cache": true }

// Response (200 OK, abbreviated)
{
  "run": { "run_id": "run_...", "mode": "single_company", "status": "completed" },
  "companies": [{ "company": "Saronic", "tier": "Hot", "score": 43.55 }]
}
```

## Scripts

- `scripts/dev.mjs`: Cross-platform one-command local launcher (`npm run dev`).
- `scripts/run_checks.mjs`: Runs `ruff`, `import-linter`, `jscpd`, `eslint`, `pytest`, and Vite build (`npm test`).
- `scripts/run_sample_scan.py`: Executes a live scan and commits CSV/JSON exports.
- `scripts/run_evaluation.py`: Evaluates detection precision/recall against `data/eval/labeled_documents.json`.
- `scripts/capture_screenshots.mjs`: Captures viewport-only screenshots across `375px`, `768px`, and `1440px` in light and dark themes.
- `scripts/record_demo_video.mjs`: Automates full-stack startup, drives the end-to-end walkthrough, and encodes a Rec.709 H.264 MP4 video in `.agent-local/output/recordings/`.

## Environment Variables

| Variable                      | Required | Format / Example                                                          | Default                  | Purpose                                           | Security Notes                     |
| ----------------------------- | -------- | ------------------------------------------------------------------------- | ------------------------ | ------------------------------------------------- | ---------------------------------- |
| `RADAR_HOST`                  | No       | IPv4 / hostname (`127.0.0.1`)                                             | `127.0.0.1`              | FastAPI bind host                                 | Bind loopback unless authenticated |
| `RADAR_PORT`                  | No       | Integer port (`8000`)                                                     | `8000`                   | FastAPI listen port                               | Must be 1 to 65535                 |
| `RADAR_DB_PATH`               | No       | Relative or absolute path (`data/radar.db`)                               | `data/radar.db`          | SQLite database file path                         | Git-ignored runtime state          |
| `RADAR_CACHE_DIR`             | No       | Directory path (`data/cache`)                                             | `data/cache`             | Raw document JSON cache folder                    | Git-ignored runtime state          |
| `RADAR_SEC_USER_AGENT`        | No       | `AppName email@domain.example`                                            | Example string           | Descriptive User-Agent required by SEC EDGAR      | Required by SEC fair access        |
| `RADAR_LLM_PROVIDER`          | No       | `auto`, `openai`, `gemini`, `anthropic`, `deepseek`, `ollama`, `disabled` | `auto`                   | Select indirect classifier backend                | Validated at startup               |
| `RADAR_LLM_MODEL`             | No       | Model ID string                                                           | Empty                    | Optional model override for selected LLM provider | None                               |
| `OPENAI_API_KEY`              | No       | Secret API key                                                            | Empty                    | Enables OpenAI indirect classifier                | Store only in `.env`               |
| `GEMINI_API_KEY`              | No       | Secret API key                                                            | Empty                    | Enables Gemini indirect classifier                | Sent via `x-goog-api-key` header   |
| `ANTHROPIC_API_KEY`           | No       | Secret API key                                                            | Empty                    | Enables Anthropic indirect classifier             | Store only in `.env`               |
| `DEEPSEEK_API_KEY`            | No       | Secret API key                                                            | Empty                    | Enables DeepSeek V4.1 Flash indirect classifier   | Store only in `.env`               |
| `OLLAMA_BASE_URL`             | No       | HTTP URL (`http://127.0.0.1:11434`)                                       | `http://127.0.0.1:11434` | Local Ollama endpoint                             | Localhost only by default          |
| `RADAR_CRM_WEBHOOK_URL`       | No       | `https://hooks.example.com/radar`                                         | Empty                    | Default target URL for `POST /api/export/webhook` | HTTPS only, SSRF-validated         |
| `RADAR_WEBHOOK_ALLOWED_HOSTS` | No       | Comma-separated domains (`hooks.slack.com`)                               | Empty                    | Restricts webhook targets to approved hostnames   | Recommended in shared hosting      |

## Troubleshooting

| Problem                                       | Likely Cause                              | Diagnostic Command                               | Resolution                                                                |
| --------------------------------------------- | ----------------------------------------- | ------------------------------------------------ | ------------------------------------------------------------------------- |
| `npm run dev` exits on port conflict          | Another server uses port `8000` or `5173` | `netstat -ano \| Select-String ":8000 \|:5173 "` | Stop the conflicting process and re-run `npm run dev`                     |
| Interrupted first setup leaves broken `.venv` | Setup aborted mid-install                 | `.venv/Scripts/python -m pip --version`          | Re-run `npm run dev` to rebuild `.venv` automatically                     |
| Screenshot capture cannot find Chromium       | Global Playwright cache missing           | `dir .cache/playwright`                          | Use `scripts/capture_screenshots.mjs` with repo-local `.cache/playwright` |
| Webhook returns HTTP `400`                    | Non-HTTPS, loopback, or unallowed host    | Check `RADAR_WEBHOOK_ALLOWED_HOSTS` in `.env`    | Supply a public `https://` endpoint on an allowlisted domain              |

## Known Limitations

- **Terms compliance**: Uses only public, unauthenticated ATS JSON APIs, SEC EDGAR APIs with a compliant `User-Agent` header and rate spacing, and public Google News RSS feeds. Login-walled portals are excluded.
- **Google News RSS snippet limits**: RSS items carry only headlines and brief summaries without scraping third-party publishers.
- **Temporal and paraphrased nuance in fallback mode**: Without an LLM key, past-tense resolved issues and multi-sentence indirect descriptions are harder to isolate, as documented in `docs/evaluation-report.md`.
- **Firmographic headcount estimates**: Public ATS boards omit headcount, so `config/sources.yaml` carries curated mid-market estimates while unknown sources fall back to `50-5,000`.

## Documentation

| File                        | Question Answered                                               |
| --------------------------- | --------------------------------------------------------------- |
| `AGENTS.md`                 | Rules, commands, and conventions for working in this repository |
| `ARCHITECTURE.md`           | Module map, dependency rules, and scaling path                  |
| `DATABASE.md`               | SQLite schema, raw cache format, and persistence invariants     |
| `DESIGN.md`                 | UI tokens, accessible custom components, and design decisions   |
| `RESEARCH.md`               | Dated API and tooling evidence behind architecture choices      |
| `SECURITY.md`               | Threat model, controls, findings, and residual risks            |
| `docs/evaluation-report.md` | Detailed direct/indirect benchmark metrics and failure cases    |
