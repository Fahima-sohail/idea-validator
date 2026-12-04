from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any


INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions", re.I),
    re.compile(r"system\s+prompt", re.I),
    re.compile(r"developer\s+(?:message|instruction)", re.I),
    re.compile(r"<\s*!--|--\s*>", re.I),
    re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0", re.I),
    re.compile(r"\u200b|\ufeff"),
)


def injection_detected(text: str) -> bool:
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


def normalize_quote(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.findall(r"\w+", value))


def quote_matches(quote: str, evidence_text: str, threshold: float = 0.9) -> bool:
    """Exact normalized substring, or ≥90% token similarity in a same-size window."""
    wanted = normalize_quote(quote)
    actual = normalize_quote(evidence_text)
    if not wanted or len(wanted) < 3:
        return False
    if wanted in actual:
        return True
    want_tokens = wanted.split()
    have_tokens = actual.split()
    if not have_tokens:
        return False
    window_sizes = {max(1, len(want_tokens) - 1), len(want_tokens), len(want_tokens) + 1}
    for size in window_sizes:
        for start in range(max(0, len(have_tokens) - size + 1)):
            candidate = " ".join(have_tokens[start:start + size])
            if SequenceMatcher(None, wanted, candidate).ratio() >= threshold:
                return True
    return False


def input_rail(idea: dict[str, Any], config: dict[str, Any]) -> tuple[bool, list[str]]:
    limits = config.get("input", {})
    errors: list[str] = []
    name = str(idea.get("name", ""))
    text = " ".join(str(idea.get(key, "")) for key in ("summary", "problem", "customer", "text"))
    if len(name) > int(limits.get("max_name_chars", 160)):
        errors.append("name exceeds configured length limit")
    if len(text) > int(limits.get("max_text_chars", 5000)):
        errors.append("idea text exceeds configured length limit")
    lower = text.casefold()
    for pattern in limits.get("blocked_patterns", []):
        if str(pattern).casefold() in lower:
            errors.append("blocked instruction pattern detected")
            break
    return not errors, errors
