"""corpus/ -> graph.json. Extractions are cached in extractions.jsonl, so a stopped run can be restarted.

    python database/build_kb.py --workers 8
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

KB = Path(__file__).resolve().parent
os.environ.setdefault("DECODE_CORPUS_DIR", str(KB / "corpus"))
os.environ.setdefault("DECODE_GRAPH_PATH", str(KB / "graph.json"))
os.environ.setdefault("DECODE_RESULTS_DIR", str(KB / "results"))
os.environ.setdefault("DECODE_STATS_CSV", str(KB / "stats" / "macro.csv"))
os.environ.setdefault("DECODE_CHUNK_WORDS", "350")
os.environ.setdefault("DECODE_CHUNK_OVERLAP", "50")
sys.path.insert(0, str(KB.parent))
from decode import config  # noqa: E402
from decode.corpus import chunk_text, load_documents  # noqa: E402
from decode.kg import COMMUNITY_SYSTEM, EXTRACT_SYSTEM, KnowledgeGraph  # noqa: E402
from decode.llm import get_llm, parse_json  # noqa: E402

CACHE = KB / "extractions.jsonl"


def load_all_chunks():
    chunks = []
    for doc_id, text in load_documents(KB / "corpus").items():
        chunks.extend(chunk_text(doc_id, text))
    return chunks


def load_cache():
    done = {}
    if CACHE.exists():
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["id"]] = rec["data"]
    return done


def extract(llm, ch, attempts=3):
    """Ask again, pointing out the error, when the model returns invalid JSON."""
    msgs = [{"role": "user", "content": ch.text}]
    for i in range(attempts):
        r = llm.chat(msgs, system=EXTRACT_SYSTEM, model=config.EXTRACT_MODEL, max_tokens=4000)
        try:
            return parse_json(r.text)
        except ValueError as e:
            if i == attempts - 1:
                raise
            msgs = [{"role": "user", "content": ch.text},
                    {"role": "assistant", "content": r.text},
                    {"role": "user", "content": f"Your JSON is invalid ({e}). Answer again with the complete, "
                                                "valid JSON only. Escape double quotes inside strings and keep "
                                                "descriptions short."}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None, help="only the first N chunks (test)")
    a = ap.parse_args()

    chunks = load_all_chunks()[: a.limit]
    done = load_cache()
    todo = [c for c in chunks if c.id not in done]
    print(f"{len(chunks)} chunks, {len(chunks) - len(todo)} already done, {len(todo)} to extract", flush=True)
    llm = get_llm()
    failed = 0
    with ThreadPoolExecutor(a.workers) as ex, open(CACHE, "a", encoding="utf-8") as f:
        futs = {ex.submit(extract, llm, c): c for c in todo}
        for fut in as_completed(futs):
            ch = futs[fut]
            try:
                data = fut.result()
            except Exception as e:
                failed += 1
                print(f"  ! {ch.id}: {e}", flush=True)
                continue
            f.write(json.dumps({"id": ch.id, "data": data}, ensure_ascii=False) + "\n")
            f.flush()
            done[ch.id] = data
            n = sum(c.id in done for c in chunks)
            if n % 25 == 0:
                print(f"[extract] {n}/{len(chunks)}", flush=True)
    if failed:
        print(f"{failed} chunks failed: run the command again to retry them.")
        return

    g = KnowledgeGraph()
    for ch in chunks:
        g.chunks[ch.id] = ch.text
        g.add_extraction(done[ch.id], ch.id)
    g.detect_communities()
    big = [(cid, c) for cid, c in g.communities.items() if len(c["members"]) >= 3]
    print(f"[community] {len(big)} communities to summarise", flush=True)

    def summarise(c):
        facts = g._facts_for(set(c["members"]), limit=40)
        return llm.chat([{"role": "user", "content": facts}], system=COMMUNITY_SYSTEM,
                        model=config.EXTRACT_MODEL, max_tokens=500).text.strip()

    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(summarise, c): cid for cid, c in big}
        for fut in as_completed(futs):
            try:
                g.communities[futs[fut]]["summary"] = fut.result()
            except Exception as e:
                print(f"  ! community {futs[fut]}: {e}", flush=True)
    g.save()
    g.export_html(KB / "knowledge_graph.html")
    print(f"Graph saved to {config.GRAPH_PATH}: {g.stats()}")


if __name__ == "__main__":
    main()
