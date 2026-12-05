from libs.schemas import TraceRecord
from services.agentops.budgets import BudgetLedger, BudgetLimits
from services.agentops.metrics import calculate_metrics
from services.agentops.storage import TraceStore


class MemoryIndex:
    def __init__(self):
        self.records = []

    def insert(self, path, record):
        self.records.append((path, record))


def trace(step_id=1, **updates):
    base = {"run_id": "run-test", "step_id": step_id, "parent_step": None,
            "agent": "scorer", "kind": "tool_call", "tool": "score",
            "input": {}, "output": {}, "tokens_in": 10, "tokens_out": 2,
            "cost_usd": 0.01, "latency_ms": 20, "retries": 0,
            "model": None, "cache_hit": False, "error": None}
    base.update(updates)
    return TraceRecord.model_validate(base)


def test_trace_store_writes_jsonl_and_indexes(tmp_path):
    index = MemoryIndex()
    store = TraceStore(tmp_path / "traces", index)
    record = trace()
    path = store.append(record)
    assert path.exists()
    assert store.read_run("run-test")[0].step_id == 1
    assert len(index.records) == 1


def test_metrics_are_aggregated_from_trace_records(tmp_path):
    store = TraceStore(tmp_path / "traces", MemoryIndex())
    store.append(trace(step_id=1, signals=["fallback", "blocked_injection"], cache_hit=True))
    store.append(trace(step_id=2, agent="critic", kind="tool_call", tool="check", signals=["approval"]))
    metrics = calculate_metrics(store.read_run("run-test"))
    assert metrics["cost_per_run"]["run-test"] == 0.02
    assert metrics["cache_hit_rate"] == 0.5
    assert metrics["fallbacks"] == 1
    assert metrics["approvals"] == 1
    assert metrics["blocked_injections"] == 1


def test_budget_ledger_stops_at_configured_cap():
    limits = BudgetLimits(tokens=100, pages=3, steps=4, cost_usd=0.2)
    ledger = BudgetLedger(limits)
    assert ledger.check(tokens=90, pages=1, steps=1, cost_usd=0.1).allowed
    result = ledger.check(tokens=101, pages=1, steps=1, cost_usd=0.1)
    assert not result.allowed
    assert "tokens" in result.exceeded


def test_trace_store_builds_safe_postgres_url_from_secret_components(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_USER", "local_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "value/with@reserved:chars")
    monkeypatch.setenv("POSTGRES_DB", "local_db")
    monkeypatch.setenv("POSTGRES_HOST", "postgres")
    monkeypatch.setenv("POSTGRES_PORT", "5432")

    store = TraceStore.from_env()
    url = store.index.engine.url

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "local_user"
    assert url.password == "value/with@reserved:chars"
    assert url.host == "postgres"
    assert url.port == 5432
    assert url.database == "local_db"
