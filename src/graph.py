"""
Phase 3: Analysis.
Build dynasty graph, count dynasties, measure generational depth.
Bioguide/NLP supplementation for older generations can be added later.
"""

from pathlib import Path

import networkx as nx
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"


def build_dynasty_graph(
    members_df: pd.DataFrame,
    relations_df: pd.DataFrame,
    congress_qids: set | None = None,
) -> nx.Graph:
    """
    Build a graph where nodes are people (Congress members + relatives) and edges
    are family relations. Only include relatives who have political office for dynasty definition.
    """
    if congress_qids is None:
        congress_qids = set(members_df["qid"].dropna().astype(str))

    dynastic_rels = relations_df[relations_df["relative_has_office"] == True]

    G = nx.Graph()
    for _, row in members_df.iterrows():
        qid = str(row.get("qid", ""))
        if pd.isna(qid) or not qid.startswith("Q"):
            continue
        G.add_node(qid, name=row.get("name", ""), chamber=row.get("chamber", ""), in_119th=True)

    for _, row in dynastic_rels.iterrows():
        m, r = str(row["member_qid"]), str(row["relative_qid"])
        if not m.startswith("Q") or not r.startswith("Q"):
            continue
        G.add_edge(m, r, relation_type=row["relation_type"])
        if r not in G.nodes:
            G.add_node(r, name="", chamber="", in_119th=False)

    for _, row in dynastic_rels.iterrows():
        r = str(row["relative_qid"])
        if r in G.nodes and G.nodes[r].get("name") == "":
            G.nodes[r]["in_119th"] = r in congress_qids

    return G


def get_dynasty_components(G: nx.Graph, min_size: int = 2) -> list[set]:
    """
    Get connected components with at least min_size nodes (dynasty clusters).
    Optional: filter to components with at least one 119th Congress member.
    """
    components = list(nx.connected_components(G))
    return [c for c in components if len(c) >= min_size]


def count_dynasties(G: nx.Graph, require_119th: bool = True) -> int:
    """
    Count dynasty clusters (connected components with >= 2 members).
    If require_119th, only count components containing at least one 119th Congress member.
    """
    components = get_dynasty_components(G, min_size=2)
    if not require_119th:
        return len(components)
    count = 0
    for c in components:
        if any(G.nodes[n].get("in_119th") for n in c):
            count += 1
    return count


def compute_generational_depth(G: nx.Graph, start_qid: str) -> int:
    """
    Compute max path length from start_qid in the dynasty graph.
    Represents political lineage depth (e.g., grandparent -> parent -> member = 2).
    """
    if start_qid not in G:
        return 0
    try:
        lengths = nx.single_source_shortest_path_length(G, start_qid)
        return max(lengths.values()) if lengths else 0
    except (nx.NetworkXError, nx.NodeNotFound):
        return 0


def compute_all_depths(G: nx.Graph, congress_qids: list[str]) -> pd.DataFrame:
    """Compute generational depth for each 119th Congress member."""
    rows = []
    for qid in congress_qids:
        if qid not in G:
            rows.append({"qid": qid, "depth": 0})
            continue
        d = compute_generational_depth(G, qid)
        rows.append({"qid": qid, "depth": d})
    return pd.DataFrame(rows)


def run_analysis(
    members_df: pd.DataFrame,
    relations_df: pd.DataFrame,
) -> tuple[nx.Graph, pd.DataFrame, dict]:
    """
    Run full analysis. Returns (graph, depth_df, summary_dict).
    """
    G = build_dynasty_graph(members_df, relations_df)
    congress_qids = members_df["qid"].dropna().astype(str).tolist()
    depth_df = compute_all_depths(G, congress_qids)
    depth_df = depth_df.merge(
        members_df[["qid", "name", "chamber"]],
        on="qid",
        how="left",
    )
    n_dynasties = count_dynasties(G, require_119th=True)
    components = get_dynasty_components(G, min_size=2)
    summary = {
        "n_members": len(members_df),
        "n_dynasties": n_dynasties,
        "n_components": len(components),
        "mean_depth": depth_df["depth"].mean(),
        "max_depth": depth_df["depth"].max(),
    }
    return G, depth_df, summary


def save_analysis_results(G: nx.Graph, depth_df: pd.DataFrame, summary: dict) -> None:
    """Save graph, depth table, and summary to processed data folder."""
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    depth_df.to_csv(DATA_PROCESSED / "generational_depth.csv", index=False)
    with open(DATA_PROCESSED / "summary.json", "w") as f:
        import json
        json.dump(summary, f, indent=2)

    # Export graph as node/edge lists for visualization
    nodes = [
        {"qid": n, "name": G.nodes[n].get("name", ""), "in_119th": G.nodes[n].get("in_119th", False)}
        for n in G.nodes
    ]
    edges = [
        {"source": u, "target": v, "relation_type": G.edges[u, v].get("relation_type", "")}
        for u, v in G.edges
    ]
    pd.DataFrame(nodes).to_csv(DATA_PROCESSED / "graph_nodes.csv", index=False)
    pd.DataFrame(edges).to_csv(DATA_PROCESSED / "graph_edges.csv", index=False)


if __name__ == "__main__":
    from ingest import load_congress_members
    from relations import load_relations

    members = load_congress_members()
    rels = load_relations()
    G, depth_df, summary = run_analysis(members, rels)
    save_analysis_results(G, depth_df, summary)
    print("Summary:", summary)
