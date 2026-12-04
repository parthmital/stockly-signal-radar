# Agent Guide

Purpose: rules and commands every agent task in this repository needs. Read when: always.
Last verified: 2026-12-04.

## Commands

- Start local stack: `npm run dev` (or `npm run dev:no-open` in headless sessions)
- Run all checks (ruff, import-linter, jscpd, eslint, pytest, vite build): `npm test`
- Run one test file: `.venv/Scripts/python -m pytest tests/test_api_routes.py`
- Run linters, boundaries, and clone check only: `npm run lint`
- Build frontend: `npm run build`
- Run live sample scan: `.venv/Scripts/python scripts/run_sample_scan.py`
- Run evaluation benchmark: `.venv/Scripts/python scripts/run_evaluation.py`

## Conventions

| Kind                           | Convention                                      | Example                                   |
| ------------------------------ | ----------------------------------------------- | ----------------------------------------- |
| Directories                    | kebab-case                                      | `docs/screenshots/`                       |
| Python modules, scripts, tests | snake_case                                      | `quote_verifier.py`, `run_sample_scan.py` |
| TypeScript components          | PascalCase                                      | `CompanyInspector.tsx`                    |
| TypeScript support modules     | kebab-case or camelCase matching `frontend/src` | `api.ts`, `types.ts`                      |
| Classes and types              | PascalCase                                      | `ScoredCompany`, `RadarStorage`           |
| Environment variables          | UPPER_SNAKE_CASE with `RADAR_` prefix           | `RADAR_DB_PATH`                           |

- Keep signal definitions in `config/signals.yaml` and ICP/scoring rules in `config/icp.yaml`, never hardcoded in Python.
- Enforce "No quote, no signal" via `backend/app/detection/quote_verifier.py` before persisting or returning any match.
- Place URL, SSRF, slug, and log-scrubbing validators centrally in `backend/app/security.py`.

## Gotchas

- **Greenhouse HTML encoding**: Greenhouse JSON responses escape HTML tags as entities. Always call `html.unescape` inside `html_to_clean_text` before BeautifulSoup parsing.
- **PowerShell command chaining**: Windows PowerShell 5.1 rejects `&&`. Run `npm test` or invoke separate commands instead of chaining with shell operators.
- **Playwright browser cache**: Set `PLAYWRIGHT_BROWSERS_PATH` to `.cache/playwright` before importing Playwright so captures never look in global user directories.
- **Repo-local installs**: Keep `.venv/`, `.cache/`, and `.agent-local/` inside the repo root and ignored by Git.

## Docs

- `README.md`: Overview, quick start, screenshots, API, scripts, and troubleshooting.
- `ARCHITECTURE.md`: Module map, dependency rules, and allowed duplication.
- `DATABASE.md`: SQLite schema, cache layout, and data lifecycle.
- `DESIGN.md`: UI tokens, components, and review decisions.
- `RESEARCH.md`: Dated evidence behind external APIs and stack choices.
- `SECURITY.md`: Threat model, controls, findings, and residual risks.
