"""Knowledge-graph construction and graph-based retrieval (GraphRAG-style).

Pipeline (inspired by Edge et al., 2024, "From Local to Global: A Graph RAG Approach"):
  1. split the corpus into chunks;
  2. ask an LLM to extract entities + relations from each chunk (JSON);
  3. merge duplicates into one graph (nodes = concepts, edges = typed relations,
     each element keeps the ids of the chunks it comes from -> traceability);
  4. detect communities of densely linked concepts and summarise each with the LLM;
  5. at query time: link the question to entities, expand the k-hop neighbourhood,
     and return relations + community summaries + source chunks as grounded context.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

from . import config
from .corpus import Chunk, load_chunks
from .llm import get_llm, parse_json
from .retrieval import BM25, tokenize

EXTRACT_SYSTEM = """You extract entities and relations to build an economics knowledge graph.
Extract entities and relations from the text given by the user.
- Entities: economic concepts, indicators, policies, institutions, laws/theories, economists, events.
  Use short canonical English names in singular (e.g. "Inflation", "European Central Bank", "Phillips Curve").
  type is one of: CONCEPT, INDICATOR, POLICY, INSTITUTION, THEORY, PERSON, EVENT, INSTRUMENT.
  description: one factual sentence based ONLY on the text.
- Relations: directed links between two extracted entities. relation is a short verb phrase
  (e.g. "reduces", "is measured by", "is a type of", "causes", "is set by", "corrects").
  description: one sentence explaining the link, based ONLY on the text. strength: 1-10.
Never invent facts that are not in the text.
Answer with JSON only: {"entities":[{"name","type","description"}],
"relations":[{"source","target","relation","description","strength"}]}"""

COMMUNITY_SYSTEM = """Summarise this community of related economic concepts for a student.
Write 3-5 sentences that explain how the concepts are connected, using only the facts given."""


def norm(name: str) -> str:
    n = re.sub(r"\s+", " ", name.strip().lower())
    n = re.sub(r"^(the|a|an) ", "", n)
    n = re.sub(r"\(.*?\)", "", n).strip()
    if n.endswith("s") and not n.endswith(("ss", "us", "is", "ics")) and len(n) > 4:
        n = n[:-1]
    return n


class KnowledgeGraph:
    def __init__(self):
        self.nodes: dict[str, dict] = {}          # key -> {name,type,descriptions[],chunks[]}
        self.edges: dict[tuple, dict] = {}        # (src,tgt,rel) -> {description[],weight,chunks[]}
        self.chunks: dict[str, str] = {}          # chunk id -> text
        self.communities: dict[int, dict] = {}    # cid -> {members[], summary}
        self.node_comm: dict[str, int] = {}

    # ------------------------------------------------------------------ build
    def add_extraction(self, data: dict, chunk_id: str):
        for e in data.get("entities", []):
            if not e.get("name"):
                continue
            k = norm(e["name"])
            n = self.nodes.setdefault(k, {"name": e["name"], "type": e.get("type", "CONCEPT"),
                                          "descriptions": [], "chunks": []})
            if e.get("description") and e["description"] not in n["descriptions"]:
                n["descriptions"].append(e["description"])
            if chunk_id not in n["chunks"]:
                n["chunks"].append(chunk_id)
        for r in data.get("relations", []):
            s, t = norm(r.get("source", "")), norm(r.get("target", ""))
            if not s or not t or s == t:
                continue
            for k, nm in ((s, r["source"]), (t, r["target"])):  # relation may mention a new entity
                self.nodes.setdefault(k, {"name": nm, "type": "CONCEPT", "descriptions": [], "chunks": [chunk_id]})
            key = (s, t, r.get("relation", "related to").lower())
            ed = self.edges.setdefault(key, {"descriptions": [], "weight": 0.0, "chunks": []})
            if r.get("description") and r["description"] not in ed["descriptions"]:
                ed["descriptions"].append(r["description"])
            ed["weight"] += float(r.get("strength", 5) or 5)
            if chunk_id not in ed["chunks"]:
                ed["chunks"].append(chunk_id)

    def build(self, chunks: list[Chunk] | None = None, verbose=True):
        chunks = chunks or load_chunks()
        llm = get_llm()
        for i, ch in enumerate(chunks, 1):
            self.chunks[ch.id] = ch.text
            if verbose:
                print(f"[extract] {i}/{len(chunks)} {ch.id}")
            resp = llm.chat([{"role": "user", "content": ch.text}], system=EXTRACT_SYSTEM,
                            model=config.EXTRACT_MODEL, max_tokens=3000)
            try:
                self.add_extraction(parse_json(resp.text), ch.id)
            except Exception as e:  # keep going if one chunk fails
                print(f"  ! could not parse extraction for {ch.id}: {e}")
        self.detect_communities()
        self.summarise_communities(verbose)
        return self

    # ------------------------------------------------------------ communities
    def adjacency(self):
        adj = defaultdict(lambda: defaultdict(float))
        for (s, t, _), ed in self.edges.items():
            adj[s][t] += ed["weight"]
            adj[t][s] += ed["weight"]
        return adj

    def detect_communities(self, seed=42):
        try:
            import networkx as nx
            g = nx.Graph()
            g.add_nodes_from(self.nodes)
            for s, nbrs in self.adjacency().items():
                for t, w in nbrs.items():
                    g.add_edge(s, t, weight=w)
            parts = nx.community.louvain_communities(g, weight="weight", seed=seed)
        except ImportError:  # pure-Python label propagation fallback
            adj = self.adjacency()
            label = {n: n for n in self.nodes}
            for _ in range(20):
                changed = False
                for n in sorted(self.nodes):
                    if not adj[n]:
                        continue
                    score = defaultdict(float)
                    for m, w in adj[n].items():
                        score[label[m]] += w
                    best = max(sorted(score), key=lambda l: score[l])
                    if best != label[n]:
                        label[n], changed = best, True
                if not changed:
                    break
            groups = defaultdict(set)
            for n, l in label.items():
                groups[l].add(n)
            parts = list(groups.values())
        parts = sorted(parts, key=len, reverse=True)
        self.communities = {i: {"members": sorted(p), "summary": ""} for i, p in enumerate(parts)}
        self.node_comm = {n: i for i, p in enumerate(parts) for n in p}

    def summarise_communities(self, verbose=True, min_size=3):
        llm = get_llm()
        for cid, c in self.communities.items():
            if len(c["members"]) < min_size:
                continue
            facts = self._facts_for(set(c["members"]), limit=40)
            if verbose:
                print(f"[community] {cid} ({len(c['members'])} entities)")
            resp = llm.chat([{"role": "user", "content": facts}], system=COMMUNITY_SYSTEM,
                            model=config.EXTRACT_MODEL, max_tokens=500)
            c["summary"] = resp.text.strip()

    def _facts_for(self, keys: set[str], limit=40) -> str:
        lines = []
        for k in keys:
            n = self.nodes[k]
            if n["descriptions"]:
                lines.append(f"- {n['name']}: {n['descriptions'][0]}")
        rels = [(ed["weight"], s, t, r, ed) for (s, t, r), ed in self.edges.items() if s in keys and t in keys]
        for _, s, t, r, ed in sorted(rels, reverse=True)[:limit]:
            lines.append(f"- {self.nodes[s]['name']} --{r}--> {self.nodes[t]['name']}")
        return "\n".join(lines)

    # -------------------------------------------------------------- retrieval
    def _ensure_index(self):
        if getattr(self, "_bm25", None) is None:
            self._keys = list(self.nodes)
            texts = [self.nodes[k]["name"] + " " + " ".join(self.nodes[k]["descriptions"]) for k in self._keys]
            self._bm25 = BM25(texts)

    def link_entities(self, question: str, k=6) -> list[str]:
        """Exact (normalised) name mentions first, then BM25 over entity descriptions."""
        self._ensure_index()
        q = " " + " ".join(tokenize(question)) + " "
        seeds = []
        for key in sorted(self.nodes, key=len, reverse=True):
            name_toks = " ".join(tokenize(self.nodes[key]["name"]))
            if name_toks and f" {name_toks} " in q and key not in seeds:
                seeds.append(key)
        for i, _ in self._bm25.top_k(question, k):
            if self._keys[i] not in seeds:
                seeds.append(self._keys[i])
        return seeds[:k]

    def retrieve(self, question: str, hops=config.GRAPH_HOPS, max_edges=config.MAX_GRAPH_EDGES) -> dict:
        seeds = self.link_entities(question)
        adj = self.adjacency()
        dist = {s: 0 for s in seeds}
        frontier = list(seeds)
        for h in range(1, hops + 1):
            nxt = []
            for n in frontier:
                for m in adj.get(n, {}):
                    if m not in dist:
                        dist[m] = h
                        nxt.append(m)
            frontier = nxt
        qtok = set(tokenize(question))
        scored = []
        for (s, t, r), ed in self.edges.items():
            if s in dist and t in dist:
                overlap = len(qtok & set(tokenize(" ".join(ed["descriptions"]) + " " + s + " " + t)))
                score = ed["weight"] / (1 + dist[s] + dist[t]) + 3 * overlap
                scored.append((score, s, t, r, ed))
        scored.sort(key=lambda x: -x[0])
        rel_lines = []
        for _, s, t, r, ed in scored[:max_edges]:
            desc = ed["descriptions"][0] if ed["descriptions"] else ""
            rel_lines.append(f"({self.nodes[s]['name']}) --[{r}]--> ({self.nodes[t]['name']}): {desc} "
                             f"[src: {', '.join(ed['chunks'][:2])}]")
        ent_lines = [f"{self.nodes[k]['name']} ({self.nodes[k]['type']}): "
                     f"{self.nodes[k]['descriptions'][0] if self.nodes[k]['descriptions'] else ''}" for k in seeds]
        comms = []
        for cid in dict.fromkeys(self.node_comm.get(s) for s in seeds):
            if cid is not None and self.communities[cid]["summary"]:
                comms.append(f"[community {cid}] {self.communities[cid]['summary']}")
        chunk_ids = list(dict.fromkeys(c for k in seeds[:3] for c in self.nodes[k]["chunks"][:1]))
        # structured sub-graph actually given to the LLM (for the demo UI / traceability)
        sub_edges = [{"from": s, "to": t, "label": r} for _, s, t, r, _ in scored[:max_edges]]
        sub_keys = list(dict.fromkeys(list(seeds) + [e[k] for e in sub_edges for k in ("from", "to")]))
        sub_nodes = [{"id": k, "label": self.nodes[k]["name"], "seed": k in seeds, "hop": dist.get(k, 0),
                      "group": self.node_comm.get(k, -1),
                      "title": (self.nodes[k]["descriptions"] or [""])[0]} for k in sub_keys]
        return {"seeds": [self.nodes[k]["name"] for k in seeds], "entities": ent_lines,
                "relations": rel_lines, "communities": comms[:3],
                "chunks": [(cid, self.chunks.get(cid, "")) for cid in chunk_ids[:3]],
                "subgraph": {"nodes": sub_nodes, "edges": sub_edges}}

    @staticmethod
    def format_context(ctx: dict) -> str:
        parts = ["## Linked entities", *ctx["entities"], "", "## Relations (knowledge graph)", *ctx["relations"]]
        if ctx["communities"]:
            parts += ["", "## Community summaries", *ctx["communities"]]
        if ctx["chunks"]:
            parts += ["", "## Source passages"] + [f"[{cid}] {txt}" for cid, txt in ctx["chunks"]]
        return "\n".join(parts)

    # ------------------------------------------------------------- persistence
    def save(self, path=config.GRAPH_PATH):
        data = {"nodes": self.nodes, "chunks": self.chunks,
                "edges": [{"source": s, "target": t, "relation": r, **ed} for (s, t, r), ed in self.edges.items()],
                "communities": {str(k): v for k, v in self.communities.items()}}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path=config.GRAPH_PATH):
        if not path.exists():
            raise SystemExit(f"{path} not found. Run: python scripts/build_graph.py")
        d = json.loads(path.read_text(encoding="utf-8"))
        g = cls()
        g.nodes, g.chunks = d["nodes"], d["chunks"]
        for e in d["edges"]:
            g.edges[(e["source"], e["target"], e["relation"])] = {
                "descriptions": e["descriptions"], "weight": e["weight"], "chunks": e["chunks"]}
        g.communities = {int(k): v for k, v in d["communities"].items()}
        g.node_comm = {m: cid for cid, c in g.communities.items() for m in c["members"]}
        return g

    def stats(self) -> str:
        return (f"{len(self.nodes)} entities, {len(self.edges)} relations, "
                f"{len(self.communities)} communities, {len(self.chunks)} chunks")

    def export_html(self, path, max_nodes=150):
        """Interactive visualisation of the whole graph (vis-network from CDN)."""
        path.write_text(self.to_html(max_nodes), encoding="utf-8")

    def to_html(self, max_nodes=150, height="100vh") -> str:
        deg = defaultdict(int)
        for s, t, _ in self.edges:
            deg[s] += 1
            deg[t] += 1
        keep = set(sorted(self.nodes, key=lambda k: -deg[k])[:max_nodes])
        nodes = [{"id": k, "label": self.nodes[k]["name"], "group": self.node_comm.get(k, -1),
                  "value": deg[k] + 1, "title": (self.nodes[k]["descriptions"] or [""])[0]} for k in keep]
        edges = [{"from": s, "to": t, "label": r, "arrows": "to"} for (s, t, r) in self.edges if s in keep and t in keep]
        return graph_html(nodes, edges, height=height, title="DECODE knowledge graph")


def _js(x) -> str:
    """JSON safe to inline in a <script> block (labels come from LLM output)."""
    return json.dumps(x).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def graph_html(nodes: list[dict], edges: list[dict], height="100vh", title="DECODE") -> str:
    """Self-contained vis-network page. Seed nodes (if flagged) are drawn larger with a thick border."""
    nodes = [dict(n) for n in nodes]
    for n in nodes:
        if n.pop("seed", False):
            n.update({"borderWidth": 4, "size": 26, "font": {"size": 18, "bold": True}})
        n.pop("hop", None)
    edges = [{**e, "arrows": "to"} for e in edges]
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{title}</title>
<script src="https://cdn.jsdelivr.net/npm/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
<style>body{{margin:0;font-family:sans-serif}}#g{{width:100%;height:{height}}}</style></head>
<body><div id="g"></div><script>
const net = new vis.Network(document.getElementById('g'),
 {{nodes:new vis.DataSet({_js(nodes)}),edges:new vis.DataSet({_js(edges)})}},
 {{nodes:{{shape:'dot',size:14,font:{{size:14}}}},edges:{{font:{{size:10,align:'middle'}},color:{{opacity:0.6}},smooth:{{type:'continuous'}}}},
  physics:{{solver:'forceAtlas2Based',stabilization:{{iterations:200}}}}}});
// freeze the layout once it is stable so the graph stays readable (and fits the frame)
net.once('stabilizationIterationsDone', () => {{ net.setOptions({{physics: false}}); net.fit(); }});
</script></body></html>"""
