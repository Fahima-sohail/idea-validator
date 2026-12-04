from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class PromptRegistry:
    def __init__(self, root: str | Path = "prompts"):
        self.root = Path(root)

    def load(self, agent: str) -> tuple[str, str]:
        path = self.root / f"{agent}@v1.txt"
        if not path.is_file():
            raise FileNotFoundError(f"versioned prompt not found for {agent}")
        version = path.stem.split("@", 1)[1]
        return version, path.read_text(encoding="utf-8").strip()

    def build(self, agent: str, context: dict[str, Any]) -> tuple[str, str]:
        version, instructions = self.load(agent)
        prompt = json.dumps({
            "agent": agent,
            "prompt_version": version,
            "instructions": instructions,
            "context": context,
        }, ensure_ascii=False, sort_keys=True)
        return version, prompt
