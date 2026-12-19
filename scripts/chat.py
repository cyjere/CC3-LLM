"""Interactive terminal chat with DECODE.

Usage:  python scripts/chat.py [--system decode|graphrag|rag|llm_only] [--trace]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from decode.agent import SYSTEMS, Decode  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", default="decode", choices=SYSTEMS)
    ap.add_argument("--trace", action="store_true", help="show tool calls / retrieved entities")
    ap.add_argument("question", nargs="*", help="ask one question and exit")
    a = ap.parse_args()
    bot, history = Decode(), []
    if a.question:
        out = bot.answer(" ".join(a.question), a.system)
        print(out["answer"])
        if a.trace:
            print(json.dumps(out["trace"], indent=1, ensure_ascii=False, default=str))
        sys.exit()
    print(f"DECODE ({a.system}) - ask an economics question, 'quit' to exit.\n")
    while True:
        try:
            q = input("You > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"quit", "exit", "q"}:
            break
        if not q:
            continue
        out = bot.answer(q, a.system, history)
        print(f"\nDECODE > {out['answer']}\n")
        if a.trace:
            print(json.dumps(out["trace"], indent=1, ensure_ascii=False, default=str), "\n")
        history += [{"role": "user", "content": q}, {"role": "assistant", "content": out["answer"]}]
        history = history[-8:]
