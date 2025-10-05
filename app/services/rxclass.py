# app/services/rxclass.py
from typing import List, Dict, Optional
from app.config import  RXNAV
from app.services.http import get_json
from typing import List, Dict, Optional
from app.services.http import get_json
from app.config import RXNORM_BASE as RXNAV

def _norm_class(item: Dict) -> Dict[str, str]:
    """
    Normalize one class record so we always have:
      - classId
      - classType  (e.g., EPC, ATC1-4, etc.)
      - className
    RxClass uses different shapes: rxclassMinConceptItem / rxclassMinConcept / flat.
    """
    m = item.get("rxclassMinConceptItem") or item.get("rxclassMinConcept") or item
    class_id = (
        m.get("classId")
        or m.get("classIdRx")
        or m.get("classIdNui")
        or m.get("code")
        or ""
    )
    return {
        "classId": str(class_id),
        "classType": m.get("classType") or item.get("classType"),
        "className": m.get("className") or item.get("className"),
    }

def classes_for_rxcui(rxcui: str) -> List[Dict[str, str]]:
    """
    Return a flat list of dicts with keys: classId, classType, className
    """
    url = f"{RXNAV}/rxclass/class/byRxcui.json"
    data = get_json(url, params={"rxcui": rxcui})
    infos = (data.get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
    out: List[Dict[str, str]] = []
    for it in infos:
        out.append(_norm_class(it))
    return out


def members_for_class(class_id: str,
                      class_type: Optional[str] = None,
                      max_out: int = 200) -> List[Dict[str, str]]:
    """
    Return class members as [{'rxcui': '...', 'name': '...'}, ...].

    For EPC you must pass rela=has_EPC & relaSource=EPC.
    For ATC you must pass rela=has_ATC & relaSource=ATC.
    """
    # Normalize class_type
    ct = (class_type or "").upper()
    if "EPC" in ct:
        params = {"classId": class_id, "relaSource": "EPC", "rela": "has_EPC"}
    else:
        # Treat anything else as ATC (ATC1-4 etc.)
        params = {"classId": class_id, "relaSource": "ATC", "rela": "has_ATC"}

    url = f"{RXNAV}/rxclass/classMembers.json"
    data = get_json(url, params=params) or {}
    members = ((data.get("drugMemberGroup") or {}).get("drugMember") or [])
    out: List[Dict[str, str]] = []
    for m in members:
        mc = m.get("minConcept") or {}
        rxcui = mc.get("rxcui")
        name = mc.get("name")
        if rxcui and name:
            out.append({"rxcui": str(rxcui), "name": name})
            if len(out) >= max_out:
                break
    return out