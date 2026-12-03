"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
REVIEWS API ROUTE
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from backend.services.qa_ledger_service import (
    record_box_review,
    record_task_review,
    add_missed_finding,
    delete_missed_finding,
    NoActiveReviewerError,
    SelfReviewViolationError,
    InvalidReviewDataError
)
from backend.services.reviewer_service import ReviewerEligibilityError

router = APIRouter(prefix="/api/reviews", tags=["Reviews"])


class BoxReviewRequest(BaseModel):
    task_id: int
    candidate_id: str
    box_id: str
    box_index: int
    qa_decision: str = Field(..., description="One of: 'PASS', 'FAIL', 'NEEDS_REVIEW'")
    non_pass_reason: Optional[str] = None
    required_correction: Optional[str] = None
    final_resolution: Optional[str] = None
    reviewer_signoff: Optional[str] = None


class TaskReviewRequest(BaseModel):
    task_id: int
    candidate_id: str
    overall_decision: str = Field(..., description="One of: 'PASS', 'FAIL', 'NEEDS_REVIEW'")
    review_notes: Optional[str] = ""
    reviewer_signoff: Optional[str] = None


class MissedFindingRequest(BaseModel):
    task_id: int
    candidate_id: str
    x_percent: float = Field(..., ge=0, le=100)
    y_percent: float = Field(..., ge=0, le=100)
    width_percent: float = Field(..., gt=0, le=100)
    height_percent: float = Field(..., gt=0, le=100)
    reason: str
    uncertainty_note: Optional[str] = None
    evidence_ref: Optional[str] = None
    label: str = "pothole"


@router.post("/box")
def save_box_review(payload: BoxReviewRequest):
    """
    Submits an independent review decision for an individual bounding box.
    Guarded: requires an appointed independent reviewer and blocks self-review.
    """
    try:
        result = record_box_review(
            task_id=payload.task_id,
            candidate_id=payload.candidate_id,
            box_id=payload.box_id,
            box_index=payload.box_index,
            qa_decision=payload.qa_decision,
            non_pass_reason=payload.non_pass_reason,
            required_correction=payload.required_correction,
            final_resolution=payload.final_resolution,
            reviewer_signoff=payload.reviewer_signoff
        )
        return {"status": "SUCCESS", "box_review": result}
    except (NoActiveReviewerError, SelfReviewViolationError, ReviewerEligibilityError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except InvalidReviewDataError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/task")
def save_task_review(payload: TaskReviewRequest):
    """
    Submits an overall task review status and notes.
    Guarded: requires an appointed independent reviewer and blocks self-review.
    """
    try:
        result = record_task_review(
            task_id=payload.task_id,
            candidate_id=payload.candidate_id,
            overall_decision=payload.overall_decision,
            review_notes=payload.review_notes or "",
            reviewer_signoff=payload.reviewer_signoff
        )
        return {"status": "SUCCESS", "task_review": result}
    except (NoActiveReviewerError, SelfReviewViolationError, ReviewerEligibilityError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except InvalidReviewDataError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/missed")
def save_missed_finding(payload: MissedFindingRequest):
    """
    Logs an unannotated pothole identified during review.
    Guarded: requires an appointed independent reviewer and blocks self-review.
    """
    try:
        result = add_missed_finding(
            task_id=payload.task_id,
            candidate_id=payload.candidate_id,
            x_percent=payload.x_percent,
            y_percent=payload.y_percent,
            width_percent=payload.width_percent,
            height_percent=payload.height_percent,
            reason=payload.reason,
            uncertainty_note=payload.uncertainty_note,
            evidence_ref=payload.evidence_ref,
            label=payload.label
        )
        return {"status": "SUCCESS", "missed_finding": result}
    except (NoActiveReviewerError, SelfReviewViolationError, ReviewerEligibilityError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/missed/{finding_id}")
def remove_missed_finding(finding_id: int):
    """Removes a previously logged missed finding."""
    try:
        success = delete_missed_finding(finding_id)
        if not success:
            raise HTTPException(status_code=404, detail="Finding not found.")
        return {"status": "SUCCESS", "deleted_id": finding_id}
    except NoActiveReviewerError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
