"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
REPORTS & EXPORTS API ROUTE
"""

from fastapi import APIRouter, Response
from typing import Any, Dict
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from backend.services.report_service import (
    export_ledger_to_csv_string,
    export_ledger_to_json_string
)
from backend.services.qa_ledger_service import get_dashboard_metrics

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/ledger/csv")
def download_csv_ledger():
    """Streams the full 163-row QA review ledger formatted as CSV."""
    csv_data = export_ledger_to_csv_string()
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="C6_INDEPENDENT_QA_REVIEW_LEDGER.csv"'}
    )


@router.get("/ledger/json")
def get_json_ledger():
    """Returns the comprehensive review ledger and state as structured JSON."""
    json_data = export_ledger_to_json_string()
    return Response(
        content=json_data,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="C6_INDEPENDENT_QA_REVIEW_LEDGER.json"'}
    )


@router.get("/summary")
def get_summary_report():
    """Returns campaign summary metrics."""
    return get_dashboard_metrics()
