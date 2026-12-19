"""Step 1 - build the knowledge graph from the raw corpus (GraphRAG-style indexing).

Usage:  python scripts/build_graph.py            # uses ANTHROPIC_API_KEY
        DECODE_MOCK=1 python scripts/build_graph.py   # offline test
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from decode import config  # noqa: E402
from decode.kg import KnowledgeGraph  # noqa: E402

if __name__ == "__main__":
    g = KnowledgeGraph().build()
    g.save()
    html = config.RESULTS_DIR / "knowledge_graph.html"
    html.parent.mkdir(exist_ok=True)
    g.export_html(html)
    # numbers used by the demo paper (report/paper.tex)
    (config.RESULTS_DIR / "graph_stats.tex").write_text(
        f"\\def\\nEntities{{{len(g.nodes)}}}\\def\\nRelations{{{len(g.edges)}}}"
        f"\\def\\nCommunities{{{len(g.communities)}}}\\def\\nChunks{{{len(g.chunks)}}}\n", encoding="utf-8")
    print(f"\nGraph saved to {config.GRAPH_PATH}: {g.stats()}")
    print(f"Interactive view: {html}")
    for cid, c in list(g.communities.items())[:8]:
        names = [g.nodes[m]["name"] for m in c["members"][:8]]
        print(f"  community {cid}: {', '.join(names)}{' ...' if len(c['members']) > 8 else ''}")
