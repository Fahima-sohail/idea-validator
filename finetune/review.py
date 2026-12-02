"""Review and correct draft scorer examples, one at a time.

Guide §6.1: the default review population is the test split, selected by idea_id.
The script does not create examples or labels; it only edits existing JSONL rows.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any


def load_split(path: Path) -> set[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("status") == "DRAFT" and not data.get("test_idea_ids"):
        return set()
    ids = data.get("test_idea_ids")
    if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
        raise ValueError("split.json must contain a test_idea_ids string list")
    if len(ids) != len(set(ids)):
        raise ValueError("test_idea_ids contains duplicates")
    train_ids = set(data.get("train_idea_ids", []))
    overlap = train_ids.intersection(ids)
    if overlap:
        raise ValueError(f"idea ids appear in both splits: {', '.join(sorted(overlap))}")
    return set(ids)


def read_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON on line {line_number}: {exc.msg}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"line {line_number} must contain a JSON object")
        row.setdefault("checked", False)
        rows.append(row)
    return rows


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows)
    fd, temporary_name = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def assistant_message(row: dict[str, Any]) -> dict[str, Any]:
    messages = row.get("messages")
    if not isinstance(messages, list):
        raise ValueError("example messages must be a list")
    found = [item for item in messages if isinstance(item, dict) and item.get("role") == "assistant"]
    if len(found) != 1 or not isinstance(found[0].get("content"), str):
        raise ValueError("example must have exactly one assistant message with text content")
    return found[0]


def validate_label(text: str) -> dict[str, Any]:
    try:
        label = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"assistant label is not valid JSON: {exc.msg}") from exc
    if not isinstance(label, dict):
        raise ValueError("assistant label must be a JSON object")
    score = label.get("score")
    confidence = label.get("confidence")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 5:
        raise ValueError("score must be numeric and in the inclusive range 0–5")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise ValueError("confidence must be numeric and in the inclusive range 0–1")
    if not isinstance(label.get("evidence_ids"), list) or not all(isinstance(x, str) for x in label["evidence_ids"]):
        raise ValueError("evidence_ids must be a list of strings")
    if not isinstance(label.get("reason"), str) or not label["reason"].strip():
        raise ValueError("reason must be a non-empty string")
    return label


def show_row(index: int, total: int, row: dict[str, Any]) -> None:
    print(f"\n[{index}/{total}] idea_id={row.get('idea_id')} dimension={row.get('dimension')} rubric={row.get('rubric_version')} model={row.get('model')}")
    for message in row.get("messages", []):
        if isinstance(message, dict) and message.get("role") in {"user", "assistant"}:
            print(f"--- {message['role']} ---")
            print(message.get("content", ""))


def review(path: Path, split_path: Path, split_name: str = "test", input_fn=input) -> tuple[int, int]:
    rows = read_rows(path)
    if not rows:
        print(f"DRAFT: no examples to review in {path}")
        return 0, 0
    if split_name == "all":
        selected = {row.get("idea_id") for row in rows}
    else:
        selected = load_split(split_path)
    candidates = [row for row in rows if row.get("idea_id") in selected]
    if not candidates:
        print(f"DRAFT: no examples in the {split_name} split; no records changed")
        return 0, 0
    checked = 0
    for row in candidates:
        if row.get("checked") is True:
            checked += 1
            continue
        show_row(rows.index(row) + 1, len(rows), row)
        action = input_fn("[a]ccept / [e]dit label / [s]kip / [q]uit: ").strip().lower()
        if action == "q":
            break
        if action == "s":
            continue
        assistant = assistant_message(row)
        if action == "e":
            print("Enter the corrected assistant JSON on one line:")
            corrected = input_fn("label> ")
            try:
                normalized = validate_label(corrected)
            except ValueError as exc:
                print(f"Not saved: {exc}")
                continue
            assistant["content"] = json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))
        elif action == "a":
            try:
                validate_label(assistant["content"])
            except ValueError as exc:
                print(f"Cannot accept invalid label: {exc}")
                continue
        else:
            print("Choose a, e, s, or q.")
            continue
        row["checked"] = True
        write_rows(path, rows)
        checked += 1
        print("Saved checked=true.")
    return checked, len(candidates)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review draft scorer examples; defaults to examples in the test split.")
    parser.add_argument("--data", type=Path, default=Path("finetune/data/draft.jsonl"))
    parser.add_argument("--split-file", type=Path, default=Path("finetune/data/split.json"))
    parser.add_argument("--split", choices=("test", "all"), default="test")
    args = parser.parse_args(argv)
    try:
        checked, candidates = review(args.data, args.split_file, args.split)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"review error: {exc}", file=sys.stderr)
        return 2
    print(f"checked_this_session={checked} candidates={candidates}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
