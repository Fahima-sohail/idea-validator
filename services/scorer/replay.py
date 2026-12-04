"""File-backed recorder and replay source for deterministic scorer tests."""
import hashlib
import json
from pathlib import Path


class ResponseTape:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    @staticmethod
    def key(prompt: str) -> str:
        return hashlib.sha256(prompt.encode("utf-8")).hexdigest()

    def record(self, prompt: str, response: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"key": self.key(prompt), "response": response}, ensure_ascii=False) + "\n")

    def replay(self, prompt: str) -> str:
        if not self.path.exists():
            raise KeyError("No recorded responses")
        for line in self.path.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            if item["key"] == self.key(prompt):
                return item["response"]
        raise KeyError("No matching recorded response")
