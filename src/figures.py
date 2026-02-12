"""
Phase 4: Figures and Visualizations.
Plotly first, fallback to Seaborn/Matplotlib.
"""

from pathlib import Path

import networkx as nx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
FIGURES_DIR = PROJECT_ROOT / "figures"


def _layout_positions(G: nx.Graph) -> dict:
    """Compute node positions for network layout."""
    try:
        pos = nx.spring_layout(G, k=1.5, iterations=50, seed=42)
    except Exception:
        pos = nx.random_layout(G, seed=42)
    return pos


def plot_dynasty_network(G: nx.Graph, output_path: Path | None = None) -> go.Figure:
    """
    Plot dynasty network using Plotly. Nodes = people, edges = family relations.
    """
    if G.number_of_nodes() == 0:
        fig = go.Figure()
        fig.add_annotation(text="No dynasty data to display", x=0.5, y=0.5, showarrow=False)
        return fig

    pos = _layout_positions(G)
    node_x = [pos[n][0] for n in G.nodes]
    node_y = [pos[n][1] for n in G.nodes]
    node_names = [G.nodes[n].get("name") or n for n in G.nodes]
    in_119th = [G.nodes[n].get("in_119th", False) for n in G.nodes]

    edge_x, edge_y = [], []
    for u, v in G.edges():
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])

    edge_trace = go.Scatter(
        x=edge_x, y=edge_y,
        line=dict(width=0.5, color="#888"),
        hoverinfo="none",
        mode="lines",
    )

    node_trace = go.Scatter(
        x=node_x, y=node_y,
        mode="markers+text",
        hoverinfo="text",
        text=[n if len(str(n)) < 15 else n[:12] + "..." for n in node_names],
        textposition="top center",
        textfont=dict(size=8),
        marker=dict(
            size=[12 if b else 8 for b in in_119th],
            color=["#1f77b4" if b else "#ff7f0e" for b in in_119th],
            line=dict(width=1, color="white"),
        ),
        customdata=list(zip(node_names, in_119th)),
        hovertemplate="%{customdata[0]}<br>119th Congress: %{customdata[1]}<extra></extra>",
    )

    fig = go.Figure(data=[edge_trace, node_trace])
    fig.update_layout(
        title="Political Dynasties in the 119th US Congress",
        showlegend=False,
        hovermode="closest",
        margin=dict(b=20, l=20, r=20, t=40),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        plot_bgcolor="white",
    )
    if output_path:
        FIGURES_DIR.mkdir(parents=True, exist_ok=True)
        fig.write_html(str(output_path))
    return fig


def plot_depth_histogram(depth_df: pd.DataFrame, output_path: Path | None = None) -> go.Figure:
    """Plot histogram of generational depth."""
    fig = px.histogram(
        depth_df, x="depth", nbins=min(15, depth_df["depth"].max() + 1),
        title="Distribution of Generational Depth Among 119th Congress Members",
        labels={"depth": "Generational depth", "count": "Count"},
    )
    fig.update_layout(bargap=0.2)
    if output_path:
        FIGURES_DIR.mkdir(parents=True, exist_ok=True)
        fig.write_html(str(output_path))
    return fig


def plot_dynasty_size_bar(components: list[set], output_path: Path | None = None) -> go.Figure:
    """Bar chart of dynasty sizes (number of members per dynasty)."""
    sizes = [len(c) for c in components]
    if not sizes:
        fig = go.Figure()
        fig.add_annotation(text="No dynasties", x=0.5, y=0.5, showarrow=False)
        return fig
    size_counts = pd.Series(sizes).value_counts().sort_index()
    fig = px.bar(
        x=size_counts.index.astype(str),
        y=size_counts.values,
        title="Dynasty Size Distribution",
        labels={"x": "Members per dynasty", "y": "Number of dynasties"},
    )
    if output_path:
        FIGURES_DIR.mkdir(parents=True, exist_ok=True)
        fig.write_html(str(output_path))
    return fig


def generate_all_figures(
    nodes_path: Path | None = None,
    edges_path: Path | None = None,
    depth_path: Path | None = None,
) -> None:
    """
    Load processed data and generate all figures.
    """
    nodes_path = nodes_path or DATA_PROCESSED / "graph_nodes.csv"
    edges_path = edges_path or DATA_PROCESSED / "graph_edges.csv"
    depth_path = depth_path or DATA_PROCESSED / "generational_depth.csv"

    if not nodes_path.exists() or not edges_path.exists():
        raise FileNotFoundError("Run graph.run_analysis and save_analysis_results first")

    nodes_df = pd.read_csv(nodes_path)
    edges_df = pd.read_csv(edges_path)
    G = nx.Graph()
    for _, r in nodes_df.iterrows():
        G.add_node(r["qid"], name=r.get("name", ""), in_119th=r.get("in_119th", False))
    for _, r in edges_df.iterrows():
        G.add_edge(r["source"], r["target"], relation_type=r.get("relation_type", ""))

    depth_df = pd.read_csv(depth_path) if depth_path.exists() else pd.DataFrame(columns=["depth"])
    components = list(nx.connected_components(G))
    dynasty_components = [c for c in components if len(c) >= 2]

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    plot_dynasty_network(G, FIGURES_DIR / "dynasty_network.html")
    if not depth_df.empty:
        plot_depth_histogram(depth_df, FIGURES_DIR / "depth_histogram.html")
    plot_dynasty_size_bar(dynasty_components, FIGURES_DIR / "dynasty_sizes.html")


if __name__ == "__main__":
    generate_all_figures()
