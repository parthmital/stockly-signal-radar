# Security

Purpose: how this project is protected and what risk remains. Read when: touching input handling, exports, external requests, or secrets.
Last verified: 2026-12-04.

## Reporting

Report security issues directly to the repository owner before opening a public issue.

## Threat Model

- **Untrusted external feeds**: Greenhouse, Lever, Ashby, SmartRecruiters, SEC EDGAR, and Google News RSS payloads are external inputs that could carry XSS payloads, `javascript:` links, XML entity bombs, or spreadsheet formula injections (`=cmd`, `+`, `-`, `@`).
- **SSRF on CRM webhooks**: `POST /api/export/webhook` sends outbound POST requests based on configured or caller-supplied `webhook_url` values.
- **API keys and credentials**: Optional LLM keys (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `DEEPSEEK_API_KEY`) and `RADAR_CRM_WEBHOOK_URL` live only in `.env` (Git-ignored) and must never appear in URLs, client bundles, or logs.

## Controls

- **Secrets and supply chain**: Clean (`git log` history scan found zero leaked credentials, `pip-audit` and `npm audit` reported 0 known vulnerabilities). `.pre-commit-config.yaml` runs `gitleaks`, `.github/dependabot.yml` tracks `pip`, `npm`, and `github-actions`, and `.github/workflows/ci.yml` pins actions to full commit SHAs under `contents: read`.
- **Server parsing and SSRF (`A01:2025`, `A05:2025`)**: `validate_webhook_url` in `backend/app/security.py` enforces `https://`, rejects embedded credentials, blocks private/loopback/link-local/metadata IPs (both literals and resolved DNS records), enforces optional `RADAR_WEBHOOK_ALLOWED_HOSTS`, and disables redirects. `google_news.py` parses RSS exclusively with `defusedxml.ElementTree`, and `FetchContext` caps response bodies at 16 MB.
- **Web client and XSS (`A05:2025`)**: `html_to_clean_text` strips HTML via BeautifulSoup, `sanitize_http_url` (`backend/app/security.py`) and `safeExternalUrl` (`frontend/src/api.ts`) drop non-HTTP(S) links, React renders text safely without `dangerouslySetInnerHTML`, and `SecurityHeadersMiddleware` in `backend/app/main.py` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, and `Cache-Control: no-store` on `/api/`.
- **Exports and input validation**: `sanitize_csv_cell` (`backend/app/export/exporter.py`) neutralizes formula prefixes even after leading whitespace or newlines. `ScanRequest` and `SingleCompanyLookupRequest` bound string lengths and allowlist source IDs.
- **Error handling and logging (`A09:2025`, `A10:2025`)**: Gemini REST auth uses the `x-goog-api-key` header instead of URL query parameters, `scrub_sensitive_text` redacts URL keys and Bearer tokens before storing `RunError` or logging warnings, and `_SCAN_LOCK` prevents concurrent scan exhaustion.
- **Authentication and authorization**: Not applicable for single-user local execution (listed under Residual Risks for shared hosting).
- **Crypto**: Uses SHA-256 for deterministic cache keys and IDs (`backend/app/connectors/base.py`, `backend/app/detection/signal_catalog.py`), enforced by `ruff` `S` rules.

## Findings

| ID     | Severity | CWE      | Status | Location                                           | Fix                                                                                  |
| ------ | -------- | -------- | ------ | -------------------------------------------------- | ------------------------------------------------------------------------------------ |
| SEC-01 | High     | CWE-918  | Fixed  | `backend/app/security.py`, `exporter.py`           | Enforce HTTPS, DNS/IP private-range block, host allowlist, and no-redirect POST      |
| SEC-02 | High     | CWE-79   | Fixed  | `connectors/base.py`, `CompanyInspector.tsx`       | Strip non-HTTP(S) URLs at ingestion and before rendering anchor `href`               |
| SEC-03 | High     | CWE-611  | Fixed  | `backend/app/connectors/google_news.py`            | Parse RSS feeds with `defusedxml.ElementTree` and cap response bytes at 16 MB        |
| SEC-04 | High     | CWE-598  | Fixed  | `backend/app/detection/indirect_detector.py`       | Pass `GEMINI_API_KEY` via `x-goog-api-key` header and scrub error text               |
| SEC-05 | Medium   | CWE-1236 | Fixed  | `backend/app/export/exporter.py`                   | Neutralize formula prefixes after leading whitespace/newlines in `sanitize_csv_cell` |
| SEC-06 | Medium   | CWE-693  | Fixed  | `backend/app/main.py`, `models.py`, `sec_edgar.py` | Add security headers, input length bounds, source allowlist, and path-slug checks    |

## Residual Risks and Required Actions

- **Unauthenticated local API**: FastAPI endpoints assume single-user localhost or VPN deployment. Add bearer or OAuth middleware before exposing Signal Radar on a shared network.
- **DNS rebinding window on webhooks**: `validate_webhook_url` resolves DNS immediately before `httpx` connects. Set `RADAR_WEBHOOK_ALLOWED_HOSTS` in `.env` when enabling webhook sync in production.
- **External Google Fonts stylesheet**: `frontend/index.html` loads `Inter` and `JetBrains Mono` from `fonts.googleapis.com`. Self-host fonts in `frontend/public/` if strict offline operation or zero third-party requests are required.
