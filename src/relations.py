"""
Phase 2: Family and Office Extraction.
Extract family relations from Wikidata and check relatives for political office (state/federal).
"""

import json
import time
from pathlib import Path

import pandas as pd
import requests

# Wikidata family relation properties
P_CHILD = "P40"
P_FATHER = "P22"
P_MOTHER = "P25"
P_SIBLING = "P3373"
P_SPOUSE = "P26"

FAMILY_PROPERTIES = [P_CHILD, P_FATHER, P_MOTHER, P_SIBLING, P_SPOUSE]
RELATION_NAMES = {
    P_CHILD: "child",
    P_FATHER: "father",
    P_MOTHER: "mother",
    P_SIBLING: "sibling",
    P_SPOUSE: "spouse",
}

# Political office position Q-IDs (federal and state)
US_REPRESENTATIVE = "Q13218630"
US_SENATOR = "Q4416090"
STATE_LEGISLATOR = "Q3309367"
STATE_SENATOR = "Q7603534"
GOVERNOR = "Q1323191"
LIEUTENANT_GOVERNOR = "Q25403379"

US_POLITICAL_OFFICES = {
    US_REPRESENTATIVE,
    US_SENATOR,
    STATE_LEGISLATOR,
    STATE_SENATOR,
    GOVERNOR,
    LIEUTENANT_GOVERNOR,
}

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"


def _get_entity(qid: str) -> dict | None:
    """Fetch a single Wikidata entity by Q-ID."""
    params = {
        "action": "wbgetentities",
        "ids": qid,
        "format": "json",
        "props": "claims",
    }
    r = requests.get(WIKIDATA_API, params=params, headers={"User-Agent": "PoliticalDynasties/1.0"})
    r.raise_for_status()
    data = r.json()
    return data.get("entities", {}).get(qid)


def get_family_relations(qid: str) -> list[tuple[str, str]]:
    """
    Extract family relations for a person. Returns list of (relation_type, relative_qid).
    """
    entity = _get_entity(qid)
    if not entity:
        return []

    claims = entity.get("claims", {})
    relations = []
    for prop in FAMILY_PROPERTIES:
        if prop not in claims:
            continue
        for stmt in claims[prop]:
            mainsnak = stmt.get("mainsnak", {})
            if mainsnak.get("snaktype") != "value":
                continue
            val = mainsnak.get("datavalue", {}).get("value", {})
            if isinstance(val, dict) and "id" in val:
                relations.append((RELATION_NAMES[prop], val["id"]))
    return relations


def has_political_office(qid: str) -> bool:
    """
    Check if a person has held US federal or state political office (P39).
    """
    entity = _get_entity(qid)
    if not entity:
        return False

    claims = entity.get("claims", {}).get("P39", [])
    for stmt in claims:
        mainsnak = stmt.get("mainsnak", {})
        if mainsnak.get("snaktype") != "value":
            continue
        val = mainsnak.get("datavalue", {}).get("value")
        if isinstance(val, dict) and "id" in val:
            if val["id"] in US_POLITICAL_OFFICES:
                return True
    return False


def extract_all_relations(members_df: pd.DataFrame, rate_limit: float = 0.5) -> pd.DataFrame:
    """
    For each Congress member, extract family relations and flag relatives with political office.
    Returns DataFrame: member_qid, relation_type, relative_qid, relative_has_office.
    """
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    qids = members_df["qid"].dropna().unique().tolist()

    rows = []
    seen = set()
    for i, qid in enumerate(qids):
        time.sleep(rate_limit)
        relations = get_family_relations(qid)
        for rel_type, rel_qid in relations:
            key = (qid, rel_type, rel_qid)
            if key in seen:
                continue
            seen.add(key)
            time.sleep(rate_limit * 0.5)
            has_office = has_political_office(rel_qid)
            rows.append({
                "member_qid": qid,
                "relation_type": rel_type,
                "relative_qid": rel_qid,
                "relative_has_office": has_office,
            })
        if (i + 1) % 50 == 0:
            print(f"Processed {i + 1}/{len(qids)} members")

    df = pd.DataFrame(rows)
    df.to_csv(DATA_PROCESSED / "family_relations.csv", index=False)
    return df


def load_relations() -> pd.DataFrame:
    """Load family relations from processed data."""
    path = DATA_PROCESSED / "family_relations.csv"
    if not path.exists():
        raise FileNotFoundError("Run extract_all_relations first")
    return pd.read_csv(path)


if __name__ == "__main__":
    from ingest import load_congress_members

    members = load_congress_members()
    rels = extract_all_relations(members)
    print(f"Extracted {len(rels)} relations")
    print(rels[rels["relative_has_office"]].head(20))
