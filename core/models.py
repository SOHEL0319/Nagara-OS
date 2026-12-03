"""
CivicFix AI — Core Data & RBAC Models (Phase 1 / SEC-01)
Defines 5-tier municipal Role-Based Access Control (RBAC), granular permissions,
role hierarchies, and Pydantic schemas for municipal workflows.
"""

from enum import Enum
from typing import Dict, Set, Any, Optional, Union
from pydantic import BaseModel, Field


class Role(str, Enum):
    """
    5-Tier Municipal Governance Role Hierarchy for CivicFix AI.
    - RESIDENT: Citizen reporter (demo scope, view own & public demo reports, CSAT feedback).
    - VOLUNTEER: Field civic volunteer (claim field verification tasks, upload notes/photos).
    - REVIEWER: Municipal triage officer/engineer (review triage queue, AI severity, status updates).
    - ADMINISTRATOR: Municipal executive / IT admin (user management, audit logs, demo exports).
    - OBSERVER: Municipal commissioner / auditor (strictly read-only across all assets, 403 on mutations).
    
    Includes backward-compatible aliases:
    - CITIZEN -> RESIDENT
    - STAFF -> REVIEWER
    - ADMIN -> ADMINISTRATOR
    """
    RESIDENT = "resident"
    VOLUNTEER = "volunteer"
    REVIEWER = "reviewer"
    ADMINISTRATOR = "administrator"
    OBSERVER = "observer"
    MUNICIPAL_HEAD = "municipal_head"

    # Backward-compatible legacy aliases
    CITIZEN = "citizen"
    STAFF = "staff"
    ADMIN = "admin"
    HEAD = "head"
    COMMISSIONER = "commissioner"

    @classmethod
    def canonical(cls, role_val: Any) -> "Role":
        """Resolves any role (Enum or string, legacy or canonical) to canonical 5-tier Role."""
        if isinstance(role_val, cls):
            role_val = role_val.value
        val_str = str(role_val).lower().strip()
        alias_map = {
            "citizen": cls.RESIDENT,
            "staff": cls.REVIEWER,
            "admin": cls.ADMINISTRATOR,
            "resident": cls.RESIDENT,
            "volunteer": cls.VOLUNTEER,
            "reviewer": cls.REVIEWER,
            "administrator": cls.ADMINISTRATOR,
            "observer": cls.OBSERVER,
            "municipal_head": cls.MUNICIPAL_HEAD,
            "head": cls.MUNICIPAL_HEAD,
            "commissioner": cls.MUNICIPAL_HEAD,
        }
        return alias_map.get(val_str, cls.RESIDENT)

    def __eq__(self, other: Any) -> bool:
        if super().__eq__(other):
            return True
        aliases = {
            "resident": {"citizen", "resident"},
            "citizen": {"citizen", "resident"},
            "reviewer": {"staff", "reviewer"},
            "staff": {"staff", "reviewer"},
            "administrator": {"admin", "administrator"},
            "admin": {"admin", "administrator"},
            "volunteer": {"volunteer"},
            "observer": {"observer"},
            "municipal_head": {"municipal_head", "head", "commissioner"},
            "head": {"municipal_head", "head", "commissioner"},
            "commissioner": {"municipal_head", "head", "commissioner"},
        }
        val = other.value if hasattr(other, "value") else str(other).lower().strip()
        return val in aliases.get(self.value, set())

    def __hash__(self) -> int:
        # Normalize hash to canonical role value
        canon = {
            "citizen": "resident",
            "staff": "reviewer",
            "admin": "administrator",
            "head": "municipal_head",
            "commissioner": "municipal_head",
        }.get(self.value, self.value)
        return hash(canon)


class Permission(str, Enum):
    """Granular server-side permissions for municipal governance operations."""
    # Resident & Public
    REPORT_CREATE = "report:create"
    REPORT_VIEW_PUBLIC = "report:view_public"
    REPORT_VIEW_OWN = "report:view_own"
    REPORT_FEEDBACK = "report:feedback"
    AI_ASSIST = "ai:assist"
    SCAN_IMAGE = "scan:image"
    MAP_VIEW = "map:view"
    ANALYTICS_VIEW = "analytics:view"

    # Field Volunteer
    REPORT_CLAIM = "report:claim"
    REPORT_FIELD_VERIFY = "report:field_verify"
    REPORTS_VIEW_ALL = "reports:view_all"
    RAW_UPLOADS_VIEW = "raw_uploads:view"

    # Municipal Reviewer (Engineer / Triage Officer)
    REPORT_TRIAGE = "report:triage"
    REPORT_STATUS_UPDATE = "report:status_update"
    REPORT_DUPLICATES_LINK = "report:duplicates_link"
    HARD_NEGATIVES_VIEW = "hard_negatives:view"

    # Administrator
    USER_MANAGE = "user:manage"
    JURISDICTION_CONFIGURE = "jurisdiction:configure"
    AUDIT_VIEW = "audit:view"
    DATA_EXPORT = "data:export"
    DIAGNOSTICS_VIEW = "diagnostics:view"


# Role-to-Permissions Mapping Matrix
ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.RESIDENT: {
        Permission.REPORT_CREATE,
        Permission.REPORT_VIEW_PUBLIC,
        Permission.REPORT_VIEW_OWN,
        Permission.REPORT_FEEDBACK,
        Permission.AI_ASSIST,
        Permission.SCAN_IMAGE,
        Permission.MAP_VIEW,
        Permission.ANALYTICS_VIEW,
    },
    Role.VOLUNTEER: {
        Permission.REPORT_CREATE,
        Permission.REPORT_VIEW_PUBLIC,
        Permission.REPORT_VIEW_OWN,
        Permission.REPORT_FEEDBACK,
        Permission.AI_ASSIST,
        Permission.SCAN_IMAGE,
        Permission.MAP_VIEW,
        Permission.ANALYTICS_VIEW,
        # Volunteer specific:
        Permission.REPORT_CLAIM,
        Permission.REPORT_FIELD_VERIFY,
        Permission.REPORTS_VIEW_ALL,
        Permission.RAW_UPLOADS_VIEW,
    },
    Role.REVIEWER: {
        Permission.REPORT_CREATE,
        Permission.REPORT_VIEW_PUBLIC,
        Permission.REPORT_VIEW_OWN,
        Permission.REPORT_FEEDBACK,
        Permission.AI_ASSIST,
        Permission.SCAN_IMAGE,
        Permission.MAP_VIEW,
        Permission.ANALYTICS_VIEW,
        Permission.REPORTS_VIEW_ALL,
        Permission.RAW_UPLOADS_VIEW,
        # Reviewer specific:
        Permission.REPORT_TRIAGE,
        Permission.REPORT_STATUS_UPDATE,
        Permission.REPORT_DUPLICATES_LINK,
        Permission.HARD_NEGATIVES_VIEW,
    },
    Role.ADMINISTRATOR: {p for p in Permission},
    Role.MUNICIPAL_HEAD: {p for p in Permission},
    Role.OBSERVER: {
        # Strictly read-only: Zero mutating permissions
        Permission.REPORT_VIEW_PUBLIC,
        Permission.REPORTS_VIEW_ALL,
        Permission.MAP_VIEW,
        Permission.ANALYTICS_VIEW,
        Permission.AUDIT_VIEW,
    },
}

# Legacy and Canonical Role Hierarchy
ROLE_HIERARCHY: Dict[Any, int] = {
    Role.RESIDENT: 1,
    Role.CITIZEN: 1,
    Role.OBSERVER: 1,
    Role.VOLUNTEER: 2,
    Role.REVIEWER: 3,
    Role.STAFF: 3,
    Role.ADMINISTRATOR: 4,
    Role.ADMIN: 4,
    Role.MUNICIPAL_HEAD: 5,
    "resident": 1,
    "citizen": 1,
    "observer": 1,
    "volunteer": 2,
    "reviewer": 3,
    "staff": 3,
    "administrator": 4,
    "admin": 4,
    "municipal_head": 5,
    "commissioner": 5,
    "head": 5,
}


# --- Request and Response Schemas ---

class UserSummary(BaseModel):
    username: str
    role: str
    display_name: str
    email: Optional[str] = None


class ClaimReportRequest(BaseModel):
    notes: Optional[str] = Field(default=None, description="Field notes on claiming task")


class FieldVerifyRequest(BaseModel):
    notes: str = Field(..., min_length=2, description="Field observation notes")
    verification_status: str = Field(default="VERIFIED", description="VERIFIED, CANNOT_LOCATE, RESOLVED")
    photo_url: Optional[str] = Field(default=None, description="Optional field verification photo URL")


class PrimaryReviewRequest(BaseModel):
    corrected_category: Optional[str] = Field(None, description="Corrected category (pothole, garbage_overflow)")
    corrected_severity: Optional[str] = Field(None, description="Corrected severity (Low, Medium, High)")
    corrected_ward: Optional[str] = Field(None, description="Corrected ward / village")
    ai_correction_notes: Optional[str] = Field(None, description="Notes on AI detection corrections")
    decision: str = Field(..., description="ACCEPT, REJECT, or IMMEDIATE_ACTION")
    direct_dispatch: Optional[bool] = Field(False, description="When true, directly verify and dispatch to Field Volunteer queue")
    priority: Optional[str] = Field(None, description="Optional explicit priority tier (e.g. CRITICAL)")


class SecondReviewRequest(BaseModel):
    decision: str = Field(..., description="CONFIRM or REJECT")
    notes: Optional[str] = Field(None, description="Second reviewer confirmation notes")


class GroundTruthRequest(BaseModel):
    verdict: str = Field(..., description="TRUE or FALSE")
    notes: Optional[str] = Field(None, description="Field observation notes")
    photo_url: Optional[str] = Field(None, description="Optional photo URL")
    additional_evidence_notes: Optional[str] = Field(None, description="On-site observation & evidence notes")
    rejection_reason: Optional[str] = Field(None, description="PROXY_SUBMISSION, FALSE_ALARM, DUPLICATE_REPORT, ALREADY_REPAIRED")
    gps_distance_meters: Optional[float] = Field(None, description="Computed GPS proximity distance in meters")
    volunteer_latitude: Optional[float] = Field(None, description="Volunteer on-site latitude")
    volunteer_longitude: Optional[float] = Field(None, description="Volunteer on-site longitude")
    field_photo_data: Optional[str] = Field(None, description="Base64 data URL for on-site field evidence photo")
    field_evidence_url: Optional[str] = Field(None, description="Field verification photo URL")
    checklist_results: Optional[Dict[str, bool]] = Field(None, description="Structured 4-point field inspection checklist")


class UpdateWardRequest(BaseModel):
    ward: str = Field(..., description="Target ward or village")
    notes: Optional[str] = Field(None, description="Re-routing notes")


class RbacPolicyUpdateRequest(BaseModel):
    require_dual_reviewer_signoff: Optional[bool] = Field(None, description="Require 2 reviewers before volunteer dispatch")
    require_volunteer_gps_proximity: Optional[bool] = Field(None, description="Enforce on-site GPS verification boundary")
    auto_whatsapp_dispatch_on_review: Optional[bool] = Field(None, description="Auto-dispatch WhatsApp alert on review approval")
    proximity_tolerance_meters: Optional[float] = Field(None, description="Distance tolerance in meters for on-site proximity")
    sla_hours_window: Optional[float] = Field(None, description="SLA window in hours")
    notes: Optional[str] = Field(None, description="Governance justification notes")


class WhatsAppTestDispatchRequest(BaseModel):
    recipient_phone: str = Field(..., description="Target phone number (e.g. 919876543210 or 9876543210)")
    recipient_name: Optional[str] = Field("Field Volunteer", description="Target volunteer name")
    zone: Optional[str] = Field("Atmakur Ward 1", description="Target ward or village zone")
    message: Optional[str] = Field(None, description="Optional custom test message text")


class SlaEscalationRequest(BaseModel):
    escalation_reason: Optional[str] = Field("Overdue beyond SLA threshold", description="Reason for SLA escalation")
    priority: Optional[str] = Field("CRITICAL", description="Escalated priority tier")
    notes: Optional[str] = Field(None, description="Additional SLA escalation notes")
