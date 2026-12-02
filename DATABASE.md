# Database

Purpose: what data is stored and which rules hold. Read when: changing schema, queries, caching, or data lifecycle.
Last verified: 2026-12-03.

## Stores

| Store                 | Engine                                      | Contents                                     | Configuration                                |
| --------------------- | ------------------------------------------- | -------------------------------------------- | -------------------------------------------- |
| Primary state store   | SQLite 3 (`data/radar.db`)                  | Scan run logs and ranked company snapshots   | `RADAR_DB_PATH` in `backend/app/config.py`   |
| Raw document cache    | File JSON (`data/cache/<source>/`)          | Raw API payloads keyed by SHA-1 URL hash     | `RADAR_CACHE_DIR` in `backend/app/config.py` |
| Benchmark and exports | Tracked JSON/CSV (`data/eval/`, `exports/`) | Hand-labeled eval set and sample scan output | Committed in repository                      |

## Entities

Schema is defined and initialized automatically in `backend/app/storage.py` (`RadarStorage._init_schema`):

- `runs`: primary key `run_id`, `started_at`, and full serialized `RunLog` JSON (`payload_json`).
- `companies`: primary key `company_id`, `run_id`, `rank`, `score`, `tier`, and full serialized `ScoredCompany` JSON (`payload_json`).

## Invariants

- Every `SignalMatch` inside `ScoredCompany.matches` must contain a verbatim `evidence_quote` verified against its source document text (`backend/app/detection/quote_verifier.py`).
- Every broad scan (`persist=True`) atomically replaces the `companies` snapshot inside one SQLite transaction so partial ranks are never observed.
- Single-company lookups persist a `RunLog` row without overwriting the main ranked account snapshot.

## Indexes and Queries

- `idx_companies_run_rank` on `companies(run_id, rank)` serves ranked list retrieval (`ORDER BY rank ASC`).
- Run history queries order by `started_at DESC` capped by `limit`.

## Data Lifecycle

- `data/radar.db` and `data/cache/` are Git-ignored runtime artifacts recreated automatically on scan execution.
- Setting `use_cache=false` on `POST /api/scans` or `POST /api/lookup` bypasses cached payloads and refreshes from live public APIs.
