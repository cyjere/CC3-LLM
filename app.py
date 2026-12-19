"""DECODE web demo (used for the demo video).

    streamlit run app.py
    DECODE_MOCK=1 streamlit run app.py      # offline, fake LLM (UI check only)

Tabs: Ask DECODE (chat + reasoning trace + sub-graph + figure check) | Compare systems |
Knowledge graph | Evaluation | How it works.
"""
import json

import pandas as pd
import streamlit as st

from decode import config
from decode.agent import EVAL_SYSTEMS, SYSTEMS, Decode
from decode.kg import graph_html

st.set_page_config(page_title="DECODE", page_icon="📈", layout="wide")

LABELS = {"llm_only": "LLM only", "rag": "Classic RAG", "graphrag": "GraphRAG (no tools)",
          "decode_nocheck": "DECODE w/o self-check", "decode": "DECODE (graph + tools + check)"}
EXAMPLES = {
    "Concept": ["What is the price elasticity of demand?",
                "What is the difference between nominal GDP and real GDP?"],
    "Multi-step reasoning": ["Why does the ECB raise interest rates when inflation is high, and what can it do to unemployment?",
                             "How can a carbon tax correct a negative externality?"],
    "Statistics": ["By how much did consumer prices rise in total in France over 2021, 2022 and 2023 combined?",
                   "In 2023 a savings account paid 3%. What was its real interest rate given French inflation?"],
}

if not config.GRAPH_PATH.exists():
    st.error(f"Knowledge graph not found ({config.GRAPH_PATH}). Run `python scripts/build_graph.py` first.")
    st.stop()


@st.cache_resource
def bot():
    return Decode()


# ----------------------------------------------------------------------------- helpers
def embed(html: str, height: int):
    """Interactive graph view (st.iframe on recent Streamlit, components.html otherwise)."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:  # pragma: no cover - older Streamlit
        import streamlit.components.v1 as components
        components.html(html, height=height)


def badge(out: dict):
    v = out.get("verification", {})
    cols = st.columns(3)
    if v.get("ok"):
        cols[0].success(f"✅ {v.get('numbers', 0)} figures checked: all come from a source", icon=None)
    else:
        cols[0].warning("⚠️ Unsourced figures: " + ", ".join(map(str, v.get("unsupported", []))))
    cols[1].metric("Latency", f"{out['latency_s']} s")
    cols[2].metric("Tokens", f"{out['tokens']:,}")


def show_trace(trace: list, key: str):
    """Human-readable reasoning trace: one block per tool call."""
    if not trace:
        st.caption("No tool used (the model answered from memory).")
        return
    step = 0
    for t in trace:
        if "retrieved" in t:
            step += 1
            st.markdown(f"**Step {step} · BM25 retrieval** → passages `{', '.join(t['retrieved'])}`")
        elif t.get("tool") in ("search_knowledge_graph", "kg"):
            step += 1
            st.markdown(f"**Step {step} · 🕸 Knowledge-graph search** — query: *{t['query']}*")
            st.markdown("Linked concepts: " + " · ".join(f"`{s}`" for s in t["seeds"]))
            sub = t.get("subgraph")
            if sub and sub["nodes"]:
                embed(graph_html(sub["nodes"], sub["edges"], height="360px"), 370)
            with st.expander("Relations given to the LLM (with source passages)"):
                st.code("\n".join(t.get("relations", [])), language=None)
        elif t.get("tool") == "query_statistics":
            step += 1
            o = t["output"]
            st.markdown(f"**Step {step} · 📊 Statistics database (INSEE)** — `{t['input']}`")
            if "values" in o:
                c1, c2 = st.columns([2, 1])
                c1.bar_chart(pd.Series({int(k): v for k, v in o["values"].items()}, name=o["indicator"]), height=180)
                if "result" in o:
                    c2.metric(f"{t['input'].get('operation')}", f"{o['result']}", help=o.get("explanation"))
                c2.caption(f"{o['unit']} · {o['source']}")
                if o.get("warning"):
                    c2.warning(o["warning"])
            else:
                st.json(o)
        elif t.get("tool") == "calculator":
            step += 1
            o = t["output"]
            st.markdown(f"**Step {step} · 🧮 Calculator** — `{o.get('expression')}` = **{o.get('result', o.get('error'))}**")
        elif "verify" in t:
            step += 1
            un = t["verify"]["unsupported"]
            label = "after self-correction" if t["verify"]["revision"] else "draft"
            if un:
                st.markdown(f"**Step {step} · 🔎 Figure check ({label})** → unsourced: `{un}` → the agent is asked to fix them")
            else:
                st.markdown(f"**Step {step} · 🔎 Figure check ({label})** → every figure is backed by a tool output ✅")


# ----------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.title("📈 DECODE")
    st.caption("Democratizing Economic Concepts via Open Dialogue Engines")
    system = st.selectbox("System", SYSTEMS, index=SYSTEMS.index("decode"), format_func=LABELS.get)
    show = st.toggle("Show reasoning trace", value=True)
    st.divider()
    st.markdown("**Try an example**")
    for group, qs in EXAMPLES.items():
        st.caption(group)
        for q in qs:
            if st.button(q, key="ex_" + q, width="stretch"):
                st.session_state.pending = q
    st.divider()
    if st.button("🗑 New conversation", width="stretch"):
        st.session_state.history = []
    st.caption(f"Answer model: `{config.ANSWER_MODEL}`" + (" · **MOCK MODE**" if config.MOCK else ""))

tab_chat, tab_cmp, tab_kg, tab_eval, tab_arch = st.tabs(
    ["💬 Ask DECODE", "⚖️ Compare systems", "🕸 Knowledge graph", "📊 Evaluation", "🏗 How it works"])

# ----------------------------------------------------------------------------- chat
with tab_chat:
    st.session_state.setdefault("history", [])
    for i, m in enumerate(st.session_state.history):
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m["role"] == "assistant" and "out" in m:
                badge(m["out"])
                if show:
                    with st.expander("How DECODE reasoned", expanded=False):
                        show_trace(m["out"]["trace"], f"h{i}")
    q = st.chat_input("Ask an economics question, e.g. 'Why does the ECB raise rates when inflation is high?'")
    q = q or st.session_state.pop("pending", None)
    if q:
        with st.chat_message("user"):
            st.markdown(q)
        hist = [{"role": m["role"], "content": m["content"]} for m in st.session_state.history[-8:]]
        with st.chat_message("assistant"):
            with st.spinner("Searching the knowledge graph and the statistics database..."):
                out = bot().answer(q, system, hist)
            st.markdown(out["answer"])
            badge(out)
            if show:
                with st.expander("How DECODE reasoned", expanded=True):
                    show_trace(out["trace"], "new")
        st.session_state.history += [{"role": "user", "content": q},
                                     {"role": "assistant", "content": out["answer"], "out": out}]

# ----------------------------------------------------------------------------- compare
with tab_cmp:
    st.markdown("Same LLM, same popularisation prompt — **only the source of knowledge changes**.")
    cq = st.text_input("Question", EXAMPLES["Statistics"][0], key="cmp_q")
    chosen = st.multiselect("Systems", EVAL_SYSTEMS, default=["llm_only", "decode"], format_func=LABELS.get)
    if st.button("Compare", type="primary") and chosen:
        cols = st.columns(len(chosen))
        for c, s in zip(cols, chosen):
            with c:
                st.subheader(LABELS[s])
                with st.spinner("..."):
                    o = bot().answer(cq, s)
                st.markdown(o["answer"])
                v = o["verification"]
                (st.success if v["ok"] else st.error)(
                    "✅ all figures sourced" if v["ok"] else f"⚠️ unsourced figures: {v['unsupported']}")
                st.caption(f"{o['latency_s']} s · {o['tokens']:,} tokens")

# ----------------------------------------------------------------------------- graph
with tab_kg:
    g = bot().graph
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Concepts", len(g.nodes))
    c2.metric("Relations", len(g.edges))
    c3.metric("Communities", len(g.communities))
    c4.metric("Source chunks", len(g.chunks))
    st.caption("Built automatically by an LLM from raw course texts (GraphRAG-style). Colours = communities (Louvain).")
    embed(g.to_html(max_nodes=120, height="620px"), 630)
    with st.expander("Community summaries (generated by the LLM)"):
        for cid, c in g.communities.items():
            if c["summary"]:
                names = ", ".join(g.nodes[m]["name"] for m in c["members"][:10])
                st.markdown(f"**Community {cid}** — {names}\n\n{c['summary']}")

# ----------------------------------------------------------------------------- evaluation
with tab_eval:
    summ = config.RESULTS_DIR / "summary.csv"
    if not summ.exists():
        st.info("No results yet. Run `python eval/run_eval.py` (24 questions × 5 systems).")
    else:
        df = pd.read_csv(summ, index_col=0)
        st.markdown("**24 questions** (8 concepts, 8 multi-hop, 8 numeric) · LLM judge + automatic figure check")
        st.dataframe(df, width="stretch")
        imgs = [p for p in ("correctness_by_type.png", "numeric_accuracy.png") if (config.RESULTS_DIR / p).exists()]
        for c, p in zip(st.columns(max(1, len(imgs))), imgs):
            c.image(str(config.RESULTS_DIR / p))
    ans = config.RESULTS_DIR / "answers.jsonl"
    if ans.exists():  # browse the recorded answers (also a fallback when there is no Internet)
        st.subheader("Recorded answers")
        rec = [json.loads(line) for line in ans.read_text(encoding="utf-8").splitlines() if line.strip()]
        qs = list(dict.fromkeys(r["question"] for r in rec))
        pick = st.selectbox("Question", qs)
        rows = [r for r in rec if r["question"] == pick]
        for c, r in zip(st.columns(len(rows)), rows):
            with c:
                st.markdown(f"**{LABELS.get(r['system'], r['system'])}**")
                st.markdown(r["answer"])
                st.caption(" · ".join(f"{k}: {r[k]}" for k in ("correctness", "numeric_acc", "num_faithful")
                                      if r.get(k) is not None))

# ----------------------------------------------------------------------------- architecture
with tab_arch:
    st.graphviz_chart("""
digraph {
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#f4f4f4", fontname="Helvetica"];
  corpus [label="Raw course texts\\n(10 documents)"]; extract [label="LLM extraction\\nentities + relations"];
  kg [label="Knowledge graph\\n+ Louvain communities\\n+ LLM summaries", fillcolor="#e3f0d8"];
  csv [label="INSEE statistics DB\\n(inflation, GDP, unemployment)", fillcolor="#dbe7f5"];
  user [label="User question", shape=ellipse, fillcolor="#fff"]; agent [label="DECODE agent\\n(Claude, tool use)", fillcolor="#fbe3cc"];
  t1 [label="search_knowledge_graph\\n(entity linking, 2-hop)"]; t2 [label="query_statistics\\n(exact aggregates)"]; t3 [label="calculator"];
  check [label="Figure check\\n(+1 self-correction)", fillcolor="#fde2e2"];
  out [label="Popularised answer\\n(constraint-based generation,\\nsources cited)", shape=ellipse, fillcolor="#fff"];
  corpus -> extract -> kg; user -> agent; agent -> t1 -> kg [dir=both]; agent -> t2 -> csv [dir=both]; agent -> t3;
  agent -> check -> out; check -> agent [style=dashed, label="unsourced figure"];
}""")
    st.markdown("""
**Constraint-based generation** — every answer: *In short* (1–2 sentences) → *Explanation* (≤120 words, short sentences)
→ one everyday example → technical terms defined → figures with year, unit and source → *Key terms*.

**Why tools?** LLMs are unreliable at exact arithmetic (Dziri et al., 2023): figures come from the statistics
database and the calculator, and a deterministic check rejects any figure no source supports.

**Why a graph?** Typed relations let the model chain causes (ECB → rates → demand → inflation → unemployment)
with traceable sources (Edge et al., 2024; Luo et al., 2024).
""")
