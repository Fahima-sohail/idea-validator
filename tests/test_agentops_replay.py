from services.agentops.replay import recorded_tool_results
from services.agentops.storage import TraceStore
from libs.schemas import TraceRecord


class MemoryIndex:
    def insert(self, _path, _record):
        pass


def test_tool_results_are_available_to_replay(tmp_path):
    store = TraceStore(tmp_path / "traces", MemoryIndex())
    store.append(TraceRecord(run_id="run-test", step_id=1, agent="m6", kind="tool_call",
                             tool="search_kb", input={}, output={"evidence": ["e1"]}))
    tape = recorded_tool_results(store.read_run("run-test"))
    assert tape["search_kb"].popleft() == {"evidence": ["e1"]}
