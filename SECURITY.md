# Security

Purpose: how this project is protected and what risk remains. Read when: touching input handling, exports, external requests, or secrets.
Last verified: 2026-12-03.

## Reporting

Report security issues directly to the repository owner before opening a public issue.

## Threat Model

- **Untrusted external HTML/JSON/XML**: Job boards, SEC filings, and Google News RSS payloads are external inputs that could contain XSS payloads or formula-injection strings (`=cmd`, `+`, `-`, `@`).
- **API keys and webhooks**: Optional LLM keys (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`) and `RADAR_CRM_WEBHOOK_URL` live only in `.env` (Git-ignored).
- **Terms-of-use and rate-limit compliance**: External requests must target only keyless public APIs and respect rate ceilings.

## Controls

- **CSV formula neutralization**: `sanitize_csv_cell` in `backend/app/export/exporter.py` prefixes leading `=`, `+`, `-`, `@`, tab, and carriage return characters with a single quote before RFC-4180 serialization.
- **No raw HTML rendering**: `html_to_clean_text` (`backend/app/connectors/base.py`) strips all tags via BeautifulSoup, and React renders quotes as escaped text nodes (`dangerouslySetInnerHTML` is never used).
- **Polite concurrency and SEC User-Agent**: `FetchContext` caps concurrent HTTP requests (`max_concurrent_requests=6`), uses bounded retries, and sends a descriptive `User-Agent` to SEC EDGAR.
- **No gated scraping**: LinkedIn and login-walled portals are strictly excluded.
- **CORS restriction**: `backend/app/main.py` allows only localhost Vite origins (`5173` and `4173`).

## Residual Risks and Required Actions

- **SSRF on user-supplied webhook URL**: `POST /api/export/webhook` forwards ranked payloads to `webhook_url` if supplied by a caller. Before exposing Signal Radar beyond localhost, restrict `webhook_url` to an allowlisted HTTPS domain and add API authentication.
- **Unauthenticated local API**: FastAPI endpoints assume single-user localhost or VPN deployment. Add bearer or OAuth middleware before multi-user hosting.
