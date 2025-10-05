# app/core/check.py
from typing import List, Dict, Any, Optional
from app.core.suggest import build_suggestions
from app.core.allergy_resolver import normalize_allergies 
from app.services.rxnorm import approximate_term, parse_strength_tokens
from app.services.rxclass import classes_for_rxcui
from app.core.interactions import list_hard_stop_conflicts_by_names


from app.services.dailymed import (
    setids_for_any_rxcui,
    choose_setid_for_terms,   # ← add this
    label_text,
    excipients_from_label,
)
from app.core.interactions import list_hard_stop_conflicts
from app.core.allergy_resolver import normalize_allergies, find_allergy_conflicts

def _normalize_drugs(drugs: List[str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for d in drugs:
        res = approximate_term(d)
        if not res:
            out.append({"input": d, "rxcui": None, "name": d, "status": "not_found"})
        else:
            out.append({"input": d, "rxcui": res["rxcui"], "name": res.get("name") or d, "status": "ok"})
    return out

def _fetch_classes(normalized: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    result: Dict[str, List[Dict[str, Any]]] = {}
    for nd in normalized:
        rxcui = nd.get("rxcui")
        if rxcui:
            try:
                result[rxcui] = classes_for_rxcui(rxcui)
            except Exception:
                result[rxcui] = []
    return result

def _fetch_label_and_excipients(nd, allergen_terms):
    rxcui = nd.get("rxcui")
    if not rxcui:
        return None, []
    try:
        tokens = parse_strength_tokens(nd.get("input") or nd.get("name") or "")
        setids = setids_for_any_rxcui(rxcui, drug_name=nd.get("name") or nd.get("input"), strength_tokens=tokens)
        chosen = choose_setid_for_terms(setids, allergen_terms) if setids else None
        excs = []
        if chosen:
            txt = label_text(chosen)
            excs = excipients_from_label(txt)

            # >>> NEW robust fallback: if parser missed but the label mentions any allergen synonym, add pseudo-entries
            from app.services.dailymed import _expand_terms  # reuse the synonyms
            terms = _expand_terms(allergen_terms)
            txt_low = txt.lower()
            names_low = { (e.get("name") or "").lower() for e in excs }
            if any(t in txt_low for t in terms) and not any(t in n for t in terms for n in names_low):
                for t in terms:
                    if t in txt_low:
                        excs.append({"name": t, "unii": None})
        return chosen, excs
    except Exception:
        return None, []


def run_check(payload: Dict[str, Any]) -> Dict[str, Any]:
    drugs_input: List[str] = payload.get("drugs", []) or []
    allergies_input: List[Any] = payload.get("allergies", []) or []

    # A) Normalize
    normalized = _normalize_drugs(drugs_input)

    # E-prep) Normalize allergies early so we can pass terms to label chooser
    allergy_objs = normalize_allergies(allergies_input)
    allergen_terms = [a["label"] for a in allergy_objs if (a.get("type") or "substance") == "substance"]

    # B) Classes
    classes_by_rxcui = _fetch_classes(normalized)

    # C) Labels + excipients
    setid_by_rxcui: Dict[str, Optional[str]] = {}
    excipients_by_rxcui: Dict[str, List[Dict[str, Optional[str]]]] = {}
    for nd in normalized:
        chosen, excs = _fetch_label_and_excipients(nd, allergen_terms)
        rxcui = nd.get("rxcui")
        if rxcui:
            setid_by_rxcui[rxcui] = chosen
            excipients_by_rxcui[rxcui] = excs

    # D) Hard-stop DDIs
    rxcuis_present = [nd["rxcui"] for nd in normalized if nd.get("rxcui")]
    interaction_conflicts = list_hard_stop_conflicts_by_names(normalized)


    # E) Allergy resolve (now uses excipients we just fetched)
    allergy_conflicts = find_allergy_conflicts(
        normalized, classes_by_rxcui, excipients_by_rxcui, setid_by_rxcui, allergy_objs
    )

    # Build inputs for the suggester
    context_rxcuis = [nd["rxcui"] for nd in normalized if nd.get("rxcui")]

    # The suggester only needs SUBSTANCE allergen names (e.g., "lactose")
    allergen_terms = []
    for a in allergy_objs:
        if (a.get("type") or "substance") == "substance":
            lab = (a.get("label") or "").strip()
            if lab:
                allergen_terms.append(lab)

    # F) Suggestions (rule-based, Phase 3)
    suggestions = build_suggestions(
        normalized_drugs=normalized,
        allergy_conflicts=allergy_conflicts,
        context_rxcuis=context_rxcuis,
        allergen_terms=allergen_terms,
    )
    
   

    return {
    "normalized_drugs": normalized,
    "interaction_conflicts": interaction_conflicts,
    "allergy_conflicts": allergy_conflicts,
    "suggestions": suggestions,       # ← THIS was missing
}



   