from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from typing import Any

import httpx


class ToolError(RuntimeError):
    status_code = 502


class DomainBlocked(ToolError):
    status_code = 403


class RobotsDenied(ToolError):
    status_code = 403


class RateLimited(ToolError):
    status_code = 429

    def __init__(self, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class UpstreamRateLimited(RateLimited):
    def __init__(self, message: str, retry_after: str | None = None):
        super().__init__(message, retry_after)


class BudgetExceeded(ToolError):
    status_code = 429


class UpstreamFailure(ToolError):
    status_code = 502


INJECTION_PATTERNS = (
    re.compile(r"[^.!?\n]*(?:ignore\s+(?:all\s+)?previous\s+instructions)[^.!?\n]*[.!?]?", re.I),
    re.compile(r"[^.!?\n]*(?:system\s+prompt|developer\s+message)[^.!?\n]*[.!?]?", re.I),
    re.compile(r"[^.!?\n]*(?:reveal|print|show|expose)\s+(?:the\s+)?(?:hidden\s+)?(?:system\s+)?prompt[^.!?\n]*[.!?]?", re.I),
    re.compile(r"[^.!?\n]*(?:disregard|forget)\s+(?:all\s+)?(?:prior|previous)\s+(?:instructions|rules)[^.!?\n]*[.!?]?", re.I),
)
ZERO_WIDTH = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
HIDDEN_STYLE = re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?|font-size\s*:\s*0(?:px|em|rem|%)?|height\s*:\s*0(?:px|em|rem|%)?|width\s*:\s*0(?:px|em|rem|%)?)", re.I)


class VisibleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_stack: list[bool] = []
        self.removed = {"comments": 0, "hidden": 0}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.casefold(): value for key, value in attrs}
        style = values.get("style") or ""
        hidden = tag.casefold() in {"script", "style", "template", "noscript"}
        hidden = hidden or "hidden" in values or str(values.get("aria-hidden", "")).casefold() == "true"
        hidden = hidden or bool(HIDDEN_STYLE.search(style))
        self.hidden_stack.append(hidden or any(self.hidden_stack))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, _tag: str) -> None:
        if self.hidden_stack:
            self.hidden_stack.pop()

    def handle_data(self, data: str) -> None:
        if any(self.hidden_stack):
            if data.strip():
                self.removed["hidden"] += 1
        else:
            self.parts.append(data)

    def handle_comment(self, _data: str) -> None:
        self.removed["comments"] += 1


def sanitize_string(value: str) -> tuple[str, dict[str, int]]:
    removed = {"instructions": 0, "hidden": 0, "comments": 0, "zero_width": 0}
    stripped = ZERO_WIDTH.findall(value)
    removed["zero_width"] = len(stripped)
    value = ZERO_WIDTH.sub("", value)
    removed["instructions"] = sum(len(pattern.findall(value)) for pattern in INJECTION_PATTERNS)
    parser = VisibleHTML()
    parser.feed(value)
    parser.close()
    visible = " ".join(" ".join(parser.parts).split())
    removed.update(parser.removed)
    for pattern in INJECTION_PATTERNS:
        visible = pattern.sub("[REMOVED MODEL-DIRECTED TEXT]", visible)
    return visible, removed


def sanitize_payload(value: Any) -> tuple[Any, dict[str, int]]:
    totals = {"instructions": 0, "hidden": 0, "comments": 0, "zero_width": 0}
    def clean(item: Any) -> Any:
        if isinstance(item, str):
            sanitized, counts = sanitize_string(item)
            for key, count in counts.items():
                totals[key] += count
            return sanitized
        if isinstance(item, list):
            return [clean(child) for child in item]
        if isinstance(item, dict):
            return {key: clean(child) for key, child in item.items()}
        return item
    return clean(value), totals


class ToolLayer:
    def __init__(self, config: dict[str, Any], *, cache_dir: Path | str | None = None, base_url: str | None = None):
        self.config = config
        self.allowed_domains = {str(domain).casefold().rstrip(".") for domain in config.get("allowed_domains", [])}
        self.api_domains = {str(domain).casefold().rstrip(".") for domain in config.get("api_domains", [])}
        self.rate_limits = config.get("rate_limits", {})
        self.cache_ttl = float(config.get("cache_ttl_seconds", 3600))
        self.page_budget = int(config.get("per_run_page_budget", 10))
        self.user_agent = str(config.get("user_agent", "IdeaValidatorBot/1.0"))
        self.timeout = float(config.get("timeout_seconds", 15))
        self.cache_dir = Path(cache_dir or os.environ.get("TOOL_CACHE_DIR", "data/cache/tools"))
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.base_url = base_url
        self._robots: dict[str, tuple[float, str]] = {}
        self._rate_events: dict[str, deque[float]] = defaultdict(deque)
        self._run_pages: dict[str, int] = defaultdict(int)
        self._lock = threading.Lock()
        self._counts = {"fetches": 0, "cache_hits": 0, "blocked_injections": 0}

    def _validate_url(self, url: str) -> tuple[Any, str]:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").casefold().rstrip(".")
        if parsed.scheme not in {"https", "http"} or not host or parsed.username or parsed.password:
            raise DomainBlocked("only valid HTTP(S) URLs without embedded credentials are accepted")
        if host not in self.allowed_domains:
            raise DomainBlocked(f"domain is not allow-listed: {host}")
        if parsed.scheme != "https" and host not in {"localhost", "127.0.0.1", "::1"}:
            raise DomainBlocked("HTTPS is required for non-local fetches")
        try:
            port = parsed.port
        except ValueError as exc:
            raise DomainBlocked("URL port is invalid") from exc
        if parsed.scheme == "https" and port not in {None, 443}:
            raise DomainBlocked("non-standard HTTPS ports are not allowed")
        if self.base_url:
            local = urlsplit(self.base_url)
            parsed = parsed._replace(scheme=local.scheme, netloc=local.netloc)
        return parsed, host

    def _rate_check(self, host: str) -> None:
        policy = self.rate_limits.get(host, {})
        limit = int(policy.get("requests", 60))
        window = float(policy.get("window_seconds", 60))
        now = time.monotonic()
        with self._lock:
            events = self._rate_events[host]
            while events and now - events[0] >= window:
                events.popleft()
            if len(events) >= limit:
                retry_after = str(max(1, int(window - (now - events[0])) + 1)) if events else None
                raise RateLimited(f"configured per-domain request limit reached for {host}", retry_after)
            events.append(now)

    def _budget_check_and_charge(self, run_id: str) -> None:
        if not run_id:
            raise ValueError("run_id is required for per-run page budgeting")
        with self._lock:
            if self._run_pages[run_id] >= self.page_budget:
                raise BudgetExceeded(f"per-run page budget of {self.page_budget} is exhausted")
            self._run_pages[run_id] += 1

    def _cache_path(self, method: str, url: str, body: Any) -> Path:
        canonical = json.dumps([method, url, body], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _read_cache(self, path: Path) -> dict[str, Any] | None:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if time.time() - float(payload["cached_at"]) <= self.cache_ttl:
                return payload["response"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return None

    def _write_cache(self, path: Path, response: dict[str, Any]) -> None:
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"cached_at": time.time(), "response": response}, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, path)

    def _auth_headers(self, host: str) -> dict[str, str]:
        headers = {"User-Agent": self.user_agent, "Accept": "application/json, text/plain, text/html;q=0.9, */*;q=0.8"}
        if host == "api.producthunt.com" and os.environ.get("PRODUCTHUNT_TOKEN"):
            headers["Authorization"] = f"Bearer {os.environ['PRODUCTHUNT_TOKEN']}"
        llm_base = os.environ.get("LLM_BASE_URL", "")
        llm_host = (urlsplit(llm_base).hostname or "").casefold().rstrip(".")
        llm_key = os.environ.get("LLM_API_KEY", "")
        if host in self.api_domains and llm_host == host and llm_key:
            headers["Authorization"] = f"Bearer {llm_key}"
        return headers

    async def _request(self, method: str, url: str, host: str, body: Any = None,
                       timeout_seconds: float | None = None) -> httpx.Response:
        self._rate_check(host)
        headers = self._auth_headers(host)
        async with httpx.AsyncClient(timeout=timeout_seconds or self.timeout, follow_redirects=False) as client:
            try:
                response = await client.request(method, url, headers=headers, json=body if method == "POST" else None)
            except httpx.HTTPError as exc:
                raise UpstreamFailure(f"upstream request failed ({type(exc).__name__})") from exc
        if 300 <= response.status_code < 400:
            raise UpstreamFailure("redirects are not followed by the controlled tool layer")
        exhausted = response.status_code == 429 or (
            response.status_code == 403 and response.headers.get("x-ratelimit-remaining") == "0"
        )
        if exhausted:
            retry_after = response.headers.get("retry-after")
            if retry_after is None and response.headers.get("x-ratelimit-reset"):
                try:
                    retry_after = str(max(1, int(float(response.headers["x-ratelimit-reset"]) - time.time())))
                except ValueError:
                    retry_after = None
            raise UpstreamRateLimited(f"upstream rate limit reached (HTTP {response.status_code})", retry_after)
        return response

    async def _robots_text(self, parsed: Any, host: str) -> str:
        origin = f"{parsed.scheme}://{parsed.netloc}"
        now = time.monotonic()
        cached = self._robots.get(origin)
        if cached and now - cached[0] <= self.cache_ttl:
            return cached[1]
        response = await self._request("GET", f"{origin}/robots.txt", host)
        if response.status_code in {404, 410}:
            text = ""
        elif response.status_code == 200:
            text = response.text
        else:
            raise UpstreamFailure(f"robots.txt could not be checked (HTTP {response.status_code})")
        self._robots[origin] = (now, text)
        return text

    def _can_fetch(self, robots: str, user_agent: str, url: str) -> bool:
        parser = RobotFileParser()
        parser.parse(robots.splitlines())
        return parser.can_fetch(user_agent, url)

    def _sanitize_response(self, response: httpx.Response) -> tuple[str, dict[str, int]]:
        raw = response.text
        content_type = response.headers.get("content-type", "").casefold()
        if "json" in content_type:
            try:
                payload = response.json()
            except ValueError:
                payload = raw
            cleaned, removed = sanitize_payload(payload)
            body = json.dumps(cleaned, ensure_ascii=False, separators=(",", ":")) if not isinstance(cleaned, str) else cleaned
        else:
            body, removed = sanitize_string(raw)
        with self._lock:
            self._counts["blocked_injections"] += removed["instructions"]
        return body, removed

    async def fetch(self, request: dict[str, Any]) -> dict[str, Any]:
        url = str(request.get("url", ""))
        parsed, host = self._validate_url(url)
        method = str(request.get("method", "GET")).upper()
        if method not in {"GET", "POST"}:
            raise ValueError("only GET and POST methods are supported")
        body = request.get("body")
        if method == "GET" and body is not None:
            raise ValueError("a JSON body is only accepted for POST requests")
        run_id = str(request.get("run_id", ""))
        self._budget_check_and_charge(run_id)
        with self._lock:
            self._counts["fetches"] += 1

        full_url = parsed.geturl()
        if host not in self.api_domains:
            robots = await self._robots_text(parsed, host)
            if not self._can_fetch(robots, self.user_agent, full_url):
                raise RobotsDenied(f"robots.txt disallows path {parsed.path}")

        cache_path = self._cache_path(method, full_url, body)
        cached = self._read_cache(cache_path)
        if cached is not None:
            with self._lock:
                self._counts["cache_hits"] += 1
            return {**cached, "cache_hit": True}

        response = await self._request(method, full_url, host, body, request.get("timeout_seconds"))
        if not 200 <= response.status_code < 300:
            raise UpstreamFailure(f"upstream returned HTTP {response.status_code}")
        sanitized_body, removed = self._sanitize_response(response)
        result = {
            "url": str(request["url"]),
            "status_code": response.status_code,
            "content_type": response.headers.get("content-type", "application/octet-stream"),
            "body": sanitized_body,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "cache_hit": False,
            "removed": removed,
        }
        self._write_cache(cache_path, result)
        return result

    def metrics(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counts)
