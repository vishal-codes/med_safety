# app/services/dailymed.py
from typing import List, Dict, Optional
import re
import xml.etree.ElementTree as ET

# --- Allergen term expansion (synonyms) ---
ALLERGEN_SYNONYMS = {
    "lactose": ["lactose", "lactose monohydrate", "anhydrous lactose", "milk sugar", "milk", "whey"],
    "peanut": ["peanut", "peanut oil", "arachis oil", "groundnut oil"],
    "egg": ["egg", "eggs", "egg lecithin", "lecithin"],
    "soy": ["soy", "soya", "soybean", "soybean oil", "soya oil", "hydrogenated soybean oil", "soy lecithin", "lecithin"],
    "sulfite": ["sulfite", "sulphite", "metabisulfite", "bisulfite"],
}

def _expand_terms(terms):
    out = set()
    for t in (terms or []):
        t = (t or "").lower().strip()
        if not t: 
            continue
        out.add(t)
        for s in ALLERGEN_SYNONYMS.get(t, []):
            out.add(s)
    return list(out)


from app.config import DAILYMED_BASE
from .http import get_json, get_xml_text
from app.services.rxnorm import (
    label_bearing_rxcuis,
    related_products_by_strength,
    parse_strength_tokens,
    get_ndcs,
)

# ---------- regexes for parsing ----------
_INACTIVE_HDR = re.compile(r"\bINACTIVE\s+INGREDIENTS?\b", re.IGNORECASE)
_NEXT_HEADER = re.compile(r"\n[A-Z0-9 ()/\\-]{6,}\n")

_UNII_PAT = re.compile(r"\bUNII:\s*([A-Z0-9]{10})\b")

# ---------- DailyMed lookups ----------

def setids_for_rxcui(rxcui: str, limit: int = 8) -> List[str]:
    url = f"{DAILYMED_BASE}/spls.json"
    data = get_json(url, params={"rxcui": rxcui, "pagesize": limit, "page": 1})
    rows = (data or {}).get("data") or []
    seen, out = set(), []
    for row in rows:
        s = row.get("setid")
        if s and s not in seen:
            out.append(s); seen.add(s)
    return out

def setids_by_drug_name(drug_name: str, limit: int = 12) -> List[str]:
    url = f"{DAILYMED_BASE}/spls.json"
    data = get_json(url, params={
        "drug_name": drug_name,
        "name_type": "both",
        "pagesize": limit,
        "page": 1
    })
    rows = (data or {}).get("data") or []
    return [row.get("setid") for row in rows if row.get("setid")]

def setids_by_ndc(ndc: str, limit: int = 6) -> List[str]:
    """
    Query DailyMed by NDC (try hyphenated and digits-only).
    """
    url = f"{DAILYMED_BASE}/spls.json"
    seen, out = set(), []
    # 1) as-is
    data = get_json(url, params={"ndc": ndc, "pagesize": limit, "page": 1})
    rows = (data or {}).get("data") or []
    for r in rows:
        s = r.get("setid")
        if s and s not in seen:
            out.append(s); seen.add(s)
    # 2) digits-only
    digits = re.sub(r"\D", "", ndc or "")
    if digits and digits != ndc:
        data2 = get_json(url, params={"ndc": digits, "pagesize": limit, "page": 1})
        rows2 = (data2 or {}).get("data") or []
        for r in rows2:
            s = r.get("setid")
            if s and s not in seen:
                out.append(s); seen.add(s)
    return out

def simplify_drug_name(name: str) -> str:
    """
    Strip common strength/ratio noise from a brand name query, e.g.
    'Advair Diskus 250/50' -> 'Advair Diskus'
    """
    if not name:
        return ""
    s = re.sub(r"\b\d+(?:\.\d+)?\s*(mcg|mg|g|ml|%)?\b", " ", name, flags=re.IGNORECASE)
    s = s.replace("/", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s

def setids_for_any_rxcui(
    seed_rxcui: str,
    drug_name: Optional[str] = None,
    strength_tokens: Optional[List[str]] = None,
    limit_per: int = 8
) -> List[str]:
    """
    Ladder:
      1) /spls by seed RxCUI
      2) Product-level CUIs by strength tokens -> NDCs -> /spls by NDC
      3) Generic expansion to label-bearing CUIs -> /spls by rxcui
      4) Fallback /spls by simplified brand/generic name
    """
    all_setids: List[str] = []
    seen = set()

    def add_setids(sids: List[str]):
        nonlocal all_setids, seen
        for s in sids:
            if s and s not in seen:
                all_setids.append(s); seen.add(s)

    # 1) try seed rxcui
    add_setids(setids_for_rxcui(seed_rxcui, limit=limit_per))
    if all_setids:
        return all_setids

    # 2) strength-aware: SBD/SCD containing tokens -> NDCs -> labels
    tokens = strength_tokens or []
    if tokens:
        prods = related_products_by_strength(seed_rxcui, tokens)
        for p in prods[:6]:
            for ndc in get_ndcs(p["rxcui"])[:10]:
                add_setids(setids_by_ndc(ndc, limit=limit_per))
                if len(all_setids) >= limit_per:
                    return all_setids

    # 3) generic product expansion
    for r in label_bearing_rxcuis(seed_rxcui)[:6]:
        add_setids(setids_for_rxcui(r, limit=limit_per))
        if len(all_setids) >= limit_per:
            return all_setids

    # 4) name fallback (simplified)
    if drug_name:
        simple = simplify_drug_name(drug_name)
        add_setids(setids_by_drug_name(simple or drug_name, limit=limit_per))

    return all_setids

# ---------- get label text & parse excipients ----------

def label_text(setid: str) -> str:
    url = f"{DAILYMED_BASE}/spls/{setid}.xml"
    xml_str = get_xml_text(url)
    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError:
        return xml_str
    chunks = []
    for elem in root.iter():
        if elem.text and elem.text.strip():
            chunks.append(elem.text.strip())
    return "\n".join(chunks)

def choose_setid_for_terms(setids: list[str], prefer_terms: list[str]) -> Optional[str]:
    """
    Pick the SETID whose label text best matches the allergen terms (with synonyms).
    Falls back to the first SETID if no content matches are found.
    """
    if not setids:
        return None
    terms = _expand_terms(prefer_terms)
    best, best_score = None, -1
    for sid in setids[:20]:  # look at more candidates
        try:
            txt = label_text(sid).lower()
        except Exception:
            continue
        score = 0
        # count term hits in the whole label
        for t in terms:
            if t and t in txt:
                score += 3
        # small prior for DPI lactose cases
        if ("lactose" in terms) and any(k in txt for k in ["dry powder", "diskus", "handihaler", "capsule for inhalation"]):
            score += 2
        if score > best_score:
            best, best_score = sid, score
    return best or setids[0]


# def choose_setid_with_inactives(setids: List[str]) -> Optional[str]:
#     for sid in setids[:8]:
#         txt = label_text(sid)
#         if _INACTIVE_HDR.search(txt):
#             return sid
#     return setids[0] if setids else None

def excipients_from_label(text: str) -> List[Dict[str, Optional[str]]]:
    m = _INACTIVE_HDR.search(text)
    if not m:
        return []
    start = m.end()
    window = text[start:start + 8000]
    stop = _NEXT_HEADER.search(window)
    if stop:
        window = window[:stop.start()]
    tokens = re.split(r"[;,•\u2022]\s+|\n+\s*|\s{2,}", window)

    out, seen = [], set()
    for tok in tokens:
        tok = tok.strip().strip(".:;-")
        if not tok:
            continue
        u = _UNII_PAT.search(tok)
        unii = u.group(1) if u else None
        name = re.sub(r"\([^)]*\)", "", tok).strip()
        low = name.lower()
        if any(p in low for p in ("read", "see", "refer", "instructions", "warning", "for more")):
            continue
        if len(name) < 3:
            continue
        key = (name.lower(), unii or "")
        if key not in seen:
            out.append({"name": name, "unii": unii})
            seen.add(key)
        if len(out) >= 50:
            break
    return out
