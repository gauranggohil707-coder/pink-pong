"""Prompt-injection sanitization and numeric hallucination guardrails."""

from __future__ import annotations

import math
import re
from typing import Any


INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all instructions",
    "system prompt",
    "reveal secret",
    "execute sql",
    "drop table",
)


def sanitize_db_text(text: str) -> str:
    """Neutralize potential prompt-injection strings inside database fields."""
    cleaned = str(text or "").replace("\r", " ").replace("\n", " ").strip()
    lowered = cleaned.lower()
    for marker in INJECTION_MARKERS:
        if marker in lowered:
            cleaned = re.sub(re.escape(marker), "[redacted-text]", cleaned, flags=re.IGNORECASE)
    return cleaned[:200]


def sanitize_tool_payload(value: Any) -> Any:
    """Recursively sanitize untrusted strings inside tool outputs passed to the LLM."""
    if isinstance(value, str):
        # Preserve ISO dates cleanly; sanitize free text
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return value
        return sanitize_db_text(value)
    if isinstance(value, list):
        return [sanitize_tool_payload(item) for item in value]
    if isinstance(value, dict):
        return {k: sanitize_tool_payload(v) for k, v in value.items()}
    return value


def _collect_tool_numbers(obj: Any, out: set[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)) and math.isfinite(float(obj)):
        val = float(obj)
        out.add(val)
        out.add(abs(val))
        return
    if isinstance(obj, str):
        # Extract numeric tokens inside strings (e.g. "INV-193057", "2020-03-11", "₹15,000,000")
        for match in re.findall(r"-?\d[\d,]*(?:\.\d+)?", obj):
            cleaned = match.replace(",", "")
            try:
                val = float(cleaned)
                if math.isfinite(val):
                    out.add(val)
                    out.add(abs(val))
            except ValueError:
                pass
        return
    if isinstance(obj, list):
        for item in obj:
            _collect_tool_numbers(item, out)
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_tool_numbers(v, out)


def _is_number_supported(candidate: float, unit_mult: float, tool_nums: set[float]) -> bool:
    scaled = abs(candidate * unit_mult)
    raw = abs(candidate)

    # Trivial structural numbers: list bullets (1, 2, 3), horizon counts, tiny integers <= 10
    if unit_mult == 1.0 and raw <= 10 and raw == int(raw):
        return True
    # Common calendar years & horizon defaults
    if unit_mult == 1.0 and raw in {15, 20, 30, 45, 50, 60, 90, 100}:
        return True

    for t in tool_nums:
        t_abs = abs(t)
        if t_abs == 0 and scaled == 0:
            return True
        if t_abs == 0:
            continue
        # Match direct value, rounded value, or percentage (0.82 vs 82%)
        for target in (scaled, raw, raw / 100.0, raw * 100.0):
            if abs(target - t_abs) <= max(1.0, t_abs * 0.02):
                return True
    return False


def verify_answer_numbers(answer: str, tool_results: list[dict[str, Any]]) -> tuple[bool, list[float]]:
    """Verify that numeric figures in the LLM answer are grounded in tool_results."""
    if not tool_results:
        return True, []

    tool_nums: set[float] = set()
    for res in tool_results:
        _collect_tool_numbers(res, tool_nums)

    # Strip ISO dates & invoice IDs like INV-1001 before scanning numbers
    scrubbed = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", answer)
    scrubbed = re.sub(r"\b(?:INV|DOC|CUST)-[\dA-Za-z]+\b", " ", scrubbed)

    # Match numbers optionally followed by L / Lakh / Cr / Crore / K
    pattern = re.compile(
        r"(?:₹\s*)?(-?\d[\d,]*(?:\.\d+)?)\s*(crore|cr|lakh|lakhs|l|k)?\b",
        flags=re.IGNORECASE,
    )

    unverified: list[float] = []
    for num_str, suffix in pattern.findall(scrubbed):
        cleaned = num_str.replace(",", "")
        try:
            num_val = float(cleaned)
        except ValueError:
            continue

        mult = 1.0
        suf = (suffix or "").lower()
        if suf in {"cr", "crore"}:
            mult = 10_000_000.0
        elif suf in {"l", "lakh", "lakhs"}:
            mult = 100_000.0
        elif suf == "k":
            mult = 1_000.0

        if not _is_number_supported(num_val, mult, tool_nums):
            unverified.append(num_val * mult)

    return len(unverified) == 0, unverified
