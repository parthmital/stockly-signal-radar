"""SQLite persistence for Signal Radar runs and ranked company outputs."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app.config import get_settings
from app.models import RunLog, ScoredCompany


class RadarStorage:
    """Lightweight SQLite repository storing runs and latest ranked company state."""

    def __init__(self, db_path: Path | None = None) -> None:
        settings = get_settings()
        target = db_path or settings.resolve_path(settings.radar_db_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = target
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS companies (
                    company_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    rank INTEGER NOT NULL,
                    score REAL NOT NULL,
                    tier TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_companies_run_rank
                    ON companies(run_id, rank);
                """)

    def save_run(self, run_log: RunLog, companies: list[ScoredCompany] | None = None) -> None:
        """Persist a run log and optionally replace the current ranked companies snapshot."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runs(run_id, started_at, payload_json)
                VALUES (?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET payload_json = excluded.payload_json
                """,
                (run_log.run_id, run_log.started_at, run_log.model_dump_json()),
            )
            if companies is not None:
                conn.execute("DELETE FROM companies")
                for co in companies:
                    conn.execute(
                        """
                        INSERT INTO companies(company_id, run_id, rank, score, tier, payload_json)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            co.company_id,
                            run_log.run_id,
                            co.rank,
                            co.score,
                            co.tier,
                            co.model_dump_json(),
                        ),
                    )

    def list_runs(self, limit: int = 20) -> list[RunLog]:
        """Return recent scan runs newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM runs ORDER BY started_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [RunLog.model_validate(json.loads(r["payload_json"])) for r in rows]

    def get_run(self, run_id: str) -> RunLog | None:
        """Return a single run log by ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        return RunLog.model_validate(json.loads(row["payload_json"])) if row else None

    def list_companies(self) -> list[ScoredCompany]:
        """Return all ranked companies ordered by rank ascending."""
        with self._connect() as conn:
            rows = conn.execute("SELECT payload_json FROM companies ORDER BY rank ASC").fetchall()
        return [ScoredCompany.model_validate(json.loads(r["payload_json"])) for r in rows]

    def get_company(self, company_id: str) -> ScoredCompany | None:
        """Return one scored company with full drill-down matches."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM companies WHERE company_id = ?",
                (company_id,),
            ).fetchone()
        return ScoredCompany.model_validate(json.loads(row["payload_json"])) if row else None
