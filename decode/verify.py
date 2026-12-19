"""Numerical faithfulness check (deterministic, no LLM).

LLMs tend to hallucinate figures (Dziri et al., 2023). Before an answer is shown, DECODE
checks that every number it contains is *supported*: it appears in the user's question,
in a tool output (statistics DB / calculator) or in the retrieved knowledge-graph context.
Unsupported numbers are reported in the trace and, for the agent, trigger one
self-correction round ("get this figure from a tool or remove it").

The same check is applied to every system during evaluation, which gives an automatic,
judge-free measure of numerical hallucination: `unsupported_numbers`.
"""
from __future__ import annotations

import json
import re

# numbers we never flag: list numbering, small counts ("3 terms", "1 or 2 years")
_TRIVIAL_MAX = 10


def _clean(text: str) -> str:
    t = re.sub(r"\[[^\]]*\]", " ", text)                 # citation ids: [03_inflation#0], [stats: INSEE]
    t = re.sub(r"\b[0-9a-z_]+#\d+\b", " ", t)           # bare chunk ids
    t = t.replace("−", "-").replace("–", "-").replace(" ", "").replace(" ", " ")
    t = re.sub(r"(\d),(\d{3})\b", r"\1\2", t)           # thousands separator 1,200 -> 1200
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)               # French decimal comma 4,9 -> 4.9
    return t


def numbers_in(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", _clean(text))]


def _walk(obj, out: list[float]):
    """Collect every number in a (JSON-like) tool output, keys included (keys are years)."""
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, str):
        out.extend(numbers_in(obj))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _walk(k, out)
            _walk(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _walk(v, out)


def support_from(*sources) -> list[float]:
    """Build the set of supported numbers from texts and/or tool outputs (dicts or JSON strings)."""
    out: list[float] = []
    for s in sources:
        if isinstance(s, str):
            try:
                _walk(json.loads(s), out)
                continue
            except (ValueError, TypeError):
                out.extend(numbers_in(s))
        else:
            _walk(s, out)
    return out


def _matches(x: float, supported: list[float]) -> bool:
    for s in supported:
        s = abs(s)
        # rounding tolerance: 12.121 -> "12.1" or "12"; 4.9 -> "4.9"
        if abs(x - s) <= 0.051 + 0.005 * s or (x == round(s) and abs(x - s) < 0.5):
            return True
        # percentages written as fractions or vice-versa (0.049 vs 4.9)
        if s and (abs(x - s * 100) <= 0.051 or abs(x * 100 - s) <= 0.051):
            return True
    return False


def check_numbers(answer: str, supported: list[float]) -> dict:
    """Return {"numbers": [...], "unsupported": [...], "ok": bool}. Years and small counts are allowed."""
    found = numbers_in(answer)
    unsupported = []
    for x in found:
        if x <= _TRIVIAL_MAX and x == int(x):
            continue
        if 1900 <= x <= 2100 and x == int(x):      # dates
            continue
        if not _matches(x, supported) and x not in unsupported:
            unsupported.append(x)
    return {"numbers": len(found), "unsupported": unsupported, "ok": not unsupported}
