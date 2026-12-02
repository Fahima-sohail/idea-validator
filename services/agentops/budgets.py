from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BudgetLimits:
    tokens: int
    pages: int
    steps: int
    cost_usd: float

    @classmethod
    def from_mapping(cls, values: dict) -> "BudgetLimits":
        limits = cls(
            tokens=int(values["tokens"]), pages=int(values["pages"]),
            steps=int(values["steps"]), cost_usd=float(values["cost_usd"]),
        )
        if any(value <= 0 for value in (limits.tokens, limits.pages, limits.steps, limits.cost_usd)):
            raise ValueError("all M13 budget caps must be positive values in config/agentops.yaml")
        return limits


@dataclass(frozen=True)
class BudgetResult:
    allowed: bool
    exceeded: tuple[str, ...]
    usage: dict[str, float | int]


class BudgetLedger:
    def __init__(self, limits: BudgetLimits, usage: dict[str, float | int] | None = None):
        self.limits = limits
        self.usage = {"tokens": 0, "pages": 0, "steps": 0, "cost_usd": 0.0}
        if usage:
            self.usage.update(usage)

    def check(self, *, tokens: int = 0, pages: int = 0, steps: int = 1, cost_usd: float = 0) -> BudgetResult:
        projected = {
            "tokens": self.usage["tokens"] + tokens,
            "pages": self.usage["pages"] + pages,
            "steps": self.usage["steps"] + steps,
            "cost_usd": self.usage["cost_usd"] + cost_usd,
        }
        exceeded = tuple(key for key, cap in self.limits.__dict__.items() if projected[key] > cap)
        return BudgetResult(not exceeded, exceeded, projected)

    def add(self, *, tokens: int = 0, pages: int = 0, steps: int = 1, cost_usd: float = 0) -> None:
        for key, amount in {"tokens": tokens, "pages": pages, "steps": steps, "cost_usd": cost_usd}.items():
            self.usage[key] += amount
