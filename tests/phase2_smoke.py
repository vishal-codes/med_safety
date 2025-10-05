from pprint import pprint
from app.core.check import run_check

payload = {
    "drugs": ["Advair Diskus 250/50", "Lipitor 20 mg"],
    "allergies": ["lactose"]
}

out = run_check(payload)
pprint(out, width=120)
