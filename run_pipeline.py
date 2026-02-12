"""
Run the full political dynasties pipeline:
1. Ingest Congress members
2. Extract family relations and political office
3. Build graph, count dynasties, compute depth
4. Generate figures
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.figures import generate_all_figures
from src.graph import run_analysis, save_analysis_results
from src.ingest import fetch_congress_members, load_congress_members
from src.relations import extract_all_relations, load_relations


def main():
    print("Phase 1: Fetching Congress members...")
    try:
        members = load_congress_members()
    except FileNotFoundError:
        members = fetch_congress_members()
    print(f"  Loaded {len(members)} members")

    print("Phase 2: Extracting family relations...")
    try:
        relations = load_relations()
    except FileNotFoundError:
        relations = extract_all_relations(members)
    print(f"  {len(relations)} relations, {relations['relative_has_office'].sum()} with political office")

    print("Phase 3: Building dynasty graph and analysis...")
    G, depth_df, summary = run_analysis(members, relations)
    save_analysis_results(G, depth_df, summary)
    print(f"  Dynasties: {summary['n_dynasties']}, mean depth: {summary['mean_depth']:.2f}")

    print("Phase 4: Generating figures...")
    generate_all_figures()
    print("  Saved to figures/")


if __name__ == "__main__":
    main()
