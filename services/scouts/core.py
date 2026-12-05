from __future__ import annotations

import html
import json
import logging
import re
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode, urlparse

import httpx
import yaml

LOGGER = logging.getLogger("scouts")
SOURCE_HOSTS = {
    "hn": "https://hacker-news.firebaseio.com",
    "github": "https://api.github.com",
    "producthunt": "https://api.producthunt.com",
}
PRODUCT_HUNT_QUERY = "query PostsForIdeas($first: Int!) { posts(first: $first) { edges { node { name tagline description url website } } } }"


class SourceFailure(RuntimeError):
    pass


class ScoutCollector:
    def __init__(
        self,
        *,
        m5_base_url: str,
        raw_dir: str | Path,
        client: httpx.Client | None = None,
        config: dict[str, Any] | None = None,
        retries: int | None = None,
        backoff_seconds: float | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.m5_base_url = m5_base_url.rstrip("/")
        self.raw_dir = Path(raw_dir)
        self.client = client or httpx.Client(timeout=20)
        self._owns_client = client is None
        self.config = config or load_config(os.environ.get("SCOUTS_CONFIG_PATH", "config/scouts.yaml"))
        self.retries = int(self.config.get("retries", 3) if retries is None else retries)
        self.backoff_seconds = float(self.config.get("backoff_seconds", 0.5) if backoff_seconds is None else backoff_seconds)
        self.sleep = sleep
        self._source_calls: dict[str, deque[float]] = defaultdict(deque)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def _throttle(self, source: str) -> None:
        limits = self.config["rate_limits"][source]
        maximum = int(limits["requests"])
        window = float(limits["window_seconds"])
        now = time.monotonic()
        calls = self._source_calls[source]
        while calls and now - calls[0] >= window:
            calls.popleft()
        if len(calls) >= maximum:
            wait = max(0.0, window - (now - calls[0]))
            LOGGER.info("source_rate_limit source=%s wait_seconds=%.2f", source, wait)
            self.sleep(wait)
            now = time.monotonic()
            while calls and now - calls[0] >= window:
                calls.popleft()
        calls.append(time.monotonic())

    def _fetch_json(
        self,
        *,
        source: str,
        url: str,
        run_id: str,
        method: str = "GET",
        body: dict[str, Any] | None = None,
    ) -> tuple[Any, str]:
        if source not in SOURCE_HOSTS or not url.startswith(SOURCE_HOSTS[source] + "/"):
            raise ValueError("source URL is outside the fixed official API endpoint")
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            self._throttle(source)
            try:
                response = self.client.post(
                    f"{self.m5_base_url}/fetch",
                    json={"url": url, "run_id": run_id, "method": method, "body": body},
                )
                if response.status_code == 429 or response.status_code >= 500:
                    try:
                        detail = str(response.json().get("detail", ""))
                    except (ValueError, AttributeError):
                        detail = ""
                    upstream_match = re.search(r"upstream returned HTTP (\d{3})", detail)
                    if upstream_match and int(upstream_match.group(1)) < 500 and int(upstream_match.group(1)) not in {408, 425, 429}:
                        raise SourceFailure(f"M5 upstream rejected the request with HTTP {upstream_match.group(1)}")
                    retry_after = response.headers.get("Retry-After")
                    wait = float(retry_after) if retry_after and retry_after.isdigit() else self.backoff_seconds * (2**attempt)
                    reason = detail[:160] if detail else f"M5 returned HTTP {response.status_code}"
                    raise _RetryableFetch(reason, wait)
                response.raise_for_status()
                envelope = response.json()
                upstream_status = int(envelope.get("status_code", 200))
                if upstream_status == 429 or upstream_status >= 500:
                    raise _RetryableFetch(f"upstream returned HTTP {upstream_status}", self.backoff_seconds * (2**attempt))
                if upstream_status < 200 or upstream_status >= 300:
                    raise SourceFailure(f"upstream returned HTTP {upstream_status}")
                try:
                    payload = json.loads(envelope["body"])
                except (KeyError, TypeError, json.JSONDecodeError) as exc:
                    raise SourceFailure("M5 returned a non-JSON API response") from exc
                return payload, str(envelope.get("fetched_at") or datetime.now(timezone.utc).isoformat())
            except _RetryableFetch as exc:
                last_error = exc
                if attempt >= self.retries:
                    break
                LOGGER.warning("fetch_retry source=%s attempt=%d reason=%s", source, attempt + 1, exc)
                self.sleep(exc.wait_seconds)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                last_error = exc
                status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else 0
                if status and status not in {408, 425, 429} and status < 500:
                    try:
                        detail = str(exc.response.json().get("detail", ""))[:200]
                    except (ValueError, AttributeError):
                        detail = ""
                    message = f": {detail}" if detail else ""
                    raise SourceFailure(f"M5 request failed with HTTP {status}{message}") from exc
                if attempt >= self.retries:
                    break
                wait = self.backoff_seconds * (2**attempt)
                LOGGER.warning("fetch_retry source=%s attempt=%d reason=%s", source, attempt + 1, type(exc).__name__)
                self.sleep(wait)
            except SourceFailure:
                raise
            except (ValueError, KeyError, TypeError) as exc:
                raise SourceFailure("M5 response did not match its response contract") from exc
        LOGGER.error("source_failed source=%s reason=%s", source, type(last_error).__name__ if last_error else "unknown")
        raise SourceFailure(f"{source} unavailable after {self.retries + 1} attempts") from last_error

    @staticmethod
    def _clean_text(*parts: Any) -> str:
        texts = []
        for part in parts:
            if part is None:
                continue
            text = html.unescape(str(part))
            text = re.sub(r"<[^>]+>", " ", text)
            text = re.sub(r"\s+", " ", text).strip()
            if text:
                texts.append(text)
        return "\n".join(texts)

    @staticmethod
    def _row(source: str, url: Any, fetched_at: str, text: str) -> dict[str, str] | None:
        if not isinstance(url, str) or urlparse(url).scheme not in {"https", "http"} or not urlparse(url).hostname or not text:
            return None
        return {"source": source, "url": url, "fetched_at": fetched_at, "text": text}

    def _hn(self, limit: int, run_id: str) -> list[dict[str, str]]:
        # M5 config permits 25 page fetches/run: one ID-list request plus at most 24 items.
        if limit > 24:
            raise ValueError("HN --limit cannot exceed 24 per run under the configured M5 page budget")
        ids, _ = self._fetch_json(source="hn", url=f"{SOURCE_HOSTS['hn']}/v0/topstories.json", run_id=run_id)
        if not isinstance(ids, list):
            raise SourceFailure("HN topstories response was not an ID list")
        rows: list[dict[str, str]] = []
        for item_id in ids[:limit]:
            try:
                item, fetched_at = self._fetch_json(source="hn", url=f"{SOURCE_HOSTS['hn']}/v0/item/{int(item_id)}.json", run_id=run_id)
                if not isinstance(item, dict) or item.get("type") not in {"story", "job", "poll"} or item.get("deleted") or item.get("dead"):
                    LOGGER.info("skip_item source=hn reason=not_public_story id=%s", item_id)
                    continue
                url = item.get("url") or f"https://news.ycombinator.com/item?id={int(item_id)}"
                text = self._clean_text(item.get("title"), item.get("text"))
                row = self._row("hn", url, fetched_at, text)
                if row:
                    rows.append(row)
                else:
                    LOGGER.info("skip_item source=hn reason=missing_public_fields id=%s", item_id)
            except (SourceFailure, ValueError, TypeError) as exc:
                LOGGER.warning("skip_item source=hn id=%s reason=%s", item_id, type(exc).__name__)
        return rows

    def _github(self, limit: int, run_id: str) -> list[dict[str, str]]:
        page_size = 100
        if limit > page_size * 24:
            raise ValueError("GitHub --limit cannot exceed 2,400 per run under the configured M5 page budget")
        rows = []
        for page in range(1, (limit + page_size - 1) // page_size + 1):
            url = f"{SOURCE_HOSTS['github']}/search/repositories?{urlencode({'q': 'stars:>0', 'sort': 'updated', 'order': 'desc', 'per_page': page_size, 'page': page})}"
            payload, fetched_at = self._fetch_json(source="github", url=url, run_id=run_id)
            if isinstance(payload, dict) and payload.get("message"):
                raise SourceFailure("GitHub API returned an error payload")
            items = payload.get("items") if isinstance(payload, dict) else None
            if not isinstance(items, list):
                raise SourceFailure("GitHub repository search response lacked items")
            for item in items[: max(0, limit - len(rows))]:
                if not isinstance(item, dict):
                    LOGGER.warning("skip_item source=github reason=bad_item")
                    continue
                row = self._row("github", item.get("html_url"), fetched_at, self._clean_text(item.get("name"), item.get("description")))
                if row:
                    rows.append(row)
                else:
                    LOGGER.warning("skip_item source=github reason=missing_public_fields")
            if len(rows) >= limit or len(items) < page_size:
                break
        return rows

    def _producthunt(self, limit: int, run_id: str) -> list[dict[str, str]]:
        body = {"query": PRODUCT_HUNT_QUERY, "variables": {"first": limit}}
        payload, fetched_at = self._fetch_json(source="producthunt", url=f"{SOURCE_HOSTS['producthunt']}/v2/api/graphql", run_id=run_id, method="POST", body=body)
        if not isinstance(payload, dict) or payload.get("errors"):
            raise SourceFailure("Product Hunt GraphQL returned errors")
        edges = payload.get("data", {}).get("posts", {}).get("edges")
        if not isinstance(edges, list):
            raise SourceFailure("Product Hunt posts response lacked edges")
        rows = []
        for edge in edges[:limit]:
            node = edge.get("node") if isinstance(edge, dict) else None
            if not isinstance(node, dict):
                LOGGER.warning("skip_item source=producthunt reason=bad_item")
                continue
            text = self._clean_text(node.get("name"), node.get("tagline"), node.get("description"))
            row = self._row("producthunt", node.get("url"), fetched_at, text)
            if row:
                rows.append(row)
            else:
                LOGGER.warning("skip_item source=producthunt reason=missing_public_fields")
        return rows

    def collect(self, source: str, *, limit: int, run_id: str) -> list[dict[str, str]]:
        if source not in SOURCE_HOSTS:
            raise ValueError(f"unsupported source: {source}")
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if not run_id:
            raise ValueError("run_id is required")
        methods = {"hn": self._hn, "github": self._github, "producthunt": self._producthunt}
        rows = methods[source](limit, run_id)
        day = rows[0]["fetched_at"][:10] if rows else datetime.now(timezone.utc).date().isoformat()
        output = self.raw_dir / source / f"{day}.jsonl"
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("a", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        LOGGER.info("collection_complete source=%s rows=%d output=%s", source, len(rows), output)
        return rows


class _RetryableFetch(Exception):
    def __init__(self, message: str, wait_seconds: float) -> None:
        super().__init__(message)
        self.wait_seconds = max(0.0, wait_seconds)


def load_config(path: str | Path = "config/scouts.yaml") -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as stream:
        value = yaml.safe_load(stream)
    if not isinstance(value, dict) or not isinstance(value.get("rate_limits"), dict):
        raise RuntimeError("Scouts config must define per-source rate limits")
    for source in SOURCE_HOSTS:
        limits = value["rate_limits"].get(source)
        if not isinstance(limits, dict) or int(limits.get("requests", 0)) < 1 or int(limits.get("window_seconds", 0)) < 1:
            raise RuntimeError(f"Scouts config has invalid rate limit for {source}")
    return value
