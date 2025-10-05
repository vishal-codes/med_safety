from pprint import pprint
from app.core.check import run_check

CASES = [
    ("DDI hard-stop (PDE5 + nitrate)",
     {"drugs": ["Sildenafil", "Nitroglycerin"], "allergies": []}),

    ("Lactose allergy with DPI (Advair Diskus)",
     {"drugs": ["Advair Diskus 250/50"], "allergies": ["lactose"]}),

    ("Preservative allergy (ibuprofen suspension + sodium benzoate)",
     {"drugs": ["Ibuprofen oral suspension"], "allergies": ["sodium benzoate"]}),

    ("Opioid lactose (static fallbacks demo)",
     {"drugs": ["Oxycodone"], "allergies": ["lactose"]}),

    ("DDI hard-stop (MAOI + dextromethorphan)",
     {"drugs": ["Tranylcypromine", "Dextromethorphan"], "allergies": []}),
]

def show(out):
    print("\n-- normalized_drugs --")
    pprint(out["normalized_drugs"], width=120)

    print("\n-- interaction_conflicts --")
    if out["interaction_conflicts"]:
        pprint(out["interaction_conflicts"], width=120)
    else:
        print("No interaction conflicts found ✅")

    print("\n-- allergy_conflicts --")
    if out["allergy_conflicts"]:
        pprint(out["allergy_conflicts"], width=120)
    else:
        print("No allergy conflicts found ✅")

    print("\n-- suggestions (max 5) --")
    sugg = out.get("suggestions", [])
    if not sugg:
        print("No suggestions available.")
    else:
        for s in sugg:
            print(f"For: {s.get('for','(drug)')}")
            for alt in s["alternatives"]:
                why = ", ".join(alt.get("why", []))
                print(f"  - {alt.get('drug_name') or alt.get('drug_rxcui')} | route: {alt.get('route')} | form: {alt.get('form')} | why: {why}")

if __name__ == "__main__":
    for title, payload in CASES:
        print("\n==============================")
        print(title)
        print("==============================")
        out = run_check(payload)
        show(out)
