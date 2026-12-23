from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException

from app.config import get_settings

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.get("/results")
async def get_eval_results() -> dict[str, Any]:
    settings = get_settings()
    report_file = settings.reports_dir / "eval_results.json"
    if not report_file.exists():
        raise HTTPException(status_code=404, detail="Evaluation has not been run yet. Run backend/eval/run_eval.py.")
    with open(report_file, encoding="utf-8") as f:
        return json.load(f)


@router.get("/ingestion-report")
async def get_ingestion_report() -> dict[str, Any]:
    settings = get_settings()
    report_file = settings.reports_dir / "ingestion_report.json"
    if not report_file.exists():
        raise HTTPException(status_code=404, detail="Ingestion report not found. Run backend/scripts/seed_database.py.")
    with open(report_file, encoding="utf-8") as f:
        return json.load(f)
