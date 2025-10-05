from pprint import pprint
from app.core.check import run_check

cases = [
    (["Sildenafil", "Nitroglycerin"], []),
    (["Tranylcypromine", "Dextromethorphan"], []),
    (["Linezolid", "Sertraline"], []),
    (["Paracetamol", "Ibuprofen"], []),  # benign control
]

for drugs, allergies in cases:
    print("\n== Case:", drugs, "==")
    out = run_check({"drugs": drugs, "allergies": allergies})
    pprint(out["interaction_conflicts"], width=120)
