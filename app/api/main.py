# app/api/main.py
from typing import List, Union, Dict, Any
from fastapi import FastAPI
from pydantic import BaseModel

# import the pipeline
from app.core.check import run_check

app = FastAPI(title="Med Safety Checker")

class CheckRequest(BaseModel):
    drugs: List[str]
    allergies: List[Union[str, Dict[str, Any]]] = []

@app.get("/")
def read_root():
    return {"status": "ok", "message": "FastAPI is alive"}

@app.post("/check")
def check(payload: CheckRequest):
    """
    Runs the full A→G pipeline:
      - normalize names
      - classes & labels (excipients)
      - hard-stop DDIs
      - allergy conflicts
      - alternatives + ML re-ranking
    """
    result = run_check(payload.model_dump())
    return result
