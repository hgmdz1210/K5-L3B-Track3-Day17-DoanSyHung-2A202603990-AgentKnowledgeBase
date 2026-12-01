"""Bonus — global summaries (Edge et al., 2024: GraphRAG "Global search").

Local GraphRAG (graph_rag.py) walks out from the entities a question names. Questions that ask for
a whole set ("which centrality measures…", "name five languages…") are better served by summaries
written in advance over communities of the graph:

  index   Louvain communities on the semantic graph (llm triples + MENTIONED_IN), one report per
          community written by the strong model from its facts            -> out/communities.json
  query   map:    the fast model rates every report for the question (0-100) and pulls out points
          reduce: the best points go to the shared generate() as context

    python -m kb.global_rag --build
    python -m kb.global_rag "Which centrality measures take link direction into account?"
"""
from __future__ import annotations

import argparse
import json
import re
from functools import lru_cache

import networkx as nx

from . import config, llm
from .crawl import load_pages
from .flat_rag import generate

COMMUNITIES = config.OUT / "communities.json"
MIN_FACTS = 3            # communities with fewer semantic facts get no report
MAX_COMMUNITY_FACTS = 100
MAX_POINTS = 20          # points passed to the reduce step

COMMUNITY_SYSTEM = """You write one report about a community of related facts from the Graph Nexus JavaScript SDK docs.
Use ONLY the facts provided. Structure:
# <short title naming the shared theme>
- 4 to 10 bullets that summarise what the facts say as a whole: lists of related items, options and their
  defaults, requirements, incompatibilities. Every bullet ends with its source slug(s), one per bracket,
  e.g. [graph-nexus-features-pdf-export][graph-nexus-about-security].
- If facts from different pages disagree, add a bullet starting "CONFLICT:" that cites both sides."""

MAP_SYSTEM = """You help answer a question from community reports about the Graph Nexus JavaScript SDK.
Read ONE report. Reply with one JSON object and nothing else:
{"score": <0-100, how useful this report is for answering the question; 0 if it is not relevant>,
 "points": ["<a statement from the report that helps answer the question, keeping its [slug] citations>", ...]}
Use only the report. At most 6 points. If the report is not relevant, reply {"score": 0, "points": []}."""


# --------------------------------------------------------------------------- index
def _community_graph(g) -> nx.Graph:
    """Undirected, weighted: semantic triples plus the entity -> page MENTIONED_IN links."""
    h = nx.Graph()
    for u, v, d in g.edges(data=True):
        if u != v and (d.get("layer") == "llm" or d.get("relation") == "MENTIONED_IN"):
            weight = h[u][v]["weight"] + 1 if h.has_edge(u, v) else 1
            h.add_edge(u, v, weight=weight)
    return h


def detect(g, min_facts: int = MIN_FACTS, seed: int = 0) -> list[dict]:
    """Louvain communities that hold at least `min_facts` llm triples, largest first. Each is
    {"id", "nodes", "pages" (slugs the facts come from), "facts": [(head, relation, tail, source, evidence)]}."""
    groups = nx.community.louvain_communities(_community_graph(g), weight="weight", seed=seed)
    out = []
    for members in groups:
        facts = [(g.nodes[u].get("label", u), d["relation"], g.nodes[v].get("label", v), d.get("source", ""),
                  " ".join(str(d.get("evidence", "")).split()))
                 for u, v, d in g.edges(data=True) if d.get("layer") == "llm" and u in members and v in members]
        if len(facts) >= min_facts:
            out.append({"nodes": sorted(members), "pages": sorted({f[3] for f in facts}), "facts": facts})
    out.sort(key=lambda c: (-len(c["facts"]), c["nodes"][0]))
    return [{"id": i, **c} for i, c in enumerate(out)]


def summarize(community: dict) -> str:
    lines = [f'{h} -[{r}]-> {t}   [{s}] "{e}"' for h, r, t, s, e in community["facts"][:MAX_COMMUNITY_FACTS]]
    prompt = (f"Pages: {', '.join(community['pages'])}\n\nFacts:\n" + "\n".join(lines) + "\n\nReport:")
    return llm.chat(prompt, system=COMMUNITY_SYSTEM, tier="strong", max_tokens=1500).strip()


def build() -> dict:
    from .compile_wiki import _save_index_cost
    from .graph_build import load

    g = load()
    llm.reset_usage()
    communities = detect(g)
    print(f"  {len(communities)} communities with >= {MIN_FACTS} facts; writing reports ...")
    reports = llm.pmap(summarize, communities)
    rows = []
    for c, text in zip(communities, reports):
        title = (re.search(r"^#\s+(.+)$", text, re.M) or [None, f"community {c['id']}"])[1].strip()
        rows.append({"id": c["id"], "title": title, "n_nodes": len(c["nodes"]), "n_facts": len(c["facts"]),
                     "pages": c["pages"], "summary": text})
    COMMUNITIES.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    u = llm.reset_usage()
    stats = {"communities": len(rows), "calls": u.calls, "input_tokens": u.input_tokens,
             "output_tokens": u.output_tokens, "llm_seconds": round(u.seconds, 1), "cost_usd": round(u.cost_usd(), 4)}
    _save_index_cost("global", stats)
    return stats


# --------------------------------------------------------------------------- query
@lru_cache(maxsize=1)
def _read_summaries() -> tuple:
    if not COMMUNITIES.exists():
        raise SystemExit("out/communities.json missing: run `python -m kb.global_rag --build` first")
    return tuple(json.loads(COMMUNITIES.read_text(encoding="utf-8")))


def load_summaries() -> list[dict]:
    return list(_read_summaries())


@lru_cache(maxsize=1)
def _known_pages() -> frozenset:
    return frozenset(p["slug"] for p in load_pages())


def map_community(question: str, community: dict) -> dict:
    """Map step on the fast tier. Always returns {"id", "score" (int 0-100), "points" (list of str)}."""
    prompt = f"Question: {question}\n\nReport:\n{community['summary']}\n\nJSON:"
    raw = llm.parse_json(llm.chat(prompt, system=MAP_SYSTEM, tier="fast", max_tokens=600), default={})
    raw = raw if isinstance(raw, dict) else {}
    try:
        score = max(0, min(100, int(float(raw.get("score")))))
    except (TypeError, ValueError):
        score = 0
    points = raw.get("points")
    if not isinstance(points, list) or score == 0:
        return {"id": community["id"], "score": 0, "points": []}
    return {"id": community["id"], "score": score,
            "points": [p.strip() for p in points if isinstance(p, str) and p.strip()]}


def answer(question: str) -> dict:
    communities = load_summaries()
    rated = llm.pmap(lambda c: map_community(question, c), communities)
    rated = sorted((r for r in rated if r["score"] > 0 and r["points"]), key=lambda r: -r["score"])  # stable
    kept, used = [], []
    for r in rated:
        for point in r["points"]:
            if len(kept) < MAX_POINTS:
                kept.append((r["id"], point))
                if r["id"] not in used:
                    used.append(r["id"])
    titles = {c["id"]: c["title"] for c in communities}
    context = "\n".join(f"[community {cid}: {titles[cid]}] {point}" for cid, point in kept)
    cited = [s for _, point in kept for s in re.findall(r"\[([a-z0-9][a-z0-9-]*)\]", point)]
    return {"answer": generate(question, context or "(no relevant community reports)"),
            "pages": [s for s in dict.fromkeys(cited) if s in _known_pages()],
            "communities_used": used, "context_tokens": llm.approx_tokens(context) if kept else 0}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*")
    ap.add_argument("--build", action="store_true", help="detect communities and write their reports")
    args = ap.parse_args()
    if args.build:
        print(json.dumps(build(), indent=2))
    else:
        out = answer(" ".join(args.question) or "Which centrality measures take link direction into account?")
        print(out["answer"], "\n\npages:", ", ".join(out["pages"]), "\ncommunities:", out["communities_used"])
