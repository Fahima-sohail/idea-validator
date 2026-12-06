from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from jobs.ingestion.pipeline import IngestionPipeline, backfill_missing_chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest public M5 scout JSONL into M6")
    parser.add_argument("--raw-dir", default=os.getenv("SCOUTS_RAW_DIR", "data/raw"))
    parser.add_argument("--backfill-missing-chunks", action="store_true",
                        help="index existing cards that have exact source links but no KB chunks")
    args = parser.parse_args()
    database_url = os.environ["DATABASE_URL"]
    vector_path = os.getenv("VECTOR_DB_PATH", "data/vector_store/kb.sqlite3")
    model = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    cache = os.getenv("FASTEMBED_CACHE_PATH", ".cache/fastembed")
    pipeline = IngestionPipeline(database_url, vector_path, model, cache)
    if args.backfill_missing_chunks:
        print(json.dumps(backfill_missing_chunks(pipeline), sort_keys=True))
        return
    for file_path in sorted(Path(args.raw_dir).rglob("*.jsonl")):
        source = file_path.parent.name
        results = pipeline.ingest_file(file_path, source)
        print(json.dumps({"file": str(file_path), "source": source, **results}, sort_keys=True))


if __name__ == "__main__":
    main()
