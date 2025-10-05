from pprint import pprint
from app.core.check import run_check

payload = {
    "drugs": ["Advair Diskus 250/50", "Oxycodone"],
    "allergies": ["lactose"]
}

out = run_check(payload)

print("\n-- allergy_conflicts --")
if out["allergy_conflicts"]:
    pprint(out["allergy_conflicts"], width=120)
else:
    print("No allergy conflicts found ✅")

print("\n-- suggestions (max 5) --")
if out.get("suggestions"):
    for s in out["suggestions"]:
        print(f"For: {s['for'] if 'for' in s else '(drug)'}")
        for alt in s["alternatives"]:
            why = ", ".join(alt.get("why", []))
            print(f"  - {alt.get('drug_name') or alt.get('drug_rxcui')} | route: {alt.get('route')} | form: {alt.get('form')} | why: {why}")
else:
    print("No suggestions available.")
