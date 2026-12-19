"""Thin wrapper around the Anthropic Messages API, plus an offline mock.

All components call `get_llm().chat(...)`, so the rest of the code never depends on
the provider. The mock makes the pipeline testable without an API key.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

from . import config


@dataclass
class LLMResponse:
    text: str
    tool_calls: list = field(default_factory=list)  # [{"id","name","input"}]
    raw_content: list = field(default_factory=list)  # assistant content blocks to echo back
    stop_reason: str = "end_turn"
    input_tokens: int = 0
    output_tokens: int = 0


class AnthropicLLM:
    def __init__(self):
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise SystemExit("pip install anthropic  (or set DECODE_MOCK=1)") from e
        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY

    def chat(self, messages, system="", model=None, tools=None, max_tokens=1200, temperature=0.0):
        kwargs = dict(model=model or config.ANSWER_MODEL, max_tokens=max_tokens,
                      system=system, messages=messages, temperature=temperature)
        if tools:
            kwargs["tools"] = tools
        import anthropic
        for attempt in range(6):
            try:
                resp = self.client.messages.create(**kwargs)
                break
            except (anthropic.BadRequestError, TypeError) as e:
                # some models / SDK versions do not accept `temperature`: drop it once and retry
                if "temperature" in str(e) and "temperature" in kwargs:
                    kwargs.pop("temperature")
                    continue
                raise
            except (anthropic.RateLimitError, anthropic.InternalServerError,
                    anthropic.APIConnectionError, anthropic.APITimeoutError) as e:
                if attempt == 5:
                    raise
                wait = 2 ** attempt
                print(f"  [llm] {type(e).__name__}: retry in {wait}s")
                time.sleep(wait)
        text, calls, raw = [], [], []
        for block in resp.content:
            if block.type == "text":
                text.append(block.text)
                raw.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                calls.append({"id": block.id, "name": block.name, "input": block.input})
                raw.append({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})
        return LLMResponse("".join(text), calls, raw, resp.stop_reason,
                           resp.usage.input_tokens, resp.usage.output_tokens)


class MockLLM:
    """Deterministic fake LLM. Good enough to exercise every code path offline."""

    KEY_TERMS = ["inflation", "monetary policy", "interest rate", "european central bank",
                 "unemployment", "gdp", "fiscal policy", "public debt", "budget deficit",
                 "aggregate demand", "phillips curve", "okun's law", "elasticity", "tax incidence",
                 "monopoly", "deadweight loss", "externality", "pigouvian tax", "carbon tax",
                 "comparative advantage", "opportunity cost", "tariff", "exchange rate",
                 "supply", "demand", "equilibrium", "consumer price index", "purchasing power",
                 "minimum wage", "public goods", "fiscal multiplier", "recession"]

    def chat(self, messages, system="", model=None, tools=None, max_tokens=1200, temperature=0.0):
        last = messages[-1]["content"]
        prompt = last if isinstance(last, str) else json.dumps(last)
        low = prompt.lower()
        if "extract entities" in system.lower():
            found = [t for t in self.KEY_TERMS if t in low]
            ents = [{"name": t.title(), "type": "CONCEPT", "description": f"{t} (mock description)"} for t in found]
            rels = [{"source": a.title(), "target": b.title(), "relation": "related to",
                     "description": f"{a} is linked to {b}", "strength": 5}
                    for a, b in zip(found, found[1:])]
            return LLMResponse(json.dumps({"entities": ents, "relations": rels}))
        if "summarise this community" in system.lower():
            return LLMResponse("Mock community summary: " + prompt[:200])
        if "you are a strict grader" in system.lower():
            return LLMResponse(json.dumps({"correctness": 1, "key_points_covered": 1,
                                           "clarity": 3, "hallucination": False, "comment": "mock"}))
        # Agent behaviour: first turn -> call a tool if available; then answer.
        if tools and isinstance(last, str):
            names = [t["name"] for t in tools]
            if re.search(r"\b(19|20)\d\d\b", low) and "query_statistics" in names:
                year = re.search(r"\b(?:19|20)\d\d\b", low).group(0)
                ind = "inflation" if "inflation" in low else "unemployment" if "unemploy" in low else "gdp_growth"
                return LLMResponse("", [{"id": "t1", "name": "query_statistics",
                                         "input": {"indicator": ind, "operation": "series",
                                                   "start_year": int(year), "end_year": int(year)}}],
                                   [{"type": "tool_use", "id": "t1", "name": "query_statistics",
                                     "input": {"indicator": ind, "operation": "series",
                                               "start_year": int(year), "end_year": int(year)}}],
                                   "tool_use")
            return LLMResponse("", [{"id": "t2", "name": "search_knowledge_graph", "input": {"query": last}}],
                               [{"type": "tool_use", "id": "t2", "name": "search_knowledge_graph",
                                 "input": {"query": last}}], "tool_use")
        ctx = prompt[-300:].replace("\n", " ")
        return LLMResponse("**In short:** mock answer.\n\n**Explanation:** " + ctx)


_LLM = None


def get_llm():
    global _LLM
    if _LLM is None:
        _LLM = MockLLM() if config.MOCK else AnthropicLLM()
    return _LLM


def parse_json(text: str):
    """Extract the first JSON object from a model answer (tolerates ```json fences)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"No JSON found in: {text[:200]}")
    return json.loads(m.group(0))
