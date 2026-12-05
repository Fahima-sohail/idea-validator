from __future__ import annotations

import argparse
import logging
import os
import uuid

from services.scouts.core import ScoutCollector, SourceFailure


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect public ideas through the M5 Tool Layer")
    parser.add_argument("--source", required=True, choices=("hn", "github", "producthunt"))
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    logging.basicConfig(level=os.environ.get("SCOUTS_LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
    m5_base_url = os.environ.get("M5_BASE_URL", "http://tools:8000")
    raw_dir = os.environ.get("SCOUTS_RAW_DIR", "data/raw")
    collector = ScoutCollector(m5_base_url=m5_base_url, raw_dir=raw_dir)
    try:
        rows = collector.collect(args.source, limit=args.limit, run_id=f"scouts-{uuid.uuid4().hex}")
        print(f"source={args.source} collected={len(rows)}")
        return 0
    except (SourceFailure, ValueError, OSError) as exc:
        logging.getLogger("scouts").error("collection_failed source=%s reason=%s", args.source, exc)
        return 1
    finally:
        collector.close()


if __name__ == "__main__":
    raise SystemExit(main())
