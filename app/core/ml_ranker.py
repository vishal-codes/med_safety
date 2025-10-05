# app/core/ml_ranker.py
from __future__ import annotations
import os
from pathlib import Path
from typing import List, Optional
import numpy as np
import joblib

# ---------- paths ----------
# By default, look inside /app/models relative to this file.
_DEFAULT_MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
_EMB_FILE  = "n2v_embeddings.npy"
_KEYS_FILE = "n2v_keys.txt"
_MLP_FILE  = "n2v_mlp.pkl"

# ---------- module-level cache ----------
_EMB_MAT: Optional[np.ndarray] = None  # [N, D] float32
_KEYS: Optional[list[str]] = None
_KEY2ROW: Optional[dict[str, int]] = None
_DIM: Optional[int] = None
_MLP = None

def _resolve_models_dir(models_dir: Optional[str | os.PathLike] = None) -> Path:
    if models_dir:
        return Path(models_dir)
    return _DEFAULT_MODELS_DIR

def load_ranker(models_dir: Optional[str | os.PathLike] = None) -> None:
    """
    Load embeddings + key map + sklearn pipeline into memory.
    Call once at app startup.
    """
    global _EMB_MAT, _KEYS, _KEY2ROW, _DIM, _MLP
    mdir = _resolve_models_dir(models_dir)
    emb_path  = mdir / _EMB_FILE
    keys_path = mdir / _KEYS_FILE
    mlp_path  = mdir / _MLP_FILE

    if not emb_path.exists() or not keys_path.exists() or not mlp_path.exists():
        raise FileNotFoundError(
            f"Missing model files in {mdir}. Expected {_EMB_FILE}, {_KEYS_FILE}, {_MLP_FILE}"
        )

    _EMB_MAT = np.load(emb_path).astype(np.float32)
    _KEYS = [line.strip() for line in open(keys_path, "r", encoding="utf-8")]
    if _EMB_MAT.shape[0] != len(_KEYS):
        raise RuntimeError("Embeddings/key file size mismatch")

    _KEY2ROW = {k: i for i, k in enumerate(_KEYS)}
    _DIM = int(_EMB_MAT.shape[1])
    _MLP = joblib.load(mlp_path)  # sklearn Pipeline

def _vec_for_rxcui(rxcui: str) -> np.ndarray:
    """Return embedding vector for RxCUI; zeros if not found."""
    if _EMB_MAT is None or _KEY2ROW is None or _DIM is None:
        raise RuntimeError("Ranker not loaded. Call load_ranker() first.")
    idx = _KEY2ROW.get(str(rxcui))
    if idx is None:
        return np.zeros(_DIM, dtype=np.float32)
    return _EMB_MAT[idx]

def _pair_features(u_rxcui: str, v_rxcui: str) -> np.ndarray:
    """Build [u, v, |u-v|] row for the classifier."""
    u = _vec_for_rxcui(u_rxcui)
    v = _vec_for_rxcui(v_rxcui)
    return np.concatenate([u, v, np.abs(u - v)], axis=0).reshape(1, -1)

def _pair_score(u_rxcui: str, v_rxcui: str) -> float:
    """Probability that (u,v) is a risky pair (1.0=risky)."""
    if _MLP is None:
        raise RuntimeError("Ranker not loaded. Call load_ranker() first.")
    X = _pair_features(u_rxcui, v_rxcui)
    return float(_MLP.predict_proba(X)[:, 1][0])

def candidate_risk(candidate_rxcui: str, context_rxcuis: List[str], agg: str = "max") -> float:
    """
    Aggregate risk of 'candidate' against the current regimen.
    - agg="max"  : pessimistic (one high-risk clash dominates)  [recommended]
    - agg="mean" : average risk across context
    Returns float in [0,1]. If context is empty -> 0.0
    """
    if not context_rxcuis:
        return 0.0
    scores = [_pair_score(candidate_rxcui, ctx) for ctx in context_rxcuis]
    if agg == "mean":
        return float(np.mean(scores))
    return float(np.max(scores))

def candidate_pair_scores(candidate_rxcui: str, context_rxcuis: list[str]) -> dict[str, float]:
    return {ctx: _pair_score(candidate_rxcui, ctx) for ctx in context_rxcuis}
