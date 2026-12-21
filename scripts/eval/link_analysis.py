"""Evaluate PageRank and query-specific HITS on the frozen food article graph."""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

ROOT = Path(__file__).resolve().parents[2]
INPUTS = ROOT / "data/eval/link_analysis"
K = 5
DAMPING = 0.85
LINK_WEIGHT = 0.2
ROOT_SET_SIZE = 5
TOLERANCE = 1e-10
MAX_ITERATIONS = 1000
METHODS = ("BM25", "BM25 + PageRank", "BM25 + HITS authority")


def page_rank(adjacency):
    """Each row is the source page. Dangling pages distribute their mass uniformly."""
    size = len(adjacency)
    degree = adjacency.sum(axis=1, keepdims=True)
    transitions = np.divide(adjacency, degree, out=np.full(adjacency.shape, 1 / size), where=degree > 0)
    rank = np.full(size, 1 / size)
    for _ in range(MAX_ITERATIONS):
        updated = (1 - DAMPING) / size + DAMPING * (transitions.T @ rank)
        if np.abs(updated - rank).sum() < TOLERANCE:
            return updated
        rank = updated
    raise RuntimeError("PageRank did not converge")


def hits(adjacency):
    """Iterate L2-normalized authority and hub scores on the query's induced graph."""
    if not adjacency.any():
        return np.zeros(len(adjacency)), np.zeros(len(adjacency))
    hub = np.ones(len(adjacency)) / np.sqrt(len(adjacency))
    for _ in range(MAX_ITERATIONS):
        authority = adjacency.T @ hub
        authority /= np.linalg.norm(authority)
        updated = adjacency @ authority
        updated /= np.linalg.norm(updated)
        if np.linalg.norm(updated - hub) < TOLERANCE:
            return authority, updated
        hub = updated
    raise RuntimeError("HITS did not converge")


def minmax(values):
    span = np.ptp(values)
    return (values - values.min()) / span if span else np.zeros_like(values)


def ndcg(ranked, relevance):
    discounts = np.log2(np.arange(2, K + 2))
    ideal = np.sort(relevance)[::-1][:K]
    gains = 2.0 ** relevance[ranked[:K]] - 1
    return float((gains / discounts[:len(gains)]).sum() / ((2.0 ** ideal - 1) / discounts[:len(ideal)]).sum())


def evaluate(snapshot, queries):
    pages = snapshot["pages"]
    titles = [page["title"] for page in pages]
    index = {title: i for i, title in enumerate(titles)}
    if len(index) != len(pages) or len(pages) < K:
        raise ValueError(f"The corpus needs at least {K} distinct articles")

    adjacency = np.zeros((len(pages), len(pages)), dtype=bool)
    for source, page in enumerate(pages):
        for target in page["outgoing"]:
            if target != page["title"]:
                adjacency[source, index[target]] = True
    sources, targets = np.where(adjacency)
    if not len(sources):
        raise ValueError("The corpus contains no directed links")
    edges = pd.DataFrame({"source": [titles[i] for i in sources], "target": [titles[i] for i in targets]})
    rank = page_rank(adjacency)
    nodes = pd.DataFrame({
        "title": titles, "revision_url": [p["revision_url"] for p in pages],
        "incoming": adjacency.sum(axis=0), "outgoing": adjacency.sum(axis=1), "pagerank": rank,
    }).sort_values("pagerank", ascending=False, kind="stable")
    terms = [{word: count for word, count in p["term_counts"].items() if word not in ENGLISH_STOP_WORDS} for p in pages]
    bm25 = BM25Okapi([[word for word, count in document.items() for _ in range(count)] for document in terms])
    per_query, rankings, hits_rows = [], [], []
    seen = set()
    for case in queries:
        query = case["query"]
        if query in seen or not case["relevance"] or any(grade not in (1, 2) for grade in case["relevance"].values()):
            raise ValueError(f"Invalid or duplicate query judgments: {query}")
        seen.add(query)
        relevance = np.zeros(len(pages), dtype=int)
        for title, grade in case["relevance"].items():
            relevance[index[title]] = grade

        words = [w for w in re.findall(r"[^\W_]+", query.casefold()) if w not in ENGLISH_STOP_WORDS]
        candidates = np.asarray([i for i, document in enumerate(terms) if any(w in document for w in words)], dtype=int)
        if not len(candidates):
            raise ValueError(f"No lexical candidates for {query}")
        lexical = bm25.get_scores(words)[candidates]
        roots = candidates[np.argsort(-lexical, kind="stable")[:ROOT_SET_SIZE]]
        base = np.union1d(roots, np.flatnonzero(adjacency[roots].any(axis=0) | adjacency[:, roots].any(axis=1)))
        authorities, hubs = hits(adjacency[np.ix_(base, base)])
        authority = np.zeros(len(pages))
        authority[base] = authorities
        for i, a, h in zip(base, authorities, hubs):
            hits_rows.append({"query": query, "title": titles[i], "in_root_set": i in roots, "authority": a, "hub": h})

        normalized = (1 - LINK_WEIGHT) * minmax(lexical)
        scores = (lexical, normalized + LINK_WEIGHT * minmax(rank[candidates]),
                  normalized + LINK_WEIGHT * minmax(authority[candidates]))
        for method, score in zip(METHODS, scores):
            order = np.lexsort((candidates, -lexical, -score))[:K]
            ranked = candidates[order]
            per_query.append({
                "query": query, "method": method, "nDCG@5": ndcg(ranked, relevance),
                "lexical_candidates": len(candidates), "hits_base_size": len(base),
            })
            for position, j in enumerate(order, 1):
                i = candidates[j]
                rankings.append({
                    "query": query, "method": method, "rank": position, "title": titles[i],
                    "relevance": relevance[i], "score": score[j], "bm25": lexical[j],
                    "pagerank": rank[i], "hits_authority": authority[i], "revision_url": pages[i]["revision_url"],
                })
    by_query = pd.DataFrame(per_query)
    summary = by_query.groupby("method", sort=False)["nDCG@5"].agg(["mean", "size"])
    summary = summary.rename(columns={"mean": "mean_nDCG@5", "size": "queries"}).reset_index()
    return {"nodes": nodes, "edges": edges, "hits": pd.DataFrame(hits_rows), "rankings": pd.DataFrame(rankings),
            "per_query": by_query, "summary": summary}


def plot_results(tables, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    nodes = tables["nodes"].head(8).iloc[::-1]
    metrics = tables["summary"].iloc[::-1]
    fig, axes = plt.subplots(ncols=2, figsize=(12, 4.4), layout="constrained")
    rank_bars = axes[0].barh(nodes["title"], nodes["pagerank"], color="#087e78")
    axes[0].bar_label(rank_bars, fmt="%.3f", padding=4)
    axes[0].set_xlim(0, nodes["pagerank"].max() * 1.3)
    axes[0].set_title("Highest PageRank scores", loc="left")
    axes[0].set_xlabel("PageRank")
    metric_bars = axes[1].barh(metrics["method"], metrics["mean_nDCG@5"], color="#3b5b8e")
    axes[1].bar_label(metric_bars, fmt="%.3f", padding=4)
    axes[1].set_xlim(0, 1.12)
    axes[1].set_title("Retrieval on the article queries", loc="left")
    axes[1].set_xlabel("Mean nDCG@5")
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(path, dpi=170)
    plt.close(fig)


def plot_graph(tables, path):
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import FancyArrowPatch

    nodes = tables["nodes"].reset_index(drop=True)
    edges = tables["edges"]
    index = {title: i for i, title in enumerate(nodes["title"])}
    angles = np.pi / 2 - np.arange(len(nodes)) * (2 * np.pi / len(nodes))
    positions = np.column_stack((np.cos(angles), np.sin(angles)))
    sizes = 190 + 460 * nodes["pagerank"].to_numpy() / nodes["pagerank"].max()
    incoming, outgoing, neutral = "#23699a", "#b55528", "#a3b0be"
    node_color, focus_color = "#233c53", "#087e78"

    fig, (graph, labels) = plt.subplots(ncols=2, figsize=(13, 7.1), layout="constrained",
                                        gridspec_kw={"width_ratios": [1.15, 1]})
    fig.suptitle("Cambodian food article link graph", fontsize=20, fontweight="bold", x=0.02, ha="left")
    graph.set_title(f"{len(nodes)} articles and {len(edges)} directed hyperlinks", fontsize=12, loc="left")
    for edge in edges.itertuples(index=False):
        source, target = index[edge.source], index[edge.target]
        focused = source == 0 or target == 0
        color = outgoing if source == 0 else incoming if target == 0 else neutral
        graph.add_patch(FancyArrowPatch(
            positions[source], positions[target], connectionstyle="arc3,rad=0.075", arrowstyle="-|>",
            shrinkA=np.sqrt(sizes[source]) / 2 + 2, shrinkB=np.sqrt(sizes[target]) / 2 + 3,
            mutation_scale=10 if focused else 7, linewidth=1.15 if focused else 0.55,
            color=color, alpha=0.85 if focused else 0.4, zorder=2 if focused else 1,
        ))
    colors = [focus_color] + [node_color] * (len(nodes) - 1)
    graph.scatter(*positions.T, s=sizes, c=colors, edgecolors="white", linewidths=0.8, zorder=3)
    for number, (x, y) in enumerate(positions, 1):
        graph.text(x, y, str(number), ha="center", va="center", color="white", fontsize=7.4, zorder=4)
    graph.set(xlim=(-1.14, 1.14), ylim=(-1.21, 1.13), aspect="equal")
    graph.set_axis_off()
    graph.legend(handles=[Line2D([], [], color=color, label=label) for color, label in (
        (incoming, "Links into node 1"), (outgoing, "Links from node 1"), (neutral, "Other links"),
    )], frameon=False, ncols=3, loc="lower center", bbox_to_anchor=(0.5, -0.07), fontsize=8.5)

    labels.set_title("Article nodes", fontsize=12, loc="left")
    rows = (len(nodes) + 1) // 2
    for i, title in enumerate(nodes["title"]):
        column, row = divmod(i, rows)
        x, y = 0.012 + column * 0.50, 0.93 - row * 0.055
        labels.text(x, y, f"{i + 1:>2}", color=colors[i], family="monospace", fontsize=9, fontweight="bold")
        labels.text(x + 0.055, y, title, color="#253443", fontsize=9, fontweight="bold" if i == 0 else "normal")
    labels.text(0.012, 0.08, "Larger circles have higher PageRank.", fontsize=9, color="#526572")
    labels.set_axis_off()
    fig.savefig(path, dpi=165)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=INPUTS / "corpus.json")
    parser.add_argument("--queries", type=Path, default=INPUTS / "queries.json")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out must be a new directory")
    corpus, queries = args.corpus.read_bytes(), args.queries.read_bytes()
    snapshot = json.loads(corpus)
    topics = json.loads(queries)
    if not topics:
        parser.error("The queries file is empty")
    tables = evaluate(snapshot, topics)
    args.out.mkdir(parents=True)
    for name, table in tables.items():
        table.to_csv(args.out / f"{name}.csv", index=False)
    plot_results(tables, args.out / "link_analysis.png")
    plot_graph(tables, args.out / "directed_graph.png")
    run = {
        "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "corpus_sha256": hashlib.sha256(corpus).hexdigest(),
        "queries_sha256": hashlib.sha256(queries).hexdigest(),
        "evaluator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "crawl_collected_at": snapshot["collected_at"], "pages": len(tables["nodes"]),
        "edges": len(tables["edges"]), "queries": len(topics), "depth": K,
        "pagerank_damping": DAMPING, "hits_root_size": ROOT_SET_SIZE, "link_weight": LINK_WEIGHT,
        "judgment_method": "Curated topic judgments (2 direct, 1 supporting, 0 unlisted); not independently reviewed",
    }
    (args.out / "run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    print(tables["summary"].to_string(index=False))


if __name__ == "__main__":
    main()
