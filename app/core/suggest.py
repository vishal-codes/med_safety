# app/core/suggest.py

from typing import List, Dict, Set, Any, Optional, Tuple
import re

from app.config import MAX_ALTERNATIVES
from app.services.rxclass import classes_for_rxcui, members_for_class
from app.services.rxnorm import ingredient_rxcui
from app.services.dailymed import (
    setids_for_any_rxcui,
    choose_setid_for_terms,
    label_text,
    excipients_from_label,
)
from app.core.interactions import has_hard_stop_pair
from app.core.ml_ranker import candidate_risk


# -------------------- route/form heuristics (from label text) --------------------
ROUTE_PAT = re.compile(
    r"\b(inhalation|oral|intravenous|iv|intramuscular|subcutaneous|nasal|topical|ophthalmic)\b",
    re.I,
)
FORM_PAT = re.compile(
    r"\b(aerosol|powder|tablet|capsule|solution|suspension|spray|cream|ointment|patch|gel)\b",
    re.I,
)


def _infer_route_form(txt: str) -> Tuple[Optional[str], Optional[str]]:
    if not txt:
        return None, None
    t = txt.lower()
    route = None
    form = None
    m = ROUTE_PAT.search(t)
    if m:
        route = m.group(1).lower().replace("intravenous", "iv")
    m = FORM_PAT.search(t)
    if m:
        form = m.group(1).lower()
    # small normalization
    if "aerosol" in t and "hfa" in t:
        form = "aerosol"
    return route, form


# -------------------- DailyMed label profile for an RxCUI --------------------
def label_profile_for_rxcui(rxcui: str, prefer_terms: List[str]) -> Dict[str, Any]:
    """
    Build a lightweight label profile for one RxCUI.

    Returns a dict with:
      {
        "setid": str|None,
        "excipients": set[str],     # lowercased names
        "route": str|None,
        "form": str|None,
        "verified": bool,           # True if we parsed a list of excipients
      }
    """
    prof: Dict[str, Any] = {
        "setid": None,
        "excipients": set(),
        "route": None,
        "form": None,
        "verified": False,
    }
    try:
        setids = setids_for_any_rxcui(rxcui) or []
        if not setids:
            return prof

        # If we have allergen terms, try to choose a label likely to mention them
        chosen = choose_setid_for_terms(setids, prefer_terms) or setids[0]
        txt = label_text(chosen) or ""
        excs = excipients_from_label(txt) or []

        route, form = _infer_route_form(txt)
        prof["setid"] = chosen
        prof["route"] = route
        prof["form"] = form
        prof["verified"] = bool(excs)

        # normalize excipient names to a set[str] (lower)
        exc_names = set()
        for e in excs:
            nm = (e.get("name") or "").strip().lower()
            if nm:
                exc_names.add(nm)
        prof["excipients"] = exc_names

    except Exception:
        # leave defaults if anything fails (we still allow unlabeled candidates
        # when REQUIRE_VERIFIED_LABEL=False in your config/UI)
        pass

    return prof


# -------------------- internal helpers --------------------
def _to_lower_set(x) -> Set[str]:
    if not x:
        return set()
    if isinstance(x, (list, set, tuple)):
        return {str(t).lower() for t in x}
    return {str(x).lower()}


def _has_allergen(profile: Dict[str, Any], allergens: List[str]) -> bool:
    excs = _to_lower_set(profile.get("excipients"))
    for a in allergens or []:
        a_norm = (a or "").strip().lower()
        if a_norm and a_norm in excs:
            return True
    return False


def _rule_score(target_prof: Dict[str, Any], cand_prof: Dict[str, Any]) -> Tuple[int, List[str]]:
    """
    Simple, transparent rule score:
      +2 if same route
      +1 if same form
    """
    score, why = 0, []
    tr = (target_prof.get("route") or "").lower()
    cr = (cand_prof.get("route") or "").lower()
    tf = (target_prof.get("form") or "").lower()
    cf = (cand_prof.get("form") or "").lower()
    if tr and cr and tr == cr:
        score += 2
        why.append("same route")
    if tf and cf and tf == cf:
        score += 1
        why.append("preferred form")
    return score, why


def _members_from_best_class(rxcui: str) -> List[Dict[str, str]]:
    """
    Ask RxClass for classes of this rxcui; try EPC first, then ATC (ATC1-4).
    For the first non-empty class, return its members.
    """
    classes = classes_for_rxcui(rxcui) or []

    def _has_type(c: Dict[str, Any], typ: str) -> bool:
        t = (c.get("classType") or c.get("relaSource") or "").upper()
        return typ in t

    for typ in ("EPC", "ATC"):
        pool = [c for c in classes if _has_type(c, typ)]
        if not pool:
            continue
        try:
            mem = members_for_class(pool[0]["classId"], class_type=typ, max_out=400) or []
        except Exception:
            mem = []
        if mem:
            return mem
    return []


# -------------------- main suggestion per drug --------------------
def suggest_for_drug(
    target_rxcui: str,
    target_name: str,
    context_rxcuis: List[str],
    allergen_terms: List[str],
    max_out: int = MAX_ALTERNATIVES,
) -> List[Dict]:
    # target profile (for rule scoring reference)
    try:
        target_prof = label_profile_for_rxcui(target_rxcui, allergen_terms)
    except Exception:
        target_prof = {"route": None, "form": None, "excipients": set(), "verified": False, "setid": None}

    # 1) try members using the target rxcui (dose/brand/clinical)
    members = _members_from_best_class(target_rxcui)
    print(f"  Found {len(members)} class members for {target_name} ({target_rxcui})")

    # 2) ingredient fallback if needed (very common for dose-form concepts)
    if not members:
        try:
            ing = ingredient_rxcui(target_rxcui)
            print(f"  Trying ingredient fallback: {ing}")
        except Exception:
            ing = None
        if ing:
            members = _members_from_best_class(ing)
            print(f"  Found {len(members)} members via ingredient {ing}")

    if not members:
        print(f"  No class members found for {target_name} - cannot suggest alternatives")
        return []

    # remove current meds (including the target itself)
    current = {str(x) for x in (context_rxcuis or []) + [target_rxcui]}
    cand_objs = [m for m in members if str(m.get("rxcui") or "") not in current]
    print(f"  After removing current meds: {len(cand_objs)} candidates remain")

    # filters + scoring
    safe: List[Dict] = []
    filtered_counts = {"hard_stop": 0, "allergen": 0, "passed": 0}
    for m in cand_objs:
        crx = str(m.get("rxcui") or "")
        cname = m.get("name") or ""

        # hard-stop with any context med?
        try:
            if any(has_hard_stop_pair(crx, ctx) for ctx in (context_rxcuis or [])):
                filtered_counts["hard_stop"] += 1
                continue
        except Exception:
            # if checker fails, don't crash the whole flow
            pass

        # candidate label profile (for allergen/route/form)
        try:
            cprof = label_profile_for_rxcui(crx, allergen_terms)
        except Exception:
            cprof = {"route": None, "form": None, "excipients": set(), "verified": False, "setid": None}

        # allergen present in excipients?
        if _has_allergen(cprof, allergen_terms):
            filtered_counts["allergen"] += 1
            continue
        
        filtered_counts["passed"] += 1

        # rule score + explanation
        rscore, why = _rule_score(target_prof, cprof)
        why.extend(["no hard-stop", "no allergen excipient"])
        if cprof.get("verified"):
            why.append("verified: no allergen excipient")

        # ML risk (lower = safer). Support both signatures of candidate_risk.
        try:
            ml = float(candidate_risk(crx, context_rxcuis, aggregate="max"))
        except TypeError:
            ml = float(candidate_risk(crx, context_rxcuis))
        except Exception:
            ml = 0.5  # neutral fallback

        safe.append({
            "drug": cname,
            "rxcui": crx,
            "route": cprof.get("route"),
            "form":  cprof.get("form"),
            "setid": cprof.get("setid"),
            "rule_score": rscore,
            "ml_score": ml,
            "why": why,
        })

    # sort & cap: rule score DESC, ml risk ASC (safer first), then by name
    safe_sorted = sorted(safe, key=lambda d: (-d["rule_score"], d["ml_score"], d["drug"]))
    print(f"  Filtering summary - Hard-stop: {filtered_counts['hard_stop']}, Allergen: {filtered_counts['allergen']}, Passed: {filtered_counts['passed']}")
    print(f"  Final suggestions: {len(safe_sorted[:max_out])}")
    return safe_sorted[:max_out]


# -------------------- public entry used by run_check/UI --------------------
def build_suggestions(
    *,
    normalized_drugs: List[Dict[str, Any]],
    allergy_conflicts: List[Dict[str, Any]],
    context_rxcuis: List[str],
    allergen_terms: List[str],
    max_out: int = MAX_ALTERNATIVES,
) -> List[Dict[str, Any]]:
    """
    Returns a list of blocks:
      [
        {"for": "<drug name>", "rxcui": "<rxcui>", "alternatives": [ {...}, ... ]},
        ...
      ]
    Only non-empty blocks are returned.
    """
    # Get drugs with allergy conflicts for prioritization
    conflicted: Set[str] = {c.get("rxcui") for c in allergy_conflicts if c.get("rxcui")}

    blocks: List[Dict[str, Any]] = []
    for nd in normalized_drugs:
        rid = nd.get("rxcui")
        nm = nd.get("name") or nd.get("input") or ""
        if not rid:
            continue
        # Optional: Only suggest for drugs with conflicts (remove this condition to suggest for all drugs)
        # if conflicted and rid not in conflicted:
        #     continue

        alts = suggest_for_drug(rid, nm, context_rxcuis, allergen_terms, max_out=max_out)
        print(f"Suggesting {len(alts)} alternatives for {nm} ({rid})")
        
        if not alts:
            continue
        
        blocks.append({
            "for": nm,
            "rxcui": rid,
            "alternatives": alts,
        })
    return blocks
