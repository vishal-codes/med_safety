from app.core.ml_ranker import load_ranker, candidate_risk, candidate_pair_scores

if __name__ == "__main__":
    load_ranker()  # loads from app/models

    # Example RxCUIs (adjust to your case)
    context = ["1359714", "7804"]   # e.g., Advair Diskus 250/50, Oxycodone
    cand    = "1819"                # e.g., buprenorphine

    # NEW: show per-pair scores
    print("pair scores:", candidate_pair_scores(cand, context))

    # Existing summary scores
    print(f"risk(max):  {candidate_risk(cand, context, agg='max')}")
    print(f"risk(mean): {candidate_risk(cand, context, agg='mean')}")
