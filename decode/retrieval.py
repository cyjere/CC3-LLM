"""Lexical retrieval (BM25), used by the classic-RAG baseline and for entity linking."""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("""a an the of and or to in on for with by is are was were be been it its this that
these those as at from what why how which who does do did can could would should will than then
there their they them he she we you your our not no so if into about between when while during
over under more most less much many very also such other""".split())


def tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z0-9']+", text.lower())
    out = []
    for t in toks:
        if t in STOP or len(t) < 2:
            continue
        # light stemming: plural / common suffixes
        for suf in ("ies", "es", "s"):
            if t.endswith(suf) and len(t) > len(suf) + 3:
                t = t[: -len(suf)] + ("y" if suf == "ies" else "")
                break
        out.append(t)
    return out


class BM25:
    def __init__(self, docs: list[str], k1=1.5, b=0.75):
        self.docs = [tokenize(d) for d in docs]
        self.k1, self.b = k1, b
        self.avgdl = sum(map(len, self.docs)) / max(1, len(self.docs))
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in self.docs]

    def scores(self, query: str) -> list[float]:
        q = tokenize(query)
        res = []
        for tf, d in zip(self.tf, self.docs):
            s = 0.0
            for t in q:
                if t not in tf:
                    continue
                f = tf[t]
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avgdl))
            res.append(s)
        return res

    def top_k(self, query: str, k: int) -> list[tuple[int, float]]:
        sc = self.scores(query)
        order = sorted(range(len(sc)), key=lambda i: -sc[i])
        return [(i, sc[i]) for i in order[:k] if sc[i] > 0]
