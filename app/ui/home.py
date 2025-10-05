# app/ui/Home.py
import os, sys
from typing import List, Dict, Any
import streamlit as st
import pandas as pd
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # .../med-safety
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# print("DEBUG sys.path[0] =", sys.path[0])  # optional
from app.core.check import run_check

# ---- Option A (dev, faster): call Python pipeline directly ----
# If your imports fail when running streamlit, uncomment the two lines below
# sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from app.core.check import run_check

# ---- Option B (call the FastAPI endpoint) ----
# import requests
# BACKEND = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Medication Safety Checker", layout="wide")

st.title("🩺 Medication Safety Checker")
st.caption("All shown alternatives pass safety filters; ranked by rule fit then ML risk (lower = safer).")

with st.sidebar:
    st.subheader("Instructions")
    st.write(
        "- Enter medicines and allergies (comma or newlines).\n"
        "- Click **Check** to run the safety pipeline.\n"
        "- Use the toggle to view **Safest first** or **Riskiest first**."
    )

# ---- Inputs ----
meds_in = st.text_area("Medicines", value="Advair Diskus 250/50\nOxycodone", height=80)
alls_in = st.text_area("Allergies", value="lactose", height=60)

go = st.button("🔍 Check", use_container_width=True)
st.caption("Ordering: **Safest first** (rule fit → ML risk ascending).")


def parse_lines(text: str) -> List[str]:
    items = []
    for line in text.replace(",", "\n").splitlines():
        s = line.strip()
        if s:
            items.append(s)
    return items

if go:
    drugs = parse_lines(meds_in)
    allergies = parse_lines(alls_in)

    # ---- Option A: direct call ----
    payload = {"drugs": drugs, "allergies": allergies}
    try:
        out = run_check(payload)
    except Exception as e:
        st.error(f"Pipeline error: {e}")
        st.stop()

    # ---- Option B: via API ----
    # try:
    #     r = requests.post(f"{BACKEND}/check", json={"drugs": drugs, "allergies": allergies}, timeout=60)
    #     r.raise_for_status()
    #     out = r.json()
    # except Exception as e:
    #     st.error(f"API call failed: {e}")
    #     st.stop()

    # --------- Section: Normalized drugs ----------
    st.subheader("Normalized medicines")
    nd = pd.DataFrame(out.get("normalized_drugs", []))
    if not nd.empty:
        st.dataframe(nd, use_container_width=True)
    else:
        st.info("No medicines recognized.")

    # --------- Section: Interactions ----------
    st.subheader("Interaction conflicts")
    ic = pd.DataFrame(out.get("interaction_conflicts", []))
    if ic.empty:
        st.success("No hard-stop drug–drug interactions found.")
    else:
        st.dataframe(ic, use_container_width=True)

    # --------- Section: Allergy conflicts ----------
    st.subheader("Allergy hits")
    ac = pd.DataFrame(out.get("allergy_conflicts", []))
    if ac.empty:
        st.success("No allergy conflicts found.")
    else:
        st.dataframe(ac, use_container_width=True)

    # --------- Section: Alternatives ----------
    st.subheader("Alternatives")
    suggs: List[Dict[str, Any]] = out.get("suggestions", [])
    if not suggs:
        st.info("No suggestions available.")
    else:
        for block in suggs:
            st.markdown(f"**For:** {block.get('for','(drug)')}")
            alts = pd.DataFrame(block.get("alternatives", []))

            if alts.empty:
                st.write("— none —")
                continue

            # round ml_score for display
            # Drop ML column if it’s not present or all missing (single-drug case)
            if "ml_score" in alts_df.columns:
                if alts_df["ml_score"].isna().all():
                    alts_df = alts_df.drop(columns=["ml_score"])


        
            # compact columns for readability
            show_cols = [c for c in ["drug", "rxcui", "route", "form", "ml_score", "why"] if c in alts.columns]
            st.dataframe(alts[show_cols], use_container_width=True)
            st.divider()
else:
    st.info("Enter input and click **Check** to run.")
