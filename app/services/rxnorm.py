# app/services/rxnorm.py
from typing import Dict, Optional, List
import re
from app.config import RXNORM_BASE
from app.config import  RXNAV
from .http import get_json
from typing import List
from app.services.http import get_json
from app.config import RXNORM_BASE

def ingredient_rxcui(rxcui: str) -> Optional[str]:
    """
    Return the ingredient RXCUI for a dose/brand/clinical RXCUI.
    Tries IN/MIN/PIN groups and returns the first one found.
    """
    url = f"{RXNAV}/rxcui/{rxcui}/related.json"
    data = get_json(url, params={"tty": "IN+MIN+PIN"}) or {}
    groups = (data.get("relatedGroup") or {}).get("conceptGroup") or []
    for g in groups:
        tty = (g.get("tty") or "").upper()
        if tty in {"IN", "MIN", "PIN"}:
            props = g.get("conceptProperties") or []
            if props:
                return str(props[0].get("rxcui") or "")
    return None

# ---------- internal helpers ----------

def _pick_best_candidate(cands: List[dict]) -> Optional[dict]:
    if not cands:
        return None
    if not isinstance(cands, list):
        cands = [cands]
    def rank_of(c):
        try: return int(c.get("rank", 999))
        except: return 999
    def score_of(c):
        try: return float(c.get("score", 0))
        except: return 0.0
    cands = sorted(cands, key=lambda c: (rank_of(c), -score_of(c)))
    for c in cands:
        if c.get("rxcui"):
            return c
    return None

def _name_from_properties(rxcui: str) -> str:
    try:
        props = get_json(f"{RXNORM_BASE}/rxcui/{rxcui}/properties.json")
        group = (props or {}).get("propConceptGroup", {})
        concept = group.get("propConcept")
        if isinstance(concept, list) and concept:
            return concept[0].get("name") or ""
        if isinstance(concept, dict):
            return concept.get("name") or ""
    except Exception:
        pass
    return ""

def _name_from_related(rxcui: str) -> str:
    try:
        data = get_json(
            f"{RXNORM_BASE}/rxcui/{rxcui}/related.json",
            params={"tty": "SBD+SCD+BPCK+GPCK+IN+PIN"},
        )
        rel = (data or {}).get("relatedGroup", {})
        groups = rel.get("conceptGroup") or []
        for g in groups:
            props = g.get("conceptProperties") or []
            if props:
                nm = props[0].get("name")
                if nm:
                    return nm
    except Exception:
        pass
    return ""

# ---------- public: basic normalize ----------

def approximate_term(text: str) -> Optional[Dict[str, str]]:
    """
    Robust RxNorm normalization:
      1) approximateTerm on raw and sanitized variants
      2) fallback rxcui.json?name=...&search=2
    Returns {rxcui, name}
    """
    variants = [
        text,
        re.sub(r"[\/(),-]+", " ", text),
        re.sub(r"[^A-Za-z0-9 ]+", " ", text),
        re.sub(r"\s+", " ", text).strip(),
    ]

    for term in variants:
        try:
            data = get_json(f"{RXNORM_BASE}/approximateTerm.json",
                            params={"term": term, "maxEntries": 10})
            group = (data or {}).get("approximateGroup", {})
            cands = group.get("candidate") or []
            best = _pick_best_candidate(cands)
            if best and best.get("rxcui"):
                name = (best.get("name")
                        or _name_from_properties(best["rxcui"])
                        or _name_from_related(best["rxcui"])
                        or text.strip())
                return {"rxcui": best["rxcui"], "name": name}
        except Exception:
            continue

    try:
        data = get_json(f"{RXNORM_BASE}/rxcui.json", params={"name": text, "search": 2})
        ids = (data or {}).get("idGroup", {}).get("rxnormId") or []
        if isinstance(ids, str):
            ids = [ids]
        if ids:
            rxcui = ids[0]
            name = (_name_from_properties(rxcui)
                    or _name_from_related(rxcui)
                    or text.strip())
            return {"rxcui": rxcui, "name": name}
    except Exception:
        pass

    return None

# ---------- public: expand to product-level CUIs ----------

def label_bearing_rxcuis(seed_rxcui: str) -> List[str]:
    """
    Expand an abstract RxCUI to product-level CUIs likely to have labels.
    Priority: SBD (branded), SCD (generic), then packs.
    """
    order = ["SBD", "SCD", "BPCK", "GPCK"]
    got = {k: [] for k in order}
    try:
        data = get_json(
            f"{RXNORM_BASE}/rxcui/{seed_rxcui}/related.json",
            params={"tty": "+".join(order)},
        )
        rel = (data or {}).get("relatedGroup", {})
        groups = rel.get("conceptGroup") or []
        for g in groups:
            tty = g.get("tty")
            for mc in g.get("conceptProperties") or []:
                rxcui = mc.get("rxcui")
                if tty in got and rxcui:
                    got[tty].append(rxcui)
    except Exception:
        pass
    seen, out = set(), []
    for tty in order:
        for r in got[tty]:
            if r not in seen:
                out.append(r); seen.add(r)
    return out or [seed_rxcui]

# ---------- NEW: strength tokens + product filtering ----------

_STRENGTH_NUM = re.compile(r"\b\d+(?:\.\d+)?\b")

def parse_strength_tokens(text: str) -> List[str]:
    """
    Extract numeric tokens like '250', '50', '2.5' from the user text.
    We match on numbers only; product names usually include units around them.
    """
    toks = _STRENGTH_NUM.findall(text or "")
    # de-dup while preserving order
    seen, out = set(), []
    for t in toks:
        if t not in seen:
            out.append(t); seen.add(t)
    return out

def related_products_by_strength(seed_rxcui: str, tokens: List[str]) -> List[Dict[str, str]]:
    """
    Return product-level CUIs (SBD/SCD) whose names contain all numeric tokens.
    """
    want = [t for t in tokens if t.strip()]
    if not want:
        return []
    out: List[Dict[str, str]] = []
    try:
        data = get_json(
            f"{RXNORM_BASE}/rxcui/{seed_rxcui}/related.json",
            params={"tty": "SBD+SCD"},
        )
        rel = (data or {}).get("relatedGroup", {})
        groups = rel.get("conceptGroup") or []
        for g in groups:
            for mc in g.get("conceptProperties") or []:
                nm = (mc.get("name") or "").lower()
                if all(tok.lower() in nm for tok in want):
                    out.append({"rxcui": mc.get("rxcui"), "name": mc.get("name")})
    except Exception:
        pass
    # de-dup by rxcui
    seen, uniq = set(), []
    for item in out:
        r = item.get("rxcui")
        if r and r not in seen:
            uniq.append(item); seen.add(r)
    return uniq

# ---------- NEW: NDC lookup ----------

def get_ndcs(rxcui: str) -> List[str]:
    """
    Return list of NDCs for a product RxCUI.
    """
    try:
        data = get_json(f"{RXNORM_BASE}/rxcui/{rxcui}/ndcs.json")
        group = (data or {}).get("ndcGroup", {})
        ndcs = group.get("ndcList", {}).get("ndc") or []
        if isinstance(ndcs, str):
            ndcs = [ndcs]
        # de-dup
        seen, out = set(), []
        for n in ndcs:
            if n and n not in seen:
                out.append(n); seen.add(n)
        return out
    except Exception:
        return []
