"""Part 6 — GraphRAG: answer by walking the knowledge graph, not by ranking chunks.

    seeds     entities/symbols named in the question  +  pages BM25 likes best
    expand    breadth-first walk up to `hops`, skipping structural edges and hub nodes
    textualize  typed facts  "head -[REL]-> tail  (source; evidence)"  + best chunk per reached page

Global/community summaries (Edge et al., 2024) are a stretch goal; this is the *local* variant.

    python -m kb.graph_rag "Can I use the 3D view together with map mode?"
    python -m kb.graph_rag --related "map mode"
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from functools import lru_cache

from . import llm
from .flat_rag import generate
from .graph_build import canon, load
from .retriever import get_retriever, tokenize

SKIP_RELATIONS = {"IN_SECTION", "NEXT", "MEMBER_OF"}   # structural: they connect everything to everything
HUB_DEGREE = 40                                        # do not expand *through* nodes busier than this
MAX_FACTS = 40
MAX_PAGES = 6


@lru_cache(maxsize=1)
def graph():
    return load()


def _label(g, n: str) -> str:
    return g.nodes[n].get("label", n)


# --------------------------------------------------------------------------- seeds
def seeds(question: str, g=None, k_pages: int = 3) -> list[str]:
    """Return seed node ids for the question, most specific first, no duplicates:
      1. every Symbol / Entity node whose canonical label occurs in the question
         (match whole words; for single-word labels require length >= 4 to avoid noise),
      2. the pages of the top-`k_pages` BM25 chunks for the question ("page:<slug>").
    """
    g = g or graph()
    text = canon(question)
    named = []
    for node, data in g.nodes(data=True):
        if not node.startswith(("sym:", "ent:")):
            continue
        label = canon(data.get("label", ""))
        if not label or (" " not in label and len(label) < 4):
            continue
        # whole words only; "load" must not match inside "chart.load"
        if re.search(rf"(?<![\w.]){re.escape(label)}(?!\w|\.\w)", text):
            named.append((label, node))
    named.sort(key=lambda item: -len(item[0]))                 # "map mode" before "mode"
    pages = [f"page:{c['slug']}" for c in get_retriever().search(question, k_pages)]
    return list(dict.fromkeys([node for _, node in named] + [p for p in pages if p in g]))


# --------------------------------------------------------------------------- expand
def expand(g, start: list[str], hops: int = 2) -> tuple[set[str], list[tuple]]:
    """Breadth-first walk from the seeds over edges in BOTH directions (g.out_edges and
    g.in_edges), up to `hops` steps. Ignore edges whose relation is in SKIP_RELATIONS.
    A node with total degree > HUB_DEGREE may be reached but is not expanded further
    (seeds are always expanded). Returns (visited nodes, list of traversed edges as
    (u, v, data) tuples, each edge once)."""
    seeded = dict.fromkeys(n for n in start if n in g)
    visited, frontier = set(seeded), list(seeded)
    used: set[tuple] = set()
    edges: list[tuple] = []
    for _ in range(hops):
        reached = []
        for node in frontier:
            if node not in seeded and g.degree(node) > HUB_DEGREE:
                continue                                       # a hub is visited, not walked through
            for u, v, key, data in [*g.out_edges(node, keys=True, data=True),
                                    *g.in_edges(node, keys=True, data=True)]:
                if data.get("relation") in SKIP_RELATIONS or (u, v, key) in used:
                    continue
                used.add((u, v, key))
                edges.append((u, v, data))
                other = v if u == node else u
                if other not in visited:
                    visited.add(other)
                    reached.append(other)
        frontier = reached
    return visited, edges


# --------------------------------------------------------------------------- textualize
def _edge_score(d: dict, question_tokens: set[str], g, u, v) -> float:
    """Prefer semantic (llm) edges and edges whose endpoints share words with the question."""
    words = set(tokenize(_label(g, u) + " " + _label(g, v)))
    return {"llm": 3.0, "derived": 1.0}.get(d.get("layer"), 0.5) + len(words & question_tokens)


def textualize(g, question: str, nodes: set[str], edges: list[tuple]) -> tuple[str, list[str]]:
    """Turn the subgraph into LLM context. Returns (context text, page slugs used).

    * Facts: keep llm-layer and RELATED/LINKS_TO/MENTIONS edges, rank them with _edge_score,
      keep the top MAX_FACTS, one line each:
          Chart.layout -[REQUIRES]-> chart.load   [graph-nexus-api-chart-layout] "evidence..."
      (llm edges carry an evidence quote; other edges just the source slug).
    * Passages: for the reached pages (page:<slug> nodes), rank them by how many kept facts
      cite them, keep MAX_PAGES, and add the best BM25 chunk *from that page* for the question.
      Format passages as "[slug] text" so generate() can cite them.
    """
    question_tokens = set(tokenize(question))
    semantic = [(u, v, d) for u, v, d in edges
                if d.get("layer") == "llm" or d.get("relation") in ("RELATED", "LINKS_TO", "MENTIONS")]
    # stable sort: among equal scores, edges closer to the seeds (reached first) stay first
    semantic.sort(key=lambda e: -_edge_score(e[2], question_tokens, g, e[0], e[1]))

    facts: list[str] = []
    seen: set = set()
    cited: Counter = Counter()
    for u, v, d in semantic:
        relation, source = d["relation"], d.get("source", "")
        key = (relation, frozenset((u, v))) if relation == "RELATED" else (u, relation, v, source)
        if key in seen:
            continue
        seen.add(key)
        line = f"{_label(g, u)} -[{relation}]-> {_label(g, v)}"
        if f"page:{source}" in g:                              # "derived"/"api" are not citable pages
            line += f"   [{source}]"
            cited[source] += 1
        if d.get("evidence"):
            line += ' "' + " ".join(d["evidence"].split()) + '"'
        facts.append(line)
        if len(facts) == MAX_FACTS:
            break

    parts = ["Knowledge graph facts:\n" + "\n".join(facts)] if facts else []
    best: dict[str, tuple[float, str]] = {}                    # reached page -> (BM25 score, best chunk)
    if any(n.startswith("page:") for n in nodes):
        retriever = get_retriever()
        for chunk, score in zip(retriever.chunks, retriever.bm25.scores(tokenize(question))):
            slug = chunk["slug"]
            if f"page:{slug}" in nodes and (slug not in best or score > best[slug][0]):
                best[slug] = (score, chunk["text"])
    pages = sorted(best, key=lambda s: (-cited[s], -best[s][0], s))[:MAX_PAGES]
    if pages:
        parts.append("Passages:\n\n" + "\n\n".join(f"[{s}] {best[s][1]}" for s in pages))
    return "\n\n".join(parts), pages


# --------------------------------------------------------------------------- answer
def answer(question: str, hops: int = 2, hybrid: bool = False) -> dict:
    """GraphRAG answer. hybrid=True also appends the flat-RAG top-4 chunks (graph + text)."""
    g = graph()
    start = seeds(question, g)
    nodes, edges = expand(g, start, hops)
    context, pages = textualize(g, question, nodes, edges)
    if hybrid:
        extra = [c for c in get_retriever().search(question, 4) if c["slug"] not in pages]
        context += "\n\n" + "\n\n".join(f"[{c['slug']}] {c['text']}" for c in extra)
        pages += list(dict.fromkeys(c["slug"] for c in extra))
    return {"answer": generate(question, context), "pages": pages, "seeds": start[:10],
            "subgraph": {"nodes": len(nodes), "edges": len(edges)},
            "context_tokens": llm.approx_tokens(context)}


def related(entity: str, g=None) -> list[str]:
    """Every semantic (llm-layer) edge touching an entity, for exploration in class."""
    g = g or graph()
    key = canon(entity)
    nodes = [n for n, d in g.nodes(data=True) if canon(d.get("label", "")) == key]
    out = []
    for n in nodes:
        for u, v, d in list(g.out_edges(n, data=True)) + list(g.in_edges(n, data=True)):
            if d.get("layer") == "llm":
                out.append(f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}  [{d['source']}]")
    return sorted(set(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*")
    ap.add_argument("--related")
    ap.add_argument("--hybrid", action="store_true")
    args = ap.parse_args()
    if args.related:
        print("\n".join(related(args.related)) or "(no semantic edges: did you build with the LLM layer?)")
    else:
        q = " ".join(args.question) or "Can I use the 3D view together with map mode?"
        out = answer(q, hybrid=args.hybrid)
        print(out["answer"], "\n\npages:", ", ".join(out["pages"]))
        print("seeds:", out["seeds"], "| subgraph:", out["subgraph"])
