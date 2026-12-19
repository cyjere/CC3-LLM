"""Offline tests (no API key): `pytest -q`. They run the whole pipeline with the mock LLM."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["DECODE_MOCK"] = "1"
_tmp = Path(tempfile.mkdtemp())
os.environ.setdefault("DECODE_GRAPH_PATH", str(_tmp / "graph.json"))
os.environ.setdefault("DECODE_RESULTS_DIR", str(_tmp / "results"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from decode.agent import EVAL_SYSTEMS, Decode  # noqa: E402
from decode.kg import KnowledgeGraph  # noqa: E402
from decode.llm import LLMResponse  # noqa: E402
from decode.stats import StatsDB, calculator  # noqa: E402
from decode.verify import check_numbers, support_from  # noqa: E402


@pytest.fixture(scope="module")
def graph():
    return KnowledgeGraph().build(verbose=False)


# ------------------------------------------------------------------ deterministic tools
def test_cumulative_inflation_2021_2023():
    r = StatsDB().query("inflation", "cumulative_growth", start_year=2021, end_year=2023)
    assert r["result"] == pytest.approx(12.12, abs=0.01)


def test_missing_years_are_reported():
    r = StatsDB().query("unemployment", "series", start_year=2015, end_year=2018)
    assert "warning" in r


def test_calculator_is_sandboxed():
    assert calculator("(5.2 + 4.9) / 2")["result"] == pytest.approx(5.05)
    assert "error" in calculator("__import__('os').system('ls')")


# ------------------------------------------------------------------ figure check
def test_check_accepts_sourced_and_rounded_figures():
    sup = support_from('{"values": {"2022": 5.2, "2023": 4.9}, "result": 12.121}')
    assert check_numbers("Prices rose by 12.1% (5,2 % in 2022, 4.9% in 2023) [stats: INSEE].", sup)["ok"]


def test_check_flags_invented_figure():
    v = check_numbers("Inflation reached 6.3% in 2022.", support_from('{"values": {"2022": 5.2}}'))
    assert v["unsupported"] == [6.3]


# ------------------------------------------------------------------ graph + agent
def test_graph_retrieval_returns_subgraph(graph):
    g = graph.retrieve("How does monetary policy affect inflation?")
    assert g["seeds"] and g["subgraph"]["nodes"]


@pytest.mark.parametrize("system", EVAL_SYSTEMS)
def test_every_system_answers(graph, system):
    out = Decode(graph).answer("What was inflation in France in 2022?", system)
    assert out["answer"] and "verification" in out


def test_agent_self_corrects_unsourced_figure(graph, monkeypatch):
    """Scripted LLM: 1st final answer invents a figure, the check sends it back, 2nd answer is fixed."""
    script = iter([
        LLMResponse("Inflation was 6.3% in 2022."),             # draft with an invented figure
        LLMResponse("", [{"id": "t", "name": "query_statistics",
                          "input": {"indicator": "inflation", "operation": "series",
                                    "start_year": 2022, "end_year": 2022}}],
                    [{"type": "tool_use", "id": "t", "name": "query_statistics",
                      "input": {"indicator": "inflation", "operation": "series",
                                "start_year": 2022, "end_year": 2022}}], "tool_use"),
        LLMResponse("Inflation was 5.2% in 2022 [stats: INSEE]."),
    ])

    class Scripted:
        def chat(self, *a, **k):
            return next(script)

    bot = Decode(graph)
    bot.llm = Scripted()
    out = bot.answer("What was inflation in 2022?", "decode")
    assert "5.2" in out["answer"] and out["verification"]["ok"]
    assert any("verify" in t and t["verify"]["unsupported"] == [6.3] for t in out["trace"])


def test_no_self_correction_in_ablation(graph):
    class Liar:
        def chat(self, *a, **k):
            return LLMResponse("Inflation was 6.3% in 2022.")

    bot = Decode(graph)
    bot.llm = Liar()
    out = bot.answer("What was inflation in 2022?", "decode_nocheck")
    assert out["verification"]["unsupported"] == [6.3]
