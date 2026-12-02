# Research

Purpose: dated evidence behind technology and design decisions. Read when: choosing or revisiting a library, service, model, dataset, or approach.
Last verified: 2026-12-03.

## Stockly Product Modules and Buying Context (2026-12-03)

**Brief:** Ground Signal Radar module alignments and outreach angles in Stockly by Analytos Labs rather than generic ERP terminology.
**Scope:** Searched Analytos Labs and Stockly product descriptions on 2026-12-03.
**Findings:**

- Stockly is an AI inventory replenishment and supply-planning layer sitting on top of existing ERPs (SAP, Oracle, NetSuite, Epicor, Infor, QAD).
- Verified core modules: AI Control Tower, Demand Analysis and Forecasting, Supplier Risk Monitoring, Conversational Digital Twin, and ERP Write-Back and Optimization.
  **Decision:** Adopt the five verified Stockly module names directly in `config/signals.yaml` and company drill-down outputs.
  **Sources:**
- G2 and product summaries retrieved via web search on 2026-12-03.

## Public Job Board and Non-Job Source APIs (2026-12-03)

**Brief:** Select at least two public job sources and one non-job source that require no scraping behind logins and respect site terms.
**Scope:** Tested Greenhouse, Lever, Ashby, SmartRecruiters, SEC EDGAR EFTS, and Google News RSS endpoints directly on 2026-12-03.
**Findings:**

- Greenhouse (`boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true`), Lever (`api.lever.co/v0/postings/{slug}?mode=json`), Ashby (`api.ashbyhq.com/posting-api/job-board/{slug}`), and SmartRecruiters (`api.smartrecruiters.com/v1/companies/{slug}/postings`) expose keyless public JSON feeds.
- SEC EDGAR Full-Text Search (`efts.sec.gov/LATEST/search-index`) and `sec.gov/Archives/edgar/data/` are free and keyless with a descriptive `User-Agent` header and a 10 requests per second ceiling.
- Google News RSS (`news.google.com/rss/search`) provides keyless RSS feeds up to 100 items per query.
  **Decision:** Adopt all six public connectors behind a shared disk-caching `FetchContext` in `backend/app/connectors/base.py`. Alternative: paid job aggregators (SerpAPI, Adzuna), kept optional via environment variables to avoid mandatory credentials.
  **Sources:**
- Live HTTP endpoint probes recorded in `.agent-local/scripts/probe_sources.py` and `probe_more_sources.py` on 2026-12-03.

## Hybrid Signal Detection Architecture (2026-12-03)

**Brief:** Balance precision, cost per 100 documents, and zero-key local reproducibility for direct vs indirect signal detection.
**Scope:** Evaluated LLM API options (OpenAI, Gemini, Anthropic, Ollama) alongside deterministic contextual semantic frames on 2026-12-03.
**Findings:**

- No external LLM API key is required to run the full pipeline when a contextual anchor-plus-context sentence frame detector acts as the zero-cost fallback, while pluggable LLM adapters (`openai`, `gemini`, `anthropic`, `ollama`) upgrade indirect recall when credentials are provided.
- Both paths enforce strict word-for-word substring verification (`backend/app/detection/quote_verifier.py`) so ungrounded LLM quotes are always dropped.
  **Decision:** Build a two-stage hybrid detector (fast regex pass for direct mentions, pluggable LLM or semantic-frame classifier for indirect mentions, plus cross-posting planner pattern analysis).
  **Sources:**
- Benchmark results on 44 hand-labeled documents in `data/eval/evaluation_report.json`.

## Frontend UI Stack and References (2026-12-03)

**Brief:** Select accessible React primitives and layout patterns for a high-density GTM workbench supporting light and dark themes.
**Scope:** Reviewed Linear, Common Room, Clay, and Stripe Dashboard UX patterns plus Modern Web Guidance guides (`responsive-table`, `dark-mode`, `dark-mode-toggle`, `accessibility`, `color`) on 2026-12-03.
**Findings:**

- Linear demonstrates `tabular-nums` alignment, hairline separation, and compact row density.
- Common Room demonstrates the master-detail Account 360 layout pairing a prioritized account list with a verbatim evidence feed and next-action hand-off.
- Radix UI (`@radix-ui/react-select`, `@radix-ui/react-dialog`) gives full keyboard, ARIA, and focus-trap semantics without native `<select>` or `alert()` browser inconsistencies.
  **Decision:** Adopt React 19, Vite 6, TypeScript, Radix UI primitives, Lucide icons, and CSS `light-dark()` with `prefers-color-scheme` fallbacks.
  **Sources:**
- Modern Web Guidance CLI guides retrieved 2026-12-03.
