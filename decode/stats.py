"""INSEE statistics and calculator, used as tools by the agent."""
from __future__ import annotations

import ast
import json
import operator as op

import pandas as pd

from . import config

OPERATIONS = ["series", "mean", "sum", "min", "max", "change", "cumulative_growth", "argmax", "argmin"]


def _indicators(csv_path=config.STATS_CSV):
    """Indicators available in the statistics table, with their unit."""
    try:
        df = pd.read_csv(csv_path, usecols=["indicator", "unit"]).drop_duplicates("indicator")
    except (FileNotFoundError, ValueError):
        return ["inflation", "gdp_growth", "unemployment"], ""
    return list(df.indicator), "; ".join(f"{i} ({u})" for i, u in zip(df.indicator, df.unit))


INDICATORS, _INDICATOR_TEXT = _indicators()


class StatsDB:
    def __init__(self, csv_path=config.STATS_CSV):
        self.df = pd.read_csv(csv_path)

    def indicators(self) -> list[dict]:
        out = []
        for (ind, ctry), g in self.df.groupby(["indicator", "country"]):
            out.append({"indicator": ind, "country": ctry, "unit": g["unit"].iloc[0],
                        "years": f"{g.year.min()}-{g.year.max()}"})
        return out

    def query(self, indicator: str, operation: str = "series", country: str = "FRA",
              start_year: int | None = None, end_year: int | None = None) -> dict:
        d = self.df[(self.df.indicator == indicator) & (self.df.country == country)]
        if d.empty:
            return {"error": f"unknown indicator/country '{indicator}'/'{country}'",
                    "available": self.indicators()}
        if start_year is not None:
            d = d[d.year >= int(start_year)]
        if end_year is not None:
            d = d[d.year <= int(end_year)]
        d = d.sort_values("year")
        if d.empty:
            return {"error": "no data for this period", "available": self.indicators()}
        s = dict(zip(d.year.astype(int), d.value.astype(float)))
        years = list(s)
        res = {"indicator": indicator, "country": country, "unit": d.unit.iloc[0],
               "source": d.source.iloc[0], "years_used": years, "values": s}
        if len(years) > 1 and years != list(range(years[0], years[-1] + 1)):
            res["warning"] = "missing years in the requested period"
        v = list(s.values())
        if operation == "series":
            pass
        elif operation == "mean":
            res["result"] = round(sum(v) / len(v), 3)
        elif operation == "sum":
            res["result"] = round(sum(v), 3)
        elif operation == "min":
            res["result"] = min(v)
        elif operation == "max":
            res["result"] = max(v)
        elif operation == "argmax":
            res["result"] = max(s, key=s.get)
        elif operation == "argmin":
            res["result"] = min(s, key=s.get)
        elif operation == "change":  # in points
            res["result"] = round(v[-1] - v[0], 3)
            res["explanation"] = f"{v[-1]} ({years[-1]}) - {v[0]} ({years[0]}) in percentage points"
        elif operation == "cumulative_growth":
            acc = 1.0
            for x in v:
                acc *= 1 + x / 100
            res["result"] = round((acc - 1) * 100, 3)
            res["explanation"] = "product of (1 + rate/100) over the years, minus 1, in %"
        else:
            return {"error": f"unknown operation, use one of {OPERATIONS}"}
        return res


_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.Pow: op.pow, ast.USub: op.neg, ast.UAdd: op.pos, ast.Mod: op.mod}


def calculator(expression: str) -> dict:
    """Arithmetic only, no eval()."""
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("only numbers and + - * / ** % ( ) are allowed")
    try:
        return {"expression": expression, "result": round(ev(ast.parse(expression, mode="eval").body), 6)}
    except Exception as e:
        return {"error": str(e)}


STATS_TOOLS = [
    {"name": "query_statistics",
     "description": ("Look up official macroeconomic statistics (INSEE, Eurostat, ECB) and compute aggregates "
                     "exactly. ALWAYS use this tool for any figure or calculation about real data; never compute "
                     f"yourself. Indicators: {_INDICATOR_TEXT}. Countries: ISO 3-letter codes (FRA, DEU, ITA, "
                     "ESP...), EU27 and EA20 for the aggregates; ECB rates use EA20. For France, inflation is the "
                     "INSEE CPI. Operations: series (raw values), mean, sum, min, max, argmax/argmin (year of "
                     "max/min), change (last minus first, in points), cumulative_growth (compound % growth over "
                     "the period)."),
     "input_schema": {"type": "object", "properties": {
         "indicator": {"type": "string", "enum": INDICATORS},
         "operation": {"type": "string", "enum": OPERATIONS},
         "country": {"type": "string", "default": "FRA"},
         "start_year": {"type": "integer"}, "end_year": {"type": "integer"}},
         "required": ["indicator", "operation"]}},
    {"name": "calculator",
     "description": "Evaluate an arithmetic expression exactly, e.g. '(5.2 + 4.9) / 2'. Use it for any extra arithmetic.",
     "input_schema": {"type": "object", "properties": {"expression": {"type": "string"}},
                      "required": ["expression"]}},
]


def run_stats_tool(db: StatsDB, name: str, args: dict) -> str:
    if name == "query_statistics":
        return json.dumps(db.query(**args), default=str)
    if name == "calculator":
        return json.dumps(calculator(args.get("expression", "")))
    return json.dumps({"error": f"unknown tool {name}"})
