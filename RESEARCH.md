# Research

Purpose: dated evidence behind technology and design decisions. Read when: choosing or revisiting a library, service, model, dataset, or approach.
Last verified: 2026-12-04.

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
- Live HTTP endpoint probes recorded in `.agent-local/scripts/probe_sources.py` on 2026-12-03.

## Hybrid Signal Detection and Gemini Header Auth (2026-12-04)

**Brief:** Balance precision, cost per 100 documents, zero-key local reproducibility, and credential-safe LLM REST calls.
**Scope:** Evaluated LLM API options on 2026-12-03 and verified Google Gemini REST authentication docs on 2026-12-04.
**Findings:**

- No external LLM API key is required when contextual anchor-plus-context sentence frames act as the zero-cost fallback, while pluggable LLM adapters (`openai`, `gemini`, `anthropic`, `ollama`) upgrade indirect recall when credentials are provided.
- Google Gemini REST API docs recommend passing the API key in the `x-goog-api-key` HTTP header rather than `?key=...` query strings so credentials never leak into URLs, exception messages, or server logs.
  **Decision:** Keep the two-stage hybrid detector with strict verbatim quote verification (`backend/app/detection/quote_verifier.py`) and authenticate Gemini calls via `x-goog-api-key`.
  **Sources:**
- Google Gemini REST API `generateContent` documentation (checked 2026-12-04).
- Benchmark results on 44 hand-labeled documents in `data/eval/evaluation_report.json`.

## Architecture Boundary, Clone, and XML Security Tooling (2026-12-04)

**Brief:** Enforce module dependency boundaries, zero duplication, and safe XML parsing inside `npm test` and CI without heavy multi-job sprawl.
**Scope:** Researched `import-linter`, `eslint-plugin-boundaries`, `jscpd`, `defusedxml`, and OWASP Top 10:2025 categories on 2026-12-04.
**Findings:**

- `import-linter 2.17` configures layer and forbidden contracts directly in `pyproject.toml`, `eslint-plugin-boundaries` enforces UI layering in ESLint flat config, and `jscpd 5.4.3` checks cross-language token clones in ~35 ms.
- `defusedxml 0.7.1` blocks XML entity expansion bombs that stdlib `xml.etree.ElementTree` accepts.
- OWASP Top 10:2025 maps SSRF under `A01:2025 Broken Access Control` and adds `A03:2025 Software Supply Chain Failures` and `A10:2025 Mishandling of Exceptional Conditions`.
  **Decision:** Adopt `defusedxml`, `import-linter`, `pip-audit`, `eslint-plugin-boundaries`, `jscpd`, and `ruff` `S` rules inside `scripts/run_checks.mjs` and `.github/workflows/ci.yml`.
  **Sources:**
- PyPI package indices, `import-linter` docs, `eslint-plugin-boundaries` v6 migration docs, and OWASP Top 10:2025 summaries (checked 2026-12-04).

## Frontend UI Stack and References (2026-12-04)

**Brief:** Select accessible React primitives and layout patterns for a high-density GTM workbench supporting light and dark themes.
**Scope:** Reviewed Linear, Common Room, Clay, and Stripe Dashboard UX patterns plus Modern Web Guidance guides (`responsive-table`, `dialog`, `dark-mode-toggle`, `accessibility`, `color`) on 2026-12-03 and 2026-12-04.
**Findings:**

- Linear and Stripe show hairline-divided summary strips and strict neutral chrome where only the primary CTA and active selection carry accent colour.
- Common Room and Clay show Account 360 evidence feeds paired with compact tabular account ranking.
- Radix UI (`@radix-ui/react-dialog`, `@radix-ui/react-select`, `@radix-ui/react-tabs`, `@radix-ui/react-tooltip`) provides keyboard navigation, focus containment, and ARIA states across custom controls.
  **Decision:** Adopt React 19, Vite 8, TypeScript, Radix UI primitives, Lucide icons, and CSS `light-dark()` with `prefers-color-scheme` and `forced-colors` support.
  **Sources:**
- Modern Web Guidance CLI guides retrieved 2026-12-03 and 2026-12-04.

## DeepSeek V4.1 Flash Indirect Classifier Integration (2026-12-04)

**Brief:** Support `DEEPSEEK_API_KEY` using the DeepSeek V4.1 Flash (`DeepSeek-V4.1-Flash-1017`) model with JSON mode and bounded latency.
**Scope:** Checked Artificial Analysis model benchmarks and official DeepSeek API docs (`pricing`, `json_mode`, `thinking_mode`, quickstart) on 2026-12-04.
**Findings:**

- Official DeepSeek API serves `DeepSeek-V4.1-Flash-1017` under the `deepseek-flash` model ID at `https://api.deepseek.com/chat/completions` (OpenAI-compatible Bearer auth).
- Peak pricing is `$0.30` per 1M cache-miss input tokens (`$0.006` cache hit) and `$1.20` per 1M output tokens (off-peak is 50% lower).
- `deepseek-flash` enables high-effort thinking mode by default (40.02s median TTFT at Max effort on Artificial Analysis), which exceeds fast classification latency budgets unless `"thinking": {"type": "disabled"}` is passed.
  **Decision:** Adapt the OpenAI-compatible path in `backend/app/detection/indirect_detector.py` to support `deepseek` (`deepseek-flash`, non-thinking JSON mode, `_PRICE_PER_1M["deepseek"] = (0.30, 1.20)`) and auto-select it when `DEEPSEEK_API_KEY` is configured.
  **Sources:**
- DeepSeek API Docs (`https://api-docs.deepseek.com/`, `/quick_start/pricing`, `/guides/json_mode`, `/guides/thinking_mode`, opened 2026-12-04).
- Artificial Analysis (`https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017`, opened 2026-12-04).
