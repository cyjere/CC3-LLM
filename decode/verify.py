"""Check that every number of an answer appears in the question or in a source (no LLM)."""
from __future__ import annotations

import json
import re

# small integers are ignored
_TRIVIAL_MAX = 10


def _clean(text: str) -> str:
    t = re.sub(r"\[[^\]]*\]", " ", text)  # citations
    t = re.sub(r"\b[0-9a-z_]+#\d+\b", " ", t)
    t = t.replace("−", "-").replace("–", "-").replace(" ", "").replace(" ", " ")
    t = re.sub(r"(\d),(\d{3})\b", r"\1\2", t)  # 1,200 -> 1200
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)  # 4,9 -> 4.9
    return t


def numbers_in(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", _clean(text))]


def _walk(obj, out: list[float]):
    """All numbers of a tool output, keys included (years)."""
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
        # rounding
        if abs(x - s) <= 0.051 + 0.005 * s or (x == round(s) and abs(x - s) < 0.5):
            return True
        # 0.049 vs 4.9
        if s and (abs(x - s * 100) <= 0.051 or abs(x * 100 - s) <= 0.051):
            return True
    return False


def check_numbers(answer: str, supported: list[float]) -> dict:
    found = numbers_in(answer)
    unsupported = []
    for x in found:
        if x <= _TRIVIAL_MAX and x == int(x):
            continue
        if 1900 <= x <= 2100 and x == int(x):  # years
            continue
        if not _matches(x, supported) and x not in unsupported:
            unsupported.append(x)
    return {"numbers": len(found), "unsupported": unsupported, "ok": not unsupported}
