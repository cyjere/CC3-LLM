"""Record the demo-video questions with the real model (results/demo_runs.jsonl).

    python scripts/record_demo.py
    DECODE_REPLAY=results/demo_runs.jsonl streamlit run app.py   # replays these genuine runs offline
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("DECODE_RECORD", str(ROOT / "results" / "demo_runs.jsonl"))
sys.path.insert(0, str(ROOT))
from decode.agent import Decode  # noqa: E402

RUNS = [
    ("decode", "Why does the ECB raise interest rates when inflation is high, and what can it do to unemployment?"),
    ("decode", "By how much did consumer prices rise in total in France over 2021, 2022 and 2023 combined?"),
    ("decode", "In 2023 a savings account paid 3%. What was its real interest rate given French inflation?"),
    ("llm_only", "By how much did consumer prices rise in total in France over 2021, 2022 and 2023 combined?"),
    ("graphrag", "By how much did consumer prices rise in total in France over 2021, 2022 and 2023 combined?"),
]

if __name__ == "__main__":
    Path(os.environ["DECODE_RECORD"]).unlink(missing_ok=True)
    bot = Decode()
    for system, q in RUNS:
        out = bot.answer(q, system)
        print(f"--- {system}: {q}\n{out['answer']}\nverification: {out['verification']}\n")
