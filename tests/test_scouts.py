from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

from services.scouts.app import health, ready
from services.scouts.core import ScoutCollector, SourceFailure

FIXTURES = Path(__file__).parent / "fixtures" / "scouts"


def test_scouts_health_and_ready():
    assert health() == {"status": "ok"}
    assert ready() == {"status": "ready"}


def response_body(payload: object) -> httpx.Response:
    return httpx.Response(200, json=payload)


def test_hn_fixture_is_fetched_only_via_m5_and_written_as_public_jsonl(tmp_path):
    seen = []
    top = json.loads((FIXTURES / "hn_topstories.json").read_text())
    story = json.loads((FIXTURES / "hn_story.json").read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        target = seen[-1]["url"]
        if target.endswith("topstories.json"):
            return response_body({"url": target, "status_code": 200, "content_type": "application/json", "body": json.dumps(top), "fetched_at": "2026-12-04T00:00:00Z", "cache_hit": False, "removed": {}})
        return response_body({"url": target, "status_code": 200, "content_type": "application/json", "body": json.dumps(story), "fetched_at": "2026-12-04T00:00:00Z", "cache_hit": False, "removed": {}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    collector = ScoutCollector(m5_base_url="http://m5.test", raw_dir=tmp_path, client=client, sleep=lambda _seconds: None)
    items = collector.collect("hn", limit=1, run_id="fixture-run")

    assert len(items) == 1
    assert len(seen) == 2
    assert all(call["url"].startswith("https://hacker-news.firebaseio.com/") for call in seen)
    assert all(call["run_id"] == "fixture-run" for call in seen)
    path = tmp_path / "hn" / "2026-12-04.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows == [{"source": "hn", "url": "https://example.org/post", "fetched_at": "2026-12-04T00:00:00Z", "text": "Public idea\nA public pain point."}]
    assert "author" not in rows[0]
    client.close()


def test_github_and_producthunt_recorded_responses_are_parsed(tmp_path):
    github = json.loads((FIXTURES / "github_search.json").read_text())
    producthunt = json.loads((FIXTURES / "producthunt_posts.json").read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        fetch_request = json.loads(request.content)
        if fetch_request["url"].startswith("https://api.github.com/"):
            body = github
        else:
            body = producthunt
        return response_body({"url": fetch_request["url"], "status_code": 200, "content_type": "application/json", "body": json.dumps(body), "fetched_at": "2026-12-04T00:00:00Z", "cache_hit": False, "removed": {}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    collector = ScoutCollector(m5_base_url="http://m5.test", raw_dir=tmp_path, client=client, sleep=lambda _seconds: None)
    assert collector.collect("github", limit=1, run_id="github-run")[0]["text"].startswith("open-tool\n")
    assert collector.collect("producthunt", limit=1, run_id="ph-run")[0]["text"].startswith("Launch idea\nA public product tagline")
    assert len(list((tmp_path / "github").glob("*.jsonl"))) == 1
    assert len(list((tmp_path / "producthunt").glob("*.jsonl"))) == 1
    client.close()


def test_github_limit_paginates_without_exceeding_per_page_max(tmp_path):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        target = json.loads(request.content)["url"]
        page = int(parse_qs(urlparse(target).query)["page"][0])
        requests.append(target)
        count = 100 if page == 1 else 1
        items = [{"name": f"repo-{page}-{i}", "html_url": f"https://github.com/example/repo-{page}-{i}", "description": "Public project"} for i in range(count)]
        return response_body({"url": target, "status_code": 200, "content_type": "application/json", "body": json.dumps({"items": items}), "fetched_at": "2026-12-04T00:00:00Z", "cache_hit": False, "removed": {}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    collector = ScoutCollector(m5_base_url="http://m5.test", raw_dir=tmp_path, client=client, sleep=lambda _seconds: None)
    assert len(collector.collect("github", limit=101, run_id="paged-github-run")) == 101
    assert len(requests) == 2
    assert all(int(parse_qs(urlparse(target).query)["per_page"][0]) == 100 for target in requests)
    client.close()


def test_empty_source_writes_empty_file_without_fabricating_rows(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        fetch_request = json.loads(request.content)
        return response_body({"url": fetch_request["url"], "status_code": 200, "content_type": "application/json", "body": "[]", "fetched_at": "2026-12-04T00:00:00Z", "cache_hit": False, "removed": {}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    collector = ScoutCollector(m5_base_url="http://m5.test", raw_dir=tmp_path, client=client, sleep=lambda _seconds: None)
    assert collector.collect("hn", limit=4, run_id="empty-run") == []
    output_day = datetime.now(timezone.utc).date().isoformat()
    assert (tmp_path / "hn" / f"{output_day}.jsonl").read_text(encoding="utf-8") == ""
    client.close()


def test_bad_hn_items_are_skipped_and_no_row_is_invented(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        fetch_request = json.loads(request.content)
        body = [999] if fetch_request["url"].endswith("topstories.json") else {"id": 999, "type": "comment", "text": "not a product idea"}
        return response_body({"url": fetch_request["url"], "status_code": 200, "content_type": "application/json", "body": json.dumps(body), "fetched_at": "2026-12-04T00:00:00Z", "cache_hit": False, "removed": {}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    collector = ScoutCollector(m5_base_url="http://m5.test", raw_dir=tmp_path, client=client, sleep=lambda _seconds: None)
    assert collector.collect("hn", limit=1, run_id="bad-item-run") == []
    output_day = datetime.now(timezone.utc).date().isoformat()
    assert (tmp_path / "hn" / f"{output_day}.jsonl").read_text(encoding="utf-8") == ""
    client.close()


def test_retry_then_skip_bad_items_and_source_failure_is_reported(tmp_path):
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"detail": "fixture outage"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    collector = ScoutCollector(m5_base_url="http://m5.test", raw_dir=tmp_path, client=client, retries=2, sleep=lambda _seconds: None)
    try:
        try:
            collector.collect("github", limit=1, run_id="failed-run")
        except SourceFailure:
            pass
        else:
            raise AssertionError("unavailable source should be reported")
        assert calls == 3
    finally:
        client.close()


def test_upstream_auth_failure_is_not_retried(tmp_path):
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(502, json={"detail": "upstream returned HTTP 401"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    collector = ScoutCollector(m5_base_url="http://m5.test", raw_dir=tmp_path, client=client, sleep=lambda _seconds: None)
    try:
        try:
            collector.collect("producthunt", limit=1, run_id="auth-failure-run")
        except SourceFailure as exc:
            assert "401" in str(exc)
        else:
            raise AssertionError("upstream authorization failure should be surfaced")
        assert calls == 1
    finally:
        client.close()
