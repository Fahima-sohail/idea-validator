from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import os
from collections import defaultdict, deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from libs.schemas import TraceRecord


def load_records(run_id: str, trace_dir: str | Path = "traces") -> list[TraceRecord]:
    path = Path(trace_dir) / f"{run_id}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"trace file not found for run {run_id}")
    return [TraceRecord.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def recorded_tool_results(records: list[TraceRecord]) -> dict[str, deque[Any]]:
    results: dict[str, deque[Any]] = defaultdict(deque)
    for record in records:
        if record.kind in {"tool_call", "llm_call"} and record.tool in {"search_kb", "validate", "check"}:
            results[record.tool].append(record.output)
    return dict(results)


async def replay_run(run_id: str, runner: Callable[..., Any], trace_dir: str | Path = "traces") -> Any:
    records = load_records(run_id, trace_dir)
    return await runner(run_id=run_id, replay_results=recorded_tool_results(records), trace_dir=str(trace_dir))


def _load_callable(path: str) -> Callable[..., Any]:
    module_name, name = path.split(":", 1)
    return getattr(importlib.import_module(module_name), name)


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay an orchestrator run using saved tool results")
    parser.add_argument("run_id")
    parser.add_argument("--trace-dir", default=os.environ.get("TRACE_DIR", "traces"))
    parser.add_argument("--runner", default="services.orchestrator.runtime:replay_run")
    args = parser.parse_args()
    runner = _load_callable(args.runner)
    result = asyncio.run(replay_run(args.run_id, runner, args.trace_dir))
    print(json.dumps(result, default=str))


if __name__ == "__main__":
    main()
