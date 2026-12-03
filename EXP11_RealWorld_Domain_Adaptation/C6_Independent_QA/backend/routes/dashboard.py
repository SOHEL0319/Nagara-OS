"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
DASHBOARD API ROUTE
"""

from fastapi import APIRouter
from typing import Any, Dict
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from backend.services.qa_ledger_service import get_dashboard_metrics

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("", response_model=Dict[str, Any])
def get_dashboard():
    """Returns real-time campaign metrics, progress stats, and active reviewer status."""
    return get_dashboard_metrics()
