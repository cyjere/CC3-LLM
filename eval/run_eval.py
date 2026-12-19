"""Step 3 - compare the four systems on the evaluation set.

Usage:
  python eval/run_eval.py                       # all systems, all questions, with LLM judge
  python eval/run_eval.py --systems decode rag  # subset
  python eval/run_eval.py --limit 4 --no-judge  # quick smoke test
Outputs (results/): answers.jsonl, scores.csv, summary.md, summary_by_type.csv, *.png
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from decode import config  # noqa: E402
from decode.agent import EVAL_SYSTEMS, Decode  # noqa: E402
from decode.metrics import format_ok, judge, numeric_correct, readability  # noqa: E402

LABELS = {"llm_only": "LLM only", "rag": "Classic RAG", "graphrag": "GraphRAG (no tools)",
          "decode_nocheck": "DECODE w/o self-check", "decode": "DECODE (graph + tools + check)"}
TEX_LABELS = {"llm_only": "LLM only", "rag": "Chunk RAG", "graphrag": "GraphRAG",
              "decode_nocheck": "DECODE $-$ check", "decode": "\\textbf{DECODE}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", nargs="+", default=EVAL_SYSTEMS, choices=EVAL_SYSTEMS)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--rejudge", action="store_true",
                    help="re-grade only the answers of results/answers.jsonl the judge could not grade, "
                         "then rebuild the summaries (answers are not regenerated)")
    a = ap.parse_args()

    qs = json.loads((Path(__file__).parent / "questions.json").read_text(encoding="utf-8"))[: a.limit]
    out_dir = config.RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    if a.rejudge:
        return rejudge(qs, out_dir)
    bot = Decode()
    rows = []
    with open(out_dir / "answers.jsonl", "w", encoding="utf-8") as f:
        for q in qs:
            for s in a.systems:
                print(f"[{q['id']}] {s} ...", flush=True)
                out = bot.answer(q["question"], s)
                row = {"id": q["id"], "type": q["type"], "system": s, "latency_s": out["latency_s"],
                       "tokens": out["tokens"], "numeric_acc": numeric_correct(out["answer"], q),
                       "format_ok": format_ok(out["answer"]), **readability(out["answer"]),
                       "unsupported_numbers": len(out["verification"]["unsupported"]),
                       "num_faithful": float(out["verification"]["ok"])}
                if not a.no_judge:
                    j = judge(q["question"], out["answer"], q)
                    row.update({k: j.get(k) for k in ("correctness", "coverage", "clarity", "hallucination", "comment")})
                rows.append(row)
                f.write(json.dumps({**row, "question": q["question"], "answer": out["answer"],
                                    "trace": out["trace"]}, ensure_ascii=False, default=str) + "\n")

    summarize(rows, qs, a.systems, out_dir)


def rejudge(qs, out_dir):
    by_id = {q["id"]: q for q in qs}
    recs = [json.loads(line) for line in (out_dir / "answers.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    todo = [r for r in recs if r.get("correctness") is None]
    print(f"{len(todo)} answers to re-grade")
    for r in todo:
        print(f"[{r['id']}] {r['system']} ...", flush=True)
        j = judge(r["question"], r["answer"], by_id[r["id"]])
        r.update({k: j.get(k) for k in ("correctness", "coverage", "clarity", "hallucination", "comment")})
    with open(out_dir / "answers.jsonl", "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    keep = ("question", "answer", "trace")
    systems = list(dict.fromkeys(r["system"] for r in recs))
    summarize([{k: v for k, v in r.items() if k not in keep} for r in recs], qs, systems, out_dir)


def summarize(rows, qs, systems, out_dir):
    class A:  # keeps the original code below unchanged
        pass
    a = A()
    a.systems = systems
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "scores.csv", index=False)
    metrics = [m for m in ["correctness", "coverage", "hallucination", "numeric_acc", "num_faithful",
                           "unsupported_numbers", "clarity", "flesch", "avg_sentence_len", "format_ok",
                           "latency_s", "tokens"] if m in df]
    for m in ("hallucination", "correctness", "coverage", "clarity"):
        if m in df:
            df[m] = pd.to_numeric(df[m], errors="coerce")
    summ = df.groupby("system")[metrics].mean(numeric_only=True).reindex(a.systems).round(3)
    by_type = df.groupby(["type", "system"])[[m for m in ("correctness", "coverage", "numeric_acc", "num_faithful")
                                              if m in df]] \
        .mean(numeric_only=True).round(3)
    by_type.to_csv(out_dir / "summary_by_type.csv")
    summ.rename(index=LABELS).to_csv(out_dir / "summary.csv")

    md = ["# DECODE - evaluation summary", "",
          f"{len(qs)} questions x {len(a.systems)} systems. Answer model: `{config.ANSWER_MODEL}`, "
          f"judge: `{config.JUDGE_MODEL}`.", "",
          "correctness: 0-2 (judge) | coverage: share of key points | hallucination: share of answers with a "
          "false fact | numeric_acc: share of expected figures found (numeric questions) | clarity: 1-5 (judge) | "
          "flesch: Flesch reading ease (higher = easier) | num_faithful: share of answers whose figures all "
          "come from a source (automatic check) | unsupported_numbers: mean count of unsourced figures", "",
          _table(summ.rename(index=LABELS)), "",
          "## By question type", "", by_type.to_string()]
    (out_dir / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n" + summ.rename(index=LABELS).to_string())
    print("\n" + by_type.to_string())
    write_latex_table(df, a.systems, out_dir / "table.tex", len(qs))
    make_charts(df, by_type, a.systems, out_dir)
    print(f"\nResults written to {out_dir}")


def write_latex_table(df, systems, path, n_questions):
    """Results table for the demo paper (report/paper.tex does \\input{../results/table.tex})."""
    def cell(sub, m, fmt="{:.2f}"):
        v = sub[m].mean() if m in sub and sub[m].notna().any() else float("nan")
        return "--" if v != v else fmt.format(v)
    num = df[df.type == "numeric"]
    hop = df[df.type == "multi_hop"]
    lines = [r"\begin{tabular}{lcccccc}", r"\toprule",
             r"System & Corr.\,(0--2) & Corr.\,multi-hop & Halluc.\,$\downarrow$ & Num.\,acc. & Faithful nums & Latency (s) \\",
             r"\midrule"]
    for s in systems:
        a, n, h = df[df.system == s], num[num.system == s], hop[hop.system == s]
        lines.append(" & ".join([TEX_LABELS[s], cell(a, "correctness"), cell(h, "correctness"),
                                 cell(a, "hallucination"), cell(n, "numeric_acc"), cell(a, "num_faithful"),
                                 cell(a, "latency_s", "{:.1f}")]) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (path.parent / "n_questions.tex").write_text(f"\\def\\nQuestions{{{n_questions}}}\n", encoding="utf-8")


def _table(df):
    try:
        return df.to_markdown()  # needs `tabulate`
    except ImportError:
        return "```\n" + df.to_string() + "\n```"


def make_charts(df, by_type, systems, out_dir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(matplotlib not installed: no charts)")
        return
    colors = {"llm_only": "#9aa5b1", "rag": "#6c8ebf", "graphrag": "#82b366", "decode_nocheck": "#e8b37f",
              "decode": "#d6762b"}
    metric = next((m for m in ("correctness", "numeric_acc") if m in by_type), None)
    if metric is None:
        return
    types = ["concept", "multi_hop", "numeric"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    w = 0.8 / len(systems)
    for i, s in enumerate(systems):
        vals = [by_type[metric].get((t, s), float("nan")) for t in types]
        ax.bar([x + i * w for x in range(len(types))], vals, w, label=LABELS[s], color=colors[s])
    ax.set_xticks([x + w * (len(systems) - 1) / 2 for x in range(len(types))])
    ax.set_xticklabels(["Concepts", "Multi-hop reasoning", "Numeric (statistics)"])
    ax.set_ylabel(f"mean {metric}" + (" (0-2)" if metric == "correctness" else ""))
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(out_dir / f"{metric}_by_type.png", dpi=200)
    if "numeric_acc" in df and df.loc[df.type == "numeric", "numeric_acc"].notna().any():
        num = df[df.type == "numeric"].groupby("system")["numeric_acc"].mean().reindex(systems)
        fig, ax = plt.subplots(figsize=(6, 3.5))
        ax.bar([LABELS[s] for s in systems], num.values, color=[colors[s] for s in systems])
        ax.set_ylabel("share of exact figures")
        ax.set_ylim(0, 1.05)
        ax.spines[["top", "right"]].set_visible(False)
        plt.xticks(fontsize=8)
        fig.tight_layout()
        fig.savefig(out_dir / "numeric_accuracy.png", dpi=200)


if __name__ == "__main__":
    main()
