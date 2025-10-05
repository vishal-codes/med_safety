# tests/phase7_smoke.py
from app.core.check import run_check

if __name__ == "__main__":
    payload = {
        "drugs": ["Advair Diskus 250/50", "Oxycodone"],
        "allergies": ["lactose"]
    }
    out = run_check(payload)

    print("\n-- suggestions (with ml_score) --")
    for block in out.get("suggestions", []):
        print(f"For: {block['for']}")
        for a in block.get("alternatives", []):
            ms = a.get("ml_score")
            ms_str = f"{ms:.3f}" if isinstance(ms, (float,int)) else "N/A"
            print(f"  - {a['drug']} | route: {a.get('route')} | form: {a.get('form')} | ml_score: {ms_str} | why: {', '.join(a.get('why', []))}")
