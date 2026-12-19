"""Evaluation metrics: numeric exactness, readability, format compliance, LLM-as-judge."""
from __future__ import annotations

import json
import re

from . import config
from .llm import get_llm, parse_json


def extract_numbers(text: str) -> list[float]:
    t = text.replace("−", "-").replace("–", "-")
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)  # French decimal comma
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", t)]


def numeric_correct(answer: str, q: dict) -> float | None:
    if "expected_numbers" not in q:
        return None
    nums = extract_numbers(answer)
    tol, sign_free = q.get("tolerance", 0.05), q.get("sign_free", False)
    ok = 0
    for exp in q["expected_numbers"]:
        cands = [abs(n) for n in nums] if sign_free else nums
        target = abs(exp) if sign_free else exp
        if any(abs(n - target) <= tol for n in cands):
            ok += 1
    return ok / len(q["expected_numbers"])


def _syllables(word: str) -> int:
    w = word.lower()
    w = re.sub(r"[^a-z]", "", w)
    if not w:
        return 0
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and n > 1 and not w.endswith(("le", "ee")):
        n -= 1
    return max(1, n)


def readability(text: str) -> dict:
    clean = re.sub(r"[*#`\[\]_>]", " ", text)
    clean = re.sub(r"\(?\b[0-9a-z_]+#\d+\)?", " ", clean)  # drop citation ids
    sentences = [s for s in re.split(r"[.!?:\n]+", clean) if len(s.split()) >= 3]
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", clean)
    if not sentences or not words:
        return {"flesch": None, "words": len(words), "avg_sentence_len": None}
    syl = sum(_syllables(w) for w in words)
    asl = len(words) / len(sentences)
    flesch = 206.835 - 1.015 * asl - 84.6 * (syl / len(words))
    return {"flesch": round(flesch, 1), "words": len(words), "avg_sentence_len": round(asl, 1)}


def format_ok(text: str) -> float:
    low = text.lower()
    return sum(["in short" in low, "explanation" in low, "key terms" in low]) / 3


JUDGE_SYSTEM = """You are a strict grader for an economics tutoring system.
Compare the ANSWER with the REFERENCE KEY POINTS. Return JSON only:
{"correctness": 0|1|2,           // 2 = fully correct, 1 = partly correct, 0 = wrong or missing
 "key_points_covered": <int>,     // how many reference key points are clearly present
 "clarity": 1-5,                  // how easy to understand for a high-school student
 "hallucination": true|false,     // true if the answer states a false fact or an invented number
 "comment": "<one short sentence, at most 20 words>"}
Be strict with numbers: a wrong figure makes correctness at most 1 and hallucination true."""


def _salvage(text: str) -> dict:
    """Recover the numeric fields from a truncated JSON answer of the judge."""
    import re
    d = {}
    for k in ("correctness", "key_points_covered", "clarity"):
        m = re.search(rf'"{k}"\s*:\s*(\d+)', text)
        if m:
            d[k] = int(m.group(1))
    m = re.search(r'"hallucination"\s*:\s*(true|false)', text)
    if m:
        d["hallucination"] = m.group(1) == "true"
    if not {"correctness", "hallucination"} <= d.keys():
        raise ValueError("judge answer not usable")
    d["comment"] = "(salvaged from a truncated answer)"
    return d


def judge(question: str, answer: str, q: dict, attempts: int = 2) -> dict:
    kp = "\n".join(f"{i+1}. {k}" for i, k in enumerate(q["key_points"]))
    prompt = f"QUESTION: {question}\n\nREFERENCE KEY POINTS:\n{kp}\n\nANSWER:\n{answer}"
    d, text = None, ""
    for _ in range(attempts):  # an empty or truncated answer is retried once
        r = get_llm().chat([{"role": "user", "content": prompt}], system=JUDGE_SYSTEM,
                           model=config.JUDGE_MODEL, max_tokens=1024)
        text = r.text
        try:
            d = parse_json(text)
            break
        except Exception:
            try:
                d = _salvage(text)
                break
            except Exception:
                continue
    if d is None:
        d = {"correctness": None, "key_points_covered": None, "clarity": None,
             "hallucination": None, "comment": "unparseable: " + text[:100]}
    if d.get("key_points_covered") is not None:
        d["coverage"] = min(1.0, d["key_points_covered"] / len(q["key_points"]))
    return d


def to_json(x):
    return json.dumps(x, ensure_ascii=False, default=str)
