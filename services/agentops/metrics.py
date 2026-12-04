from __future__ import annotations

from collections import defaultdict

from libs.schemas import TraceRecord


def calculate_metrics(records: list[TraceRecord]) -> dict:
    costs: dict[str, float] = defaultdict(float)
    agent_latencies: dict[str, list[int]] = defaultdict(list)
    cache_checks = 0
    cache_hits = 0
    fallbacks = approvals = blocked_injections = 0
    for record in records:
        costs[record.run_id] += record.cost_usd
        agent_latencies[record.agent].append(record.latency_ms)
        cache_checks += int(record.kind == "tool_call" or record.cache_hit)
        cache_hits += int(record.cache_hit)
        fallbacks += int("fallback" in record.signals)
        approvals += int("approval" in record.signals)
        blocked_injections += int("blocked_injection" in record.signals)
    return {
        "cost_per_run": dict(costs),
        "latency_per_agent_ms": {
            agent: sum(values) / len(values) for agent, values in agent_latencies.items()
        },
        "cache_hit_rate": cache_hits / cache_checks if cache_checks else 0.0,
        "fallbacks": fallbacks,
        "approvals": approvals,
        "blocked_injections": blocked_injections,
    }
