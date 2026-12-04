from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

import sqlite_vec


class EmbeddedVectorStore:
    """SQLite/SQLite-Vec store; the database is one persistent volume file."""

    def __init__(self, path: str | Path, dimension: int = 384):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.dimension = dimension
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.enable_load_extension(True)
        sqlite_vec.load(connection)
        connection.enable_load_extension(False)
        return connection

    def initialize(self) -> None:
        with self.connect() as db:
            db.execute(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS embeddings USING vec0(chunk_id TEXT PRIMARY KEY, embedding FLOAT[{self.dimension}])"
            )
            db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(chunk_id UNINDEXED, text)")

    def upsert(self, chunk_id: str, text: str, vector: Iterable[float]) -> None:
        encoded = json.dumps([float(value) for value in vector])
        with self.connect() as db:
            db.execute("DELETE FROM embeddings WHERE chunk_id = ?", (chunk_id,))
            db.execute("INSERT INTO embeddings(chunk_id, embedding) VALUES (?, ?)", (chunk_id, encoded))
            db.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (chunk_id,))
            db.execute("INSERT INTO chunks_fts(chunk_id, text) VALUES (?, ?)", (chunk_id, text))

    def search_vector(self, vector: Iterable[float], limit: int) -> list[tuple[str, float]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT chunk_id, distance FROM embeddings WHERE embedding MATCH ? AND k = ? ORDER BY distance",
                (json.dumps([float(value) for value in vector]), limit),
            ).fetchall()
        return [(str(key), float(score)) for key, score in rows]

    def search_text(self, query: str, limit: int) -> list[tuple[str, float]]:
        terms = [term for term in query.split() if term.isalnum()]
        if not terms:
            return []
        expression = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
        with self.connect() as db:
            rows = db.execute(
                "SELECT chunk_id, bm25(chunks_fts) AS score FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY score LIMIT ?",
                (expression, limit),
            ).fetchall()
        return [(str(key), float(score)) for key, score in rows]
