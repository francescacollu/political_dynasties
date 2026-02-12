"""
Phase 1: Data Ingestion.
Fetch 119th US Congress member list (House + Senate) and resolve to Wikidata entities.
"""

import json
import os
from pathlib import Path

import pandas as pd
import requests
from SPARQLWrapper import SPARQLWrapper, JSON
from bs4 import BeautifulSoup

# Wikidata Q-IDs
CONGRESS_119 = "Q113893555"
HOUSE_MEMBER = "Q13218630"
SENATE_MEMBER = "Q4416090"
WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"


def _sparql_query(query: str) -> list[dict]:
    """Execute SPARQL query against Wikidata and return bindings."""
    sparql = SPARQLWrapper(WIKIDATA_ENDPOINT)
    sparql.setQuery(query)
    sparql.setReturnFormat(JSON)
    result = sparql.queryAndConvert()
    return result.get("results", {}).get("bindings", [])


def fetch_house_members_sparql() -> pd.DataFrame:
    """Fetch House members for 119th Congress via SPARQL."""
    query = f"""
    SELECT ?person ?personLabel ?constituency ?party ?start ?end WHERE {{
      ?person p:P39 ?stmt.
      ?stmt ps:P39 wd:{HOUSE_MEMBER}; pq:P2937 wd:{CONGRESS_119}.
      ?person wdt:P31 wd:Q5.
      OPTIONAL {{ ?stmt pq:P768 ?constituency. }}
      OPTIONAL {{ ?stmt pq:P4100 ?party. }}
      OPTIONAL {{ ?stmt pq:P580 ?start. }}
      OPTIONAL {{ ?stmt pq:P582 ?end. }}
      FILTER NOT EXISTS {{ ?stmt pq:P582 [] }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}
    """
    rows = _sparql_query(query)
    records = []
    for r in rows:
        qid = r.get("person", {}).get("value", "").split("/")[-1]
        records.append({
            "qid": qid,
            "name": r.get("personLabel", {}).get("value", ""),
            "chamber": "House",
            "constituency": r.get("constituency", {}).get("value", "").split("/")[-1] if r.get("constituency") else None,
            "party_qid": r.get("party", {}).get("value", "").split("/")[-1] if r.get("party") else None,
            "start": r.get("start", {}).get("value", "") if r.get("start") else None,
            "end": r.get("end", {}).get("value", "") if r.get("end") else None,
        })
    return pd.DataFrame(records)


def fetch_senate_members_sparql() -> pd.DataFrame:
    """Fetch Senate members for 119th Congress via SPARQL."""
    query = f"""
    SELECT ?person ?personLabel ?constituency ?party ?start ?end WHERE {{
      ?person p:P39 ?stmt.
      ?stmt ps:P39 wd:{SENATE_MEMBER}; pq:P2937 wd:{CONGRESS_119}.
      ?person wdt:P31 wd:Q5.
      OPTIONAL {{ ?stmt pq:P768 ?constituency. }}
      OPTIONAL {{ ?stmt pq:P4100 ?party. }}
      OPTIONAL {{ ?stmt pq:P580 ?start. }}
      OPTIONAL {{ ?stmt pq:P582 ?end. }}
      FILTER NOT EXISTS {{ ?stmt pq:P582 [] }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}
    """
    rows = _sparql_query(query)
    records = []
    for r in rows:
        qid = r.get("person", {}).get("value", "").split("/")[-1]
        records.append({
            "qid": qid,
            "name": r.get("personLabel", {}).get("value", ""),
            "chamber": "Senate",
            "constituency": r.get("constituency", {}).get("value", "").split("/")[-1] if r.get("constituency") else None,
            "party_qid": r.get("party", {}).get("value", "").split("/")[-1] if r.get("party") else None,
            "start": r.get("start", {}).get("value", "") if r.get("start") else None,
            "end": r.get("end", {}).get("value", "") if r.get("end") else None,
        })
    return pd.DataFrame(records)


def fetch_congress_members_sparql() -> pd.DataFrame:
    """Fetch House and Senate members for 119th Congress via SPARQL."""
    house = fetch_house_members_sparql()
    senate = fetch_senate_members_sparql()
    df = pd.concat([house, senate], ignore_index=True)
    return df


def _is_person_article(href: str) -> bool:
    """Exclude File:, Category:, Template:, etc."""
    if not href or "/wiki/" not in href:
        return False
    slug = href.split("/wiki/")[-1]
    return not any(slug.startswith(p) for p in ("File:", "Category:", "Template:", "Wikipedia:", "Special:"))


def fetch_house_members_wikipedia() -> pd.DataFrame:
    """Fallback: scrape House members from Wikipedia list."""
    url = "https://en.wikipedia.org/wiki/List_of_current_United_States_representatives"
    r = requests.get(url, headers={"User-Agent": "PoliticalDynasties/1.0"})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "lxml")
    tables = soup.find_all("table", class_="wikitable")
    records = []
    seen = set()
    for t in tables:
        for row in t.find_all("tr")[1:]:
            cells = row.find_all(["td", "th"])
            if len(cells) < 3:
                continue
            for cell in cells[1:3]:
                for link in cell.find_all("a", href=True):
                    href = link.get("href", "")
                    if not _is_person_article(href):
                        continue
                    wiki_slug = href.split("/wiki/")[-1]
                    if wiki_slug in seen:
                        continue
                    name = link.get_text(strip=True)
                    if len(name) < 4 or name.isdigit():
                        continue
                    seen.add(wiki_slug)
                    records.append({
                        "name": name,
                        "chamber": "House",
                        "constituency": cells[0].get_text(strip=True) if cells else "",
                        "wiki_slug": wiki_slug,
                    })
                    break
    df = pd.DataFrame(records)
    if not df.empty:
        slugs = df["wiki_slug"].unique().tolist()
        mapping = _resolve_wikipedia_to_wikidata_batch(slugs)
        df["qid"] = df["wiki_slug"].map(mapping)
    return df


def _resolve_wikipedia_to_wikidata(wiki_slug: str) -> str | None:
    """Resolve single Wikipedia article to Wikidata Q-ID via API."""
    results = _resolve_wikipedia_to_wikidata_batch([wiki_slug])
    return results.get(wiki_slug)


def _resolve_wikipedia_to_wikidata_batch(slugs: list[str]) -> dict[str, str | None]:
    """Resolve Wikipedia articles to Wikidata Q-IDs in batches of 50."""
    import time
    url = "https://en.wikipedia.org/w/api.php"
    mapping = {s: None for s in slugs}
    for i in range(0, len(slugs), 50):
        batch = slugs[i : i + 50]
        titles = "|".join(s.replace(" ", "_") for s in batch)
        params = {
            "action": "query",
            "prop": "pageprops",
            "titles": titles,
            "ppprop": "wikibase_item",
            "format": "json",
        }
        r = requests.get(url, params=params, headers={"User-Agent": "PoliticalDynasties/1.0"})
        r.raise_for_status()
        data = r.json()
        pages = data.get("query", {}).get("pages", {})
        for pid, page in pages.items():
            if pid == "-1":
                continue
            title = page.get("title", "")
            qid = page.get("pageprops", {}).get("wikibase_item")
            key = title.replace(" ", "_")
            for s in batch:
                if s.replace(" ", "_") == key:
                    mapping[s] = qid
                    break
        time.sleep(0.3)
    return mapping


def fetch_senate_members_wikipedia() -> pd.DataFrame:
    """Fallback: scrape Senate members from Wikipedia list."""
    url = "https://en.wikipedia.org/wiki/List_of_current_United_States_senators"
    r = requests.get(url, headers={"User-Agent": "PoliticalDynasties/1.0"})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "lxml")
    tables = soup.find_all("table", class_="wikitable")
    records = []
    for t in tables:
        for row in t.find_all("tr")[1:]:
            cells = row.find_all(["td", "th"])
            if len(cells) < 3:
                continue
            link = cells[2].find("a") if len(cells) > 2 else None
            if not link:
                link = cells[1].find("a") if len(cells) > 1 else None
            if not link or "wiki" not in link.get("href", ""):
                continue
            name = link.get_text(strip=True)
            wiki_slug = link.get("href", "").split("/")[-1]
            state = cells[1].get_text(strip=True) if len(cells) > 1 else ""
            records.append({
                "name": name,
                "chamber": "Senate",
                "constituency": state,
                "wiki_slug": wiki_slug,
            })
    df = pd.DataFrame(records)
    if not df.empty:
        df["qid"] = df["wiki_slug"].apply(_resolve_wikipedia_to_wikidata)
    return df


def fetch_congress_members(use_sparql_first: bool = True) -> pd.DataFrame:
    """
    Fetch 119th Congress members. Tries SPARQL first; falls back to Wikipedia scraping.
    """
    DATA_RAW.mkdir(parents=True, exist_ok=True)
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)

    if use_sparql_first:
        df = fetch_congress_members_sparql()
        if len(df) >= 200:
            df.to_csv(DATA_RAW / "congress_119_sparql.csv", index=False)
            return df

    house = fetch_house_members_wikipedia()
    senate = fetch_senate_members_wikipedia()
    df = pd.concat([house, senate], ignore_index=True)
    df = df.dropna(subset=["qid"])
    df.to_csv(DATA_RAW / "congress_119_wikipedia.csv", index=False)
    return df


def load_congress_members() -> pd.DataFrame:
    """Load Congress members from cached raw data if available."""
    for fname in ["congress_119_sparql.csv", "congress_119_wikipedia.csv"]:
        path = DATA_RAW / fname
        if path.exists():
            return pd.read_csv(path)
    return fetch_congress_members()


if __name__ == "__main__":
    df = fetch_congress_members()
    print(f"Fetched {len(df)} members: {df['chamber'].value_counts().to_dict()}")
    print(df.head())
