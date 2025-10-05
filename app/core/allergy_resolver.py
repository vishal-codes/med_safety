# app/core/allergy_resolver.py
from typing import List, Dict, Any, Optional

def normalize_allergies(allergies_input: List[Any]) -> List[Dict[str, Any]]:
    """
    Accept free text or objects and normalize.
    For now, default unknowns to 'substance' (we only need lactose for acceptance).
    """
    out: List[Dict[str, Any]] = []
    for a in allergies_input:
        if isinstance(a, str):
            out.append({"type": "substance", "label": a.strip().lower(),
                        "system": None, "code": None, "severity": None})
        elif isinstance(a, dict):
            lbl = (a.get("label") or a.get("display") or "").strip().lower()
            out.append({
                "type": (a.get("type") or "substance"),
                "label": lbl,
                "system": a.get("system"),
                "code": a.get("code"),
                "severity": a.get("severity"),
            })
    return out

def find_allergy_conflicts(
    normalized_drugs: List[Dict[str, Any]],
    classes_by_rxcui: Dict[str, List[Dict[str, Any]]],
    excipients_by_rxcui: Dict[str, List[Dict[str, Optional[str]]]],
    setid_by_rxcui: Dict[str, Optional[str]],
    allergies: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Minimal logic for acceptance:
    - If allergy.type == 'substance' and it appears in excipient names -> flag conflict with provenance (SETID)
    Later we can add: class-based and drug-based matches.
    """
    conflicts: List[Dict[str, Any]] = []
    for nd in normalized_drugs:
        rxcui = nd.get("rxcui")
        if not rxcui:
            continue
        drug_name = nd.get("name") or nd.get("input") or ""
        excs = excipients_by_rxcui.get(rxcui, [])
        exc_names = [(e.get("name") or "").lower() for e in excs]

        for alg in allergies:
            if (alg.get("type") or "substance").lower() == "substance":
                label = (alg.get("label") or "").lower()
                if not label:
                    continue
                # direct name contains match (e.g., 'lactose' in 'lactose monohydrate')
                hit = next((e for e in excs if label in (e.get("name") or "").lower()), None)
                if hit:
                    conflicts.append({
                        "drug": drug_name,
                        "rxcui": rxcui,
                        "allergen": label,
                        "type": "substance",
                        "where": {"setid": setid_by_rxcui.get(rxcui)},
                        "evidence": "found in Inactive ingredients",
                    })
    return conflicts
