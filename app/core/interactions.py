# app/core/interactions.py

from typing import List, Dict, Any, Tuple, Set
from typing import List, Dict

# ----------------------------
#  Demo-friendly hard-stop rules by NAME
#  (lowercase substrings; strengths/brands don’t matter)
# ----------------------------

# Left/right are sets of "any of these on side A" vs "any of these on side B"
# Keep these HIGH-CONFIDENCE pairs only.
HARD_STOP_NAME_RULES: List[Tuple[Set[str], Set[str], str, str]] = [

    # PDE-5 inhibitors + nitrates  → profound hypotension (contraindicated)
    ({"sildenafil", "tadalafil", "vardenafil"},
     {"nitroglycerin", "isosorbide dinitrate", "isosorbide mononitrate"},
     "contraindicated",
     "PDE-5 inhibitor with nitrate → severe hypotension"),

    # MAOI + serotonergic agents → serotonin syndrome (major/contraindicated)
    ({"tranylcypromine", "phenelzine", "isocarboxazid", "selegiline"},
     {"dextromethorphan", "linezolid", "tramadol",
      "fluoxetine", "sertraline", "paroxetine", "citalopram", "escitalopram",
      "venlafaxine", "duloxetine"},
     "major",
     "MAOI with serotonergic agent → serotonin syndrome risk"),

    # Warfarin + strong inhibitors → ↑ INR/bleeding (major)
    ({"warfarin"},
     {"fluconazole", "metronidazole", "amiodarone"},
     "major",
     "Warfarin with inhibitor → ↑ warfarin effect / bleeding"),

    # Opioids + benzodiazepines → respiratory depression (boxed warning)
    ({"oxycodone", "hydrocodone", "morphine", "fentanyl", "codeine", "tramadol"},
     {"diazepam", "lorazepam", "alprazolam", "clonazepam"},
     "major",
     "Opioid with benzodiazepine → sedation/respiratory depression"),

    # Clarithromycin + simvastatin/lovastatin → rhabdomyolysis risk (contraindicated)
    ({"clarithromycin"},
     {"simvastatin", "lovastatin"},
     "contraindicated",
     "CYP3A4 inhibition → ↑ statin levels / rhabdomyolysis risk"),

    # Ciprofloxacin + tizanidine → severe hypotension/sedation (contraindicated)
    ({"ciprofloxacin"},
     {"tizanidine"},
     "contraindicated",
     "Strong CYP1A2 inhibition → ↑ tizanidine levels"),

    # Spironolactone + ACEi/ARB → hyperkalemia (major)
    ({"spironolactone"},
     {"lisinopril", "enalapril", "ramipril", "losartan", "valsartan"},
     "major",
     "Dual RAAS/potassium-sparing → hyperkalemia risk"),

    # Lithium + NSAIDs/ACEi → ↑ lithium (major)
    ({"lithium"},
     {"ibuprofen", "naproxen", "lisinopril"},
     "major",
     "Reduced lithium clearance → toxicity risk"),
]


def _canon_name(s: str) -> str:
    """Lowercase + strip helper."""
    return (s or "").lower().strip()


def _matches_any(drug_name: str, vocab: Set[str]) -> bool:
    """Substring match against a vocabulary set (demo-simple)."""
    dn = _canon_name(drug_name)
    return any(term in dn for term in vocab)


def list_hard_stop_conflicts_by_names(normalized_drugs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Find name-based hard stops. This does NOT need RxCUIs.
    normalized_drugs: [{'name': '...', 'rxcui': '...'}, ...]
    Returns list of conflicts: [{'a': {...}, 'b': {...}, 'severity': '...', 'why': '...'}]
    """
    out: List[Dict[str, Any]] = []
    n = len(normalized_drugs)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = normalized_drugs[i], normalized_drugs[j]
            an, bn = _canon_name(a.get("name") or a.get("input") or ""), _canon_name(b.get("name") or b.get("input") or "")
            if not an or not bn:
                continue
            for left, right, severity, why in HARD_STOP_NAME_RULES:
                # match left-right in either order
                if (_matches_any(an, left) and _matches_any(bn, right)) or (_matches_any(an, right) and _matches_any(bn, left)):
                    out.append({
                        "a": {"name": a.get("name"), "rxcui": a.get("rxcui")},
                        "b": {"name": b.get("name"), "rxcui": b.get("rxcui")},
                        "severity": severity,
                        "why": why,
                        "source": "local_name_rules",
                    })
                    break  # avoid double-reporting same pair by multiple rules
    return out


def list_hard_stop_conflicts(_rxcuis: List[str]) -> List[Dict]:
    """
    Legacy RxCUI-based checker (kept for compatibility with suggest.py).
    We now do name-based DDI in run_check(), so this returns [] by default.
    If you want candidate-level DDI filtering too, switch suggest.py to the
    name-based helper (see Option B below).
    """
    return []

# --- Order-invariant hard-stop checker for a single pair ---
# Used by suggest.py to drop candidates that conflict with the current regimen.

# Ensure this set exists somewhere above; keep your current one if you already have it:
# HARD_STOP_RXCUI_PAIRS: Set[Tuple[str, str]] = {("316664","316365"), ...}

def has_hard_stop_pair(a_rxcui: str, b_rxcui: str) -> bool:
    """
    Returns True if (a_rxcui, b_rxcui) is in the hard-stop list.
    Accepts ints/strs; order-insensitive.
    """
    HARD_STOP_RXCUI_PAIRS = set()

    a = str(a_rxcui)
    b = str(b_rxcui)
    if a > b:  # sort so (A,B) == (B,A)
        a, b = b, a

    # Basic RxCUI-table check
    if (a, b) in HARD_STOP_RXCUI_PAIRS:
        return True

    # OPTIONAL: if you added name-based rules and a mapping RXCUI->name,
    # you can uncomment this block so the pair is also caught by name rules.
    # try:
    #     na = RXCUI_TO_NAME.get(a, "")
    #     nb = RXCUI_TO_NAME.get(b, "")
    #     return _match_name_rules(na, nb)  # whatever helper you used for name rules
    # except Exception:
    #     pass

    return False
