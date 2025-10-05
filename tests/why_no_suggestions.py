# tests/why_no_suggestions.py
import os, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ROOT))  # add project root to sys.path

from app.services.rxnorm import approximate_term
from app.services.rxclass import classes_for_rxcui, members_for_class
from app.core.suggest import suggest_for_drug
from app.config import REQUIRE_VERIFIED_LABEL, MAX_ALTERNATIVES 

term = "Ibuprofen 200 mg tablet"
allergen = "lactose"

norm = approximate_term(term)
print("== NORMALIZE ==")
print(norm)
rxcui, name = norm["rxcui"], norm["name"]

print("\n== CLASSES FOR RXCUI ==")
classes = classes_for_rxcui(rxcui)
epc = [c for c in classes if (c.get("classType") == "EPC" or c.get("relaSource") == "EPC")]
atc = [c for c in classes if (c.get("classType") == "ATC" or c.get("relaSource") == "ATC")]
print(f"total classes: {len(classes)}")
print(f"EPC: {len(epc)} | ATC: {len(atc)}")

# Show one EPC sample and one ATC sample, if they exist
if epc:
    e0 = epc[0]
    e0m = members_for_class(e0["classId"], class_type="EPC", max_out=20) or []
    print(f"First EPC members count: {len(e0m)} (sample 10)")
    print(e0m[:10])
if atc:
    a0 = atc[0]
    a0m = members_for_class(a0["classId"], class_type="ATC", max_out=20) or []
    print(f"First ATC members count: {len(a0m)} (sample 10)")
    print(a0m[:10])

print("\n== SUGGESTIONS ==")
print(f"REQUIRE_VERIFIED_LABEL = {REQUIRE_VERIFIED_LABEL} (set False to allow unlabeled candidates)")
sugs = suggest_for_drug(
       target_rxcui=rxcui,
    target_name=name,
    context_rxcuis=[],
    allergen_terms=[allergen],
    max_out=5,
                   # keep small
)
for s in sugs:
    print(f"- {s['drug']} | route: {s.get('route')} | form: {s.get('form')} | why: {', '.join(s.get('why', []))}")
