"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
REVIEWER REGISTRATION & MANAGEMENT API ROUTE
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from backend.services.reviewer_service import (
    get_active_reviewer,
    list_all_reviewers,
    register_reviewer,
    activate_reviewer,
    deactivate_all_reviewers,
    ReviewerEligibilityError
)

router = APIRouter(prefix="/api/reviewers", tags=["Reviewers"])


class ReviewerCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=100)
    full_name: str = Field(..., min_length=2, max_length=100)
    c5_user_id: Optional[int] = None
    qualification_notes: Optional[str] = ""
    activate: bool = False


@router.get("", response_model=List[Dict[str, Any]])
def get_all_reviewers():
    """Lists all registered reviewers."""
    return list_all_reviewers()


@router.get("/active", response_model=Optional[Dict[str, Any]])
def get_current_active_reviewer():
    """Returns the currently active designated reviewer, or null if none."""
    return get_active_reviewer()


@router.post("", status_code=status.HTTP_201_CREATED)
def create_reviewer(payload: ReviewerCreateRequest):
    """
    Registers a new reviewer candidate.
    Enforces independence requirements (disallows User IDs 2 and 3 and C5 annotator records).
    """
    try:
        reviewer = register_reviewer(
            username=payload.username,
            email=payload.email,
            full_name=payload.full_name,
            c5_user_id=payload.c5_user_id,
            qualification_notes=payload.qualification_notes or "",
            activate=payload.activate
        )
        return {"status": "SUCCESS", "reviewer": reviewer}
    except ReviewerEligibilityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{reviewer_id}/activate")
def set_active_reviewer(reviewer_id: int):
    """Designates a registered reviewer as the active reviewer."""
    try:
        updated = activate_reviewer(reviewer_id)
        return {"status": "SUCCESS", "active_reviewer": updated}
    except ReviewerEligibilityError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/deactivate")
def clear_active_reviewer():
    """Deactivates all reviewers, reverting system to 'REVIEWER NOT ASSIGNED'."""
    deactivate_all_reviewers()
    return {"status": "SUCCESS", "message": "All reviewers deactivated."}
