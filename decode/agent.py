"""The DECODE popularising agent and the baselines it is compared with.

Systems (same LLM, same popularisation prompt, only the grounding changes):
  llm_only  : the model answers from its parametric knowledge.
  rag       : classic chunk RAG (BM25 top-k over corpus + statistics rendered as text).
  graphrag  : knowledge-graph context injected in the prompt (no tools; the LLM does arithmetic).
  decode    : full system = tool-using agent: knowledge-graph search + statistics DB + calculator,
              followed by a deterministic numerical-faithfulness check with one self-correction round.

Every answer goes through `verify.check_numbers`, so all systems get the same
`verification` field (numbers in the answer that no source supports).
"""
from __future__ import annotations

import json
import time

from . import config
from .corpus import load_chunks, stats_as_text_chunks
from .kg import KnowledgeGraph
from .llm import get_llm
from .retrieval import BM25
from .stats import STATS_TOOLS, StatsDB, run_stats_tool
from .verify import check_numbers, support_from

POPULARISE = """You are DECODE, an assistant that makes economics understandable for non-specialists
(high-school level). Constraint-based generation rules - follow ALL of them:
1. Start with "**In short:**" and a one- or two-sentence direct answer.
2. Then "**Explanation:**" in at most 120 words, with short sentences (max ~20 words each).
3. Give ONE concrete everyday example (shopping, rent, salary, a café...).
4. Every technical term you use must be defined in plain words the first time it appears.
5. If you give numbers, state the year, the unit and the source.
6. End with "**Key terms:**" listing at most 3 terms with a 1-line definition each.
7. Never invent figures. If you are not sure, say so."""

GROUNDED = """
Ground your answer in the CONTEXT below. Prefer facts from the context over your own memory, and
cite the ids in square brackets (e.g. [03_inflation#0] or [stats]) after the sentences that use them.
If the context does not contain the answer, say what is missing."""

AGENT = """
You have tools. Use `search_knowledge_graph` to retrieve verified economic knowledge before
explaining a concept (you may call it several times for multi-step questions), and use
`query_statistics` / `calculator` for EVERY number or calculation - never do arithmetic yourself.
Cite sources as [graph] or [stats: INSEE]."""

KG_TOOL = {"name": "search_knowledge_graph",
           "description": ("Search the economics knowledge graph. Returns linked concepts, typed relations "
                           "between them (multi-hop), community summaries and source passages. "
                           "Use a short query naming the concepts you need, e.g. 'interest rates inflation'."),
           "input_schema": {"type": "object", "properties": {"query": {"type": "string"}},
                            "required": ["query"]}}

SYSTEMS = ["llm_only", "rag", "graphrag", "decode"]
# ablation used in the evaluation: full agent without the self-correction round
EVAL_SYSTEMS = SYSTEMS[:3] + ["decode_nocheck", "decode"]


_REPLAY: dict | None = None


def _replay_cache() -> dict:
    global _REPLAY
    if _REPLAY is None:
        _REPLAY = {}
        path = config.REPLAY_PATH
        if path and path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    _REPLAY[rec["key"]] = rec["out"]
    return _REPLAY


class Decode:
    def __init__(self, graph: KnowledgeGraph | None = None):
        self.llm = get_llm()
        self.db = StatsDB()
        self._graph = graph
        self._rag = None

    @property
    def graph(self):
        if self._graph is None:
            self._graph = KnowledgeGraph.load()
        return self._graph

    def _rag_index(self):
        if self._rag is None:
            chunks = load_chunks() + stats_as_text_chunks()
            self._rag = (chunks, BM25([c.text for c in chunks]))
        return self._rag

    # --------------------------------------------------------------------------
    def answer(self, question: str, system: str = "decode", history: list | None = None,
               self_correct: bool = True) -> dict:
        """Answer with one system. With DECODE_REPLAY set, a run recorded earlier with
        DECODE_RECORD (same system and question) is returned as is (used to film the demo video
        offline with genuine model outputs); otherwise the system runs live."""
        key = f"{system}\n{question.strip()}"
        if config.REPLAY_PATH and key in _replay_cache():
            return json.loads(json.dumps(_replay_cache()[key]))
        out = self._answer_live(question, system, history, self_correct)
        if config.RECORD_PATH:
            with open(config.RECORD_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "out": out}, ensure_ascii=False, default=str) + "\n")
        return out

    def _answer_live(self, question: str, system: str = "decode", history: list | None = None,
                     self_correct: bool = True) -> dict:
        t0 = time.time()
        history = list(history or [])
        trace = []
        user_turns = [m["content"] for m in history if m["role"] == "user" and isinstance(m["content"], str)]
        if system == "llm_only":
            r = self.llm.chat(history + [{"role": "user", "content": question}], system=POPULARISE)
            out = {"answer": r.text, "tokens": r.input_tokens + r.output_tokens, "support": []}
        elif system == "rag":
            chunks, bm = self._rag_index()
            hits = bm.top_k(question, config.TOP_K_CHUNKS)
            ctx = "\n\n".join(f"[{chunks[i].id}] {chunks[i].text}" for i, _ in hits)
            trace.append({"retrieved": [chunks[i].id for i, _ in hits]})
            r = self.llm.chat(history + [{"role": "user", "content": f"CONTEXT:\n{ctx}\n\nQUESTION: {question}"}],
                              system=POPULARISE + GROUNDED)
            out = {"answer": r.text, "tokens": r.input_tokens + r.output_tokens, "support": [ctx]}
        elif system == "graphrag":
            g = self.graph.retrieve(question)
            ctx = KnowledgeGraph.format_context(g)
            # numbers are only available as text here: the LLM must compute by itself
            ctx += "\n\n## Statistics\n" + "\n".join(f"[stats] {c.text}" for c in stats_as_text_chunks())
            trace.append({"tool": "kg", "query": question, "seeds": g["seeds"], "relations": g["relations"][:10],
                          "subgraph": g["subgraph"]})
            r = self.llm.chat(history + [{"role": "user", "content": f"CONTEXT:\n{ctx}\n\nQUESTION: {question}"}],
                              system=POPULARISE + GROUNDED)
            out = {"answer": r.text, "tokens": r.input_tokens + r.output_tokens, "support": [ctx]}
        elif system in ("decode", "decode_nocheck"):
            out = self._agent(question, history, trace, self_correct=self_correct and system == "decode")
        else:
            raise ValueError(f"unknown system {system}; choose from {EVAL_SYSTEMS}")
        support = support_from(question, *user_turns, *out.pop("support"))
        out["verification"] = out.get("verification") or check_numbers(out["answer"], support)
        out.update({"system": system, "latency_s": round(time.time() - t0, 2), "trace": trace})
        return out

    def _run_tool(self, call, question, trace) -> str:
        if call["name"] == "search_knowledge_graph":
            q = call["input"].get("query", question)
            g = self.graph.retrieve(q)
            trace.append({"tool": "search_knowledge_graph", "query": q, "seeds": g["seeds"],
                          "relations": g["relations"][:10], "subgraph": g["subgraph"]})
            return KnowledgeGraph.format_context(g)
        content = run_stats_tool(self.db, call["name"], call["input"])
        trace.append({"tool": call["name"], "input": call["input"], "output": json.loads(content)})
        return content

    def _agent(self, question, history, trace, max_steps=6, self_correct=True):
        tools = [KG_TOOL] + STATS_TOOLS
        msgs = history + [{"role": "user", "content": question}]
        user_turns = [m["content"] for m in history if m["role"] == "user" and isinstance(m["content"], str)]
        tokens, tool_outputs, revised = 0, [], False
        for step in range(max_steps + 1):
            if step == max_steps:  # budget exhausted: force a final answer
                stop = {"type": "text", "text": "Stop using tools and write the final answer now."}
                if isinstance(msgs[-1]["content"], list):
                    msgs[-1]["content"].append(stop)
                else:
                    msgs[-1]["content"] = [{"type": "text", "text": msgs[-1]["content"]}, stop]
            # tools stay declared on every call: the API requires it once tool blocks are in the history
            r = self.llm.chat(msgs, system=POPULARISE + AGENT, tools=tools)
            tokens += r.input_tokens + r.output_tokens
            if r.tool_calls and step < max_steps:
                msgs.append({"role": "assistant", "content": r.raw_content})
                results = []
                for call in r.tool_calls:
                    content = self._run_tool(call, question, trace)
                    tool_outputs.append(content)
                    results.append({"type": "tool_result", "tool_use_id": call["id"], "content": content})
                msgs.append({"role": "user", "content": results})
                continue
            # final answer: deterministic check that every figure comes from a source
            ver = check_numbers(r.text, support_from(question, *user_turns, *tool_outputs))
            trace.append({"verify": {"unsupported": ver["unsupported"], "revision": revised}})
            if ver["ok"] or revised or not self_correct or step == max_steps:
                return {"answer": r.text, "tokens": tokens, "support": tool_outputs, "verification": ver}
            revised = True
            msgs.append({"role": "assistant", "content": r.raw_content or [{"type": "text", "text": r.text}]})
            msgs.append({"role": "user", "content": (
                "Automatic check: your answer contains figures that no tool returned: "
                f"{', '.join(map(str, ver['unsupported']))}. Get each of them with query_statistics / calculator, "
                "or remove it. Then rewrite the complete final answer in the same format.")})
        return {"answer": r.text, "tokens": tokens, "support": tool_outputs,
                "verification": check_numbers(r.text, support_from(question, *tool_outputs))}
