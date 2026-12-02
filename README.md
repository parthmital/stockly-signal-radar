# Stockly Signal Radar

Signal Radar is a buying-signal intelligence workbench built for Stockly by Analytos Labs. It scans public US manufacturing job boards, SEC EDGAR filings, and Google News RSS feeds, detects direct and indirect inventory or supply-planning pain backed by verbatim quotes, resolves and filters companies to the manufacturing ICP, and ranks accounts with explainable scores and sales hand-off angles.

## Table of Contents

- [Screenshots](#screenshots)
- [Quick Start](#quick-start)
- [Architecture Overview](#architecture-overview)
- [How to Add a Source](#how-to-add-a-source)
- [How to Add or Edit a Signal](#how-to-add-or-edit-a-signal)
- [Scoring Logic](#scoring-logic)
- [Cost Per 100 Documents](#cost-per-100-documents)
- [Sample Run and Evaluation](#sample-run-and-evaluation)
- [API Reference](#api-reference)
- [Scripts](#scripts)
- [Environment Variables](#environment-variables)
- [Limitations and Terms of Use](#limitations-and-terms-of-use)
- [Documentation](#documentation)

## Screenshots

| Screen            | 375px                                                                    | 768px                                                                    | 1440px                                                                     |
| ----------------- | ------------------------------------------------------------------------ | ------------------------------------------------------------------------ | -------------------------------------------------------------------------- |
| Accounts, light   | ![Accounts, light, 375px](docs/screenshots/accounts-375px-light.png)     | ![Accounts, light, 768px](docs/screenshots/accounts-768px-light.png)     | ![Accounts, light, 1440px](docs/screenshots/accounts-1440px-light.png)     |
| Accounts, dark    | ![Accounts, dark, 375px](docs/screenshots/accounts-375px-dark.png)       | ![Accounts, dark, 768px](docs/screenshots/accounts-768px-dark.png)       | ![Accounts, dark, 1440px](docs/screenshots/accounts-1440px-dark.png)       |
| Run logs, light   | ![Run logs, light, 375px](docs/screenshots/logs-375px-light.png)         | ![Run logs, light, 768px](docs/screenshots/logs-768px-light.png)         | ![Run logs, light, 1440px](docs/screenshots/logs-1440px-light.png)         |
| Run logs, dark    | ![Run logs, dark, 375px](docs/screenshots/logs-375px-dark.png)           | ![Run logs, dark, 768px](docs/screenshots/logs-768px-dark.png)           | ![Run logs, dark, 1440px](docs/screenshots/logs-1440px-dark.png)           |
| Evaluation, light | ![Evaluation, light, 375px](docs/screenshots/evaluation-375px-light.png) | ![Evaluation, light, 768px](docs/screenshots/evaluation-768px-light.png) | ![Evaluation, light, 1440px](docs/screenshots/evaluation-1440px-light.png) |
| Evaluation, dark  | ![Evaluation, dark, 375px](docs/screenshots/evaluation-375px-dark.png)   | ![Evaluation, dark, 768px](docs/screenshots/evaluation-375px-dark.png)   | ![Evaluation, dark, 1440px](docs/screenshots/evaluation-1440px-dark.png)   |

## Quick Start

Prerequisites: Python 3.12+ (tested on 3.13.18) and Node.js 22+ (tested on v24.15.0).

1. Run `npm run dev` in the repository root.
   - First run creates `.env` from `.env.example`, builds `.venv/`, installs Python and frontend dependencies into repo-local caches (`.cache/`), starts FastAPI on `http://127.0.0.1:8000` and Vite on `http://localhost:5173`, and opens the browser.
2. Run `.venv/Scripts/python scripts/run_sample_scan.py` (on Linux/macOS `.venv/bin/python`) to execute a live scan and refresh `exports/sample_signal_radar.csv` and `data/radar.db`.
3. Run `npm test` to verify Python lint (`ruff`), frontend lint (`eslint`), backend tests (`pytest`), and frontend build (`tsc -b && vite build`).

## Architecture Overview

```text
+--------------------+    +---------------------+    +-----------------------+
| Public Sources     |    | Resolution and ICP  |    | Signal Detection      |
| - Greenhouse API   | -> | - Staffing filter   | -> | - Direct regex pass   |
| - Lever API        |    | - Client extraction |    | - Indirect LLM/frames |
| - Ashby API        |    | - US + NAICS 31-33  |    | - Cross-posting rules |
| - SmartRecruiters  |    | - Entity merging    |    | - Verbatim quote gate |
| - SEC EDGAR EFTS   |    +---------------------+    +-----------------------+
| - Google News RSS  |                                           |
+--------------------+                                           v
+--------------------+    +---------------------+    +-----------------------+
| Output and UI      | <- | Persistence         | <- | Explainable Scoring   |
| - React workbench  |    | - SQLite radar.db   |    | - Strength * conf *   |
| - CSV/JSON export  |    | - Disk raw cache    |    |   recency * breadth   |
| - Optional webhook |    +---------------------+    | - Source diversity    |
+--------------------+                               +-----------------------+
```

Every match is guarded by `verify_quote_in_source` in `backend/app/detection/quote_verifier.py`. If an extracted or LLM-generated `evidence_quote` does not appear word-for-word in the document text, the signal is discarded.

## How to Add a Source

1. **Add an existing ATS board or query**: Append an entry under `greenhouse_boards`, `lever_boards`, `ashby_boards`, `smartrecruiters_boards`, `sec_edgar.queries`, or `google_news.queries` in `config/sources.yaml`. No Python changes are needed.
2. **Add a new connector type**:
   - Create a module in `backend/app/connectors/` implementing an async fetcher accepting `FetchContext` (`backend/app/connectors/base.py`) so disk caching, polite concurrency, and retries work automatically.
   - Return `RawDocument` instances via `build_raw_document`.
   - Register the source key inside `fetch_all_sources` in `backend/app/connectors/registry.py`.

## How to Add or Edit a Signal

All 15 Stockly buying signals live in `config/signals.yaml`:

- Edit `strength` (`Very high`, `High`, `Medium-high`, `Conditional`, `Low`), `stockly_modules`, `buyer_personas`, or `outreach_template`.
- Add regexes to `direct_patterns` for explicit statements, anchor-plus-context pairs to `indirect_frames` for implied pain, and false-friend guards to `negative_exclusions` (such as Jira Kanban boards or labor shortages).
- Restart the backend (or run a scan) for updated YAML rules to take effect.

## Scoring Logic

Implemented in `backend/app/scoring/scorer.py` and configured in `config/icp.yaml`:

- **Base signal points**: `strength_weight * confidence * recency_factor * repeat_multiplier`, where strength weights are `Very high = 5.0`, `High = 4.0`, `Medium-high = 3.0`, `Conditional = 1.0`, `Low = 0.5`.
- **Recency decay**: Exponential half-life of 90 days clamped to `[0.25, 1.0]`.
- **Breadth over repetition**: Repeated matches for the same `signal_id` decay geometrically (`0.45^k`), rewarding accounts with multiple distinct signals.
- **Source diversity and corroboration**: Each additional distinct `source_type` adds `20%` (`1.20x` for two source types, `1.40x` for three), and each `signal_id` corroborated across two or more source types receives a `+2.0` bonus.
- **Tiers and hard rule**: `Hot >= 14.0`, `Warm >= 6.0`, `Watch < 6.0`. Companies with only `Conditional` or `Low` signals are capped at `Warm` and can never enter `Hot`.

## Cost Per 100 Documents

- **Default zero-key mode (`semantic_frame_fallback`)**: Measured `$0.0000` per 100 documents in `exports/sample_run_log.json`.
- **Optional LLM indirect classifier (`openai` / `gemini` / `anthropic`)**: Pre-filtering skips non-supply-chain roles before LLM calls (~15-25% of fetched postings pass `_is_supply_chain_relevant`). At ~1,200 input tokens and ~180 output tokens per screened document (`gpt-4o-mini` rates `$0.15/1M` input and `$0.60/1M` output, or Gemini 2.0 Flash `$0.10/1M` input and `$0.40/1M` output), estimated API cost is `$0.004` to `$0.007` per 100 fetched documents (roughly `$0.029` per 100 LLM-screened documents). Actual token counts and USD spend are logged per run in `RunLog`.

## Sample Run and Evaluation

- **Live sample run (`exports/sample_signal_radar.csv`)**: Fetched `1,062` documents across 6 sources (`greenhouse`, `lever`, `ashby`, `smartrecruiters`, `sec_edgar`, `google_news`), dropped `35` unattributed staffing-agency postings, resolved `2` to client companies, retained `950` ICP documents, and ranked `32` US manufacturing companies (`31` with at least one `Very high` or `High` signal, `194` verified quotes, `0` fetch errors).
- **Evaluation benchmark (`data/eval/labeled_documents.json`)**: `44` hand-labeled documents (`13` negative controls). Direct precision `83.78%` / recall `96.88%`, indirect precision `96.30%` / recall `76.47%`, overall precision `98.44%` / recall `95.45%`, ICP accuracy `100.00%`, with 4 documented failure cases in `docs/evaluation-report.md`.

## API Reference

| Method | Route                         | Purpose                                                              |
| ------ | ----------------------------- | -------------------------------------------------------------------- |
| `GET`  | `/api/health`                 | Service liveness check                                               |
| `POST` | `/api/scans`                  | Run an on-demand scan (`query`, `region`, `sources`, `use_cache`)    |
| `POST` | `/api/lookup`                 | Single-company signal lookup (`domain_or_name`, `use_cache`)         |
| `GET`  | `/api/companies`              | List ranked companies (`tier`, `signal`, `source`, `search` filters) |
| `GET`  | `/api/companies/{company_id}` | Full company drill-down, score breakdown, and sales hand-off         |
| `GET`  | `/api/runs`                   | Recent scan logs with errors, cache hits, and LLM cost               |
| `GET`  | `/api/export/csv`             | Download filtered ranked companies as formula-safe CSV               |
| `GET`  | `/api/export/json`            | Download filtered ranked companies and evidence as JSON              |
| `POST` | `/api/export/webhook`         | Push ranked companies to `RADAR_CRM_WEBHOOK_URL`                     |
| `GET`  | `/api/evaluation`             | Read latest evaluation report (`POST /api/evaluation/run` refreshes) |

## Scripts

- `scripts/dev.mjs`: Cross-platform one-command local launcher (`npm run dev`).
- `scripts/run_checks.mjs`: Runs ruff, eslint, pytest, and Vite build (`npm test`).
- `scripts/run_sample_scan.py`: Executes a live scan and commits CSV/JSON exports.
- `scripts/run_evaluation.py`: Evaluates detection precision/recall against `data/eval/labeled_documents.json`.
- `scripts/capture_screenshots.mjs`: Captures viewport-only screenshots across `375px`, `768px`, and `1440px` in light and dark themes.

## Environment Variables

| Variable                | Required | Default         | Purpose                                                          |
| ----------------------- | -------- | --------------- | ---------------------------------------------------------------- |
| `RADAR_HOST`            | No       | `127.0.0.1`     | FastAPI bind host                                                |
| `RADAR_PORT`            | No       | `8000`          | FastAPI listen port                                              |
| `RADAR_DB_PATH`         | No       | `data/radar.db` | SQLite database file path                                        |
| `RADAR_CACHE_DIR`       | No       | `data/cache`    | Raw document JSON cache folder                                   |
| `RADAR_SEC_USER_AGENT`  | No       | Example string  | Descriptive User-Agent required by SEC EDGAR                     |
| `RADAR_LLM_PROVIDER`    | No       | `auto`          | `auto`, `openai`, `gemini`, `anthropic`, `ollama`, or `disabled` |
| `RADAR_LLM_MODEL`       | No       | Empty           | Optional model override for selected LLM provider                |
| `OPENAI_API_KEY`        | No       | Empty           | Enables OpenAI indirect classifier                               |
| `GEMINI_API_KEY`        | No       | Empty           | Enables Gemini indirect classifier                               |
| `ANTHROPIC_API_KEY`     | No       | Empty           | Enables Anthropic indirect classifier                            |
| `RADAR_CRM_WEBHOOK_URL` | No       | Empty           | Default target URL for `POST /api/export/webhook`                |

## Limitations and Terms of Use

- **Terms compliance**: Uses only public, unauthenticated ATS JSON APIs (Greenhouse, Lever, Ashby, SmartRecruiters), SEC EDGAR APIs with a compliant `User-Agent` header and rate spacing, and public Google News RSS feeds. LinkedIn and login-walled sites are never scraped.
- **Google News RSS snippet limits**: Google News RSS items include only headlines and brief publisher descriptions without scraping third-party paywalled articles, which lowers signal yield from news compared with full job descriptions and 10-K filings.
- **Temporal and paraphrased nuance in fallback mode**: Without an LLM key, historical resolved pain (past tense) and multi-sentence indirect descriptions are harder to isolate, as documented in `docs/evaluation-report.md`.
- **Firmographic headcount estimates**: Public ATS boards do not report headcount directly, so `config/sources.yaml` carries curated mid-market employee estimates while unknown sources fall back to `50-5,000` unless enriched.

## Documentation

| File                        | Question Answered                                               |
| --------------------------- | --------------------------------------------------------------- |
| `AGENTS.md`                 | Rules, commands, and conventions for working in this repository |
| `ARCHITECTURE.md`           | Module map, dependency rules, and scaling path                  |
| `DATABASE.md`               | SQLite schema, raw cache format, and persistence invariants     |
| `DESIGN.md`                 | UI tokens, accessible custom components, and design decisions   |
| `RESEARCH.md`               | Dated API and tooling evidence behind architecture choices      |
| `SECURITY.md`               | Threat model, controls, and residual risks                      |
| `docs/evaluation-report.md` | Detailed direct/indirect benchmark metrics and failure cases    |
