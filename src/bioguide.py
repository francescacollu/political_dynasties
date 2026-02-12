"""
Bioguide supplement for older generations.
Fetches bioguide.congress.gov pages for additional family/lineage data
when Wikidata is incomplete. NLP parsing can be added for structured extraction.
"""

import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = PROJECT_ROOT / "data" / "raw"
BIOGUIDE_BASE = "https://bioguide.congress.gov/search/bio/"


def get_bioguide_id_from_wikidata(qid: str) -> str | None:
    """Resolve Wikidata Q-ID to Bioguide ID via Wikidata API (P1157)."""
    import requests
    url = "https://www.wikidata.org/w/api.php"
    params = {
        "action": "wbgetentities",
        "ids": qid,
        "format": "json",
        "props": "claims",
    }
    r = requests.get(url, params=params, headers={"User-Agent": "PoliticalDynasties/1.0"})
    r.raise_for_status()
    claims = r.json().get("entities", {}).get(qid, {}).get("claims", {})
    p1157 = claims.get("P1157", [])
    if p1157:
        return p1157[0].get("mainsnak", {}).get("datavalue", {}).get("value")
    return None


def fetch_bioguide_page(bioguide_id: str) -> str | None:
    """Fetch HTML content for a Bioguide member page."""
    url = f"https://bioguide.congress.gov/search/bio/{bioguide_id}"
    r = requests.get(url, headers={"User-Agent": "PoliticalDynasties/1.0"})
    if r.status_code != 200:
        return None
    return r.text


def extract_family_from_bioguide(html: str) -> list[str]:
    """
    Extract family member names from Bioguide biographical text.
    Placeholder: looks for common patterns (father of, son of, etc.).
    NLP can be added for structured extraction.
    """
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(separator=" ", strip=True)
    names = []
    patterns = [
        r"(?:father|mother)\s+of\s+([A-Z][a-z]+(?:\s+[A-Z]\.?\s+)?[A-Z][a-z]+)",
        r"(?:son|daughter)\s+of\s+([A-Z][a-z]+(?:\s+[A-Z]\.?\s+)?[A-Z][a-z]+)",
        r"(?:brother|sister)\s+of\s+([A-Z][a-z]+(?:\s+[A-Z]\.?\s+)?[A-Z][a-z]+)",
        r"married\s+(?:to\s+)?([A-Z][a-z]+(?:\s+[A-Z]\.?\s+)?[A-Z][a-z]+)",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            names.append(m.group(1).strip())
    return list(set(names))
