from __future__ import annotations

import os
import re
import threading
from datetime import UTC
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from libs.schemas import TraceRecord


class SqlTraceIndex:
    """PostgreSQL index for JSONL trace locations (M2 traces_index table)."""

    def __init__(self, database_url: str):
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        self.engine = create_engine(database_url, pool_pre_ping=True)

    def ping(self) -> None:
        with self.engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    def insert(self, path: Path, record: TraceRecord) -> None:
        with self.engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS traces_index (
                    run_id TEXT NOT NULL,
                    step_id INTEGER NOT NULL,
                    parent_step INTEGER NULL,
                    agent TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    tool TEXT NULL,
                    ts TIMESTAMPTZ NOT NULL,
                    path TEXT NOT NULL,
                    record_json JSONB NOT NULL,
                    cost NUMERIC NULL,
                    latency NUMERIC NULL,
                    status TEXT NULL,
                    PRIMARY KEY (run_id, step_id)
                )
            """))
            conn.execute(text("""
                INSERT INTO traces_index
                    (run_id, step_id, parent_step, agent, kind, tool, ts, path, record_json,
                     cost, latency, status)
                VALUES
                    (:run_id, :step_id, :parent_step, :agent, :kind, :tool,
                     CAST(:ts AS timestamptz), :path, CAST(:record_json AS jsonb),
                     :cost, :latency, :status)
                ON CONFLICT (run_id, step_id) DO UPDATE SET
                    parent_step=EXCLUDED.parent_step, agent=EXCLUDED.agent, kind=EXCLUDED.kind,
                    tool=EXCLUDED.tool, ts=EXCLUDED.ts, path=EXCLUDED.path,
                    record_json=EXCLUDED.record_json, cost=EXCLUDED.cost,
                    latency=EXCLUDED.latency, status=EXCLUDED.status
            """), {
                "run_id": record.run_id, "step_id": record.step_id,
                "parent_step": record.parent_step, "agent": record.agent,
                "kind": record.kind, "tool": record.tool, "ts": record.ts,
                "path": str(path), "record_json": record.model_dump_json(),
                "cost": record.cost_usd, "latency": record.latency_ms,
                "status": "error" if record.error else "ok",
            })


class TraceStore:
    def __init__(self, root: str | Path, index: SqlTraceIndex):
        self.root = Path(root)
        self.index = index
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls) -> TraceStore:
        database_url = os.environ.get("DATABASE_URL")
        if not database_url:
            required = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
            missing = [name for name in required if not os.environ.get(name)]
            if missing:
                names = ", ".join(missing)
                raise RuntimeError(f"DATABASE_URL or these Postgres settings are required: {names}")
            database_url = URL.create(
                "postgresql+psycopg",
                username=os.environ["POSTGRES_USER"],
                password=os.environ["POSTGRES_PASSWORD"],
                host=os.environ.get("POSTGRES_HOST", "postgres"),
                port=int(os.environ.get("POSTGRES_PORT", "5432")),
                database=os.environ["POSTGRES_DB"],
            ).render_as_string(hide_password=False)
        return cls(os.environ.get("TRACE_DIR", "traces"), SqlTraceIndex(database_url))

    @staticmethod
    def _validate_run_id(run_id: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", run_id):
            raise ValueError("run_id must contain only letters, digits, underscore or hyphen")

    def path_for(self, run_id: str) -> Path:
        self._validate_run_id(run_id)
        return self.root / f"{run_id}.jsonl"

    def append(self, record: TraceRecord) -> Path:
        path = self.path_for(record.run_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not record.ts:
            from datetime import datetime
            record = record.model_copy(update={"ts": datetime.now(UTC).isoformat()})
        with self._lock, path.open("a", encoding="utf-8") as file:
            file.write(record.model_dump_json() + "\n")
        self.index.insert(path, record)
        return path

    def read_run(self, run_id: str) -> list[TraceRecord]:
        return self.read_from(self.root, run_id)

    @classmethod
    def read_from(cls, root: str | Path, run_id: str) -> list[TraceRecord]:
        cls._validate_run_id(run_id)
        path = Path(root) / f"{run_id}.jsonl"
        if not path.exists():
            return []
        return [TraceRecord.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def ping(self) -> None:
        self.index.ping()
