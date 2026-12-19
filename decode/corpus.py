"""Load the raw text corpus and split it into overlapping chunks."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import config


@dataclass
class Chunk:
    id: str
    doc: str
    text: str


def load_documents(corpus_dir: Path = config.CORPUS_DIR) -> dict[str, str]:
    docs = {}
    for p in sorted(Path(corpus_dir).glob("*.md")) + sorted(Path(corpus_dir).glob("*.txt")):
        docs[p.stem] = p.read_text(encoding="utf-8")
    if not docs:
        raise SystemExit(f"No .md/.txt documents found in {corpus_dir}")
    return docs


def chunk_text(doc_id: str, text: str, size=config.CHUNK_WORDS, overlap=config.CHUNK_OVERLAP) -> list[Chunk]:
    words = text.split()
    chunks, start, i = [], 0, 0
    while start < len(words):
        piece = " ".join(words[start:start + size])
        chunks.append(Chunk(f"{doc_id}#{i}", doc_id, piece))
        if start + size >= len(words):
            break
        start += size - overlap
        i += 1
    return chunks


def load_chunks() -> list[Chunk]:
    out = []
    for doc_id, text in load_documents().items():
        out.extend(chunk_text(doc_id, text))
    return out


def stats_as_text_chunks(csv_path: Path = config.STATS_CSV) -> list[Chunk]:
    """Render the statistics table as plain text, so text-only baselines can 'see' the
    same numbers as the stats tool. This makes the comparison fair: the only difference
    is WHO does the arithmetic (the LLM itself vs. a deterministic tool)."""
    df = pd.read_csv(csv_path)
    out = []
    for (ind, ctry), g in df.groupby(["indicator", "country"]):
        g = g.sort_values("year")
        vals = "; ".join(f"{int(r.year)}: {r.value}" for r in g.itertuples())
        unit = g["unit"].iloc[0]
        txt = f"Statistics - {ind} for {ctry} ({unit}). Values by year: {vals}. Source: {g['source'].iloc[0]}."
        out.append(Chunk(f"stats:{ind}:{ctry}", "stats", txt))
    return out
