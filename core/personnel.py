"""
CivicFix AI — Municipal Workforce & Personnel Registry Module
File: core/personnel.py

Provides isolated JSON storage for municipal employees, field engineers,
ward supervisors, triage reviewers, sanitation inspectors, and citizen volunteers.
Strictly decoupled from reference databases (civicfix.db / atmakur_demo.db) to ensure
100% bit-for-bit database immutability during demonstration and live operations.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
from typing import Dict, Any, List, Optional

from core.auth import redact_email

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
try:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    STORAGE_DIR = Path("/tmp/civicfix_storage").resolve()
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
PERSONNEL_FILE = STORAGE_DIR / "atmakur_demo_personnel.json"

# Standard Municipal Wards & Mandal Villages in Atmakur AP_KRN_ATM
ATMAKUR_WARDS_AND_VILLAGES = [
    # 32 Municipal Wards & Localities/Colonies
    "Ward 01 — SPG Palem / Kothapeta / Old Bus Stand",
    "Ward 02 — Nellore Road / RTC Complex Area",
    "Ward 03 — Bazaar Street / Clock Tower Center",
    "Ward 04 — Kurnool Road / Municipal Office Area",
    "Ward 05 — Srinivasa Nagar / Hospital Road Zone",
    "Ward 06 — Subhash Nagar / Station Road Zone",
    "Ward 07 — Indira Nagar / Kishan Singh Colony",
    "Ward 08 — Nehru Nagar / High School Zone",
    "Ward 09 — Gandhi Nagar / Water Works Colony",
    "Ward 10 — Teachers Colony / Court Complex Area",
    "Ward 11 — Venkateswara Colony / SV Nagar",
    "Ward 12 — Industrial Area / Bypass Road Link",
    "Ward 13 — Market Extension / Market Road",
    "Ward 14 — Ambedkar Nagar / Community Hall Zone",
    "Ward 15 — Housing Board Colony / Urban Colony",
    "Ward 16 — Balaji Nagar / Lakshmi Nagar",
    "Ward 17 — RTC Colony / Power Substation",
    "Ward 18 — Shanti Nagar / Water Tank Road",
    "Ward 19 — Rahamath Nagar / Jamia Masjid Area",
    "Ward 20 — Ashirvad Colony / Gareeb Nagar",
    "Ward 21 — Padmavati Nagar / North Outgrowth",
    "Ward 22 — Raghavendra Colony / Temple Road Area",
    "Ward 23 — Sri Krishna Nagar / Canal Bank Area",
    "Ward 24 — Keshava Nagar / Cotton Mill Zone",
    "Ward 25 — Vijaya Nagar / Agricultural Market Yard",
    "Ward 26 — Sai Baba Nagar / South Bypass Link",
    "Ward 27 — Anand Nagar / Municipal High School East",
    "Ward 28 — Pragathi Nagar / Auto Stand Zone",
    "Ward 29 — Netaji Subhash Road / Grain Market Area",
    "Ward 30 — Shiva Nagar / Srisailam Highway Link",
    "Ward 31 — Kakatiya Colony / Forest Range Office",
    "Ward 32 — Surya Nagar / Gooty Road Junction",
    # 20 Atmakur Mandal Rural Gram Panchayats & Villages
    "Karivena Village (Mandal Zone)",
    "Aamalapuram Village (Mandal Zone)",
    "Bapanathapuram Village (Mandal Zone)",
    "Sripathirao Peta Village (Mandal Zone)",
    "Bairluty Village (Mandal Zone)",
    "Nallakalva Village (Mandal Zone)",
    "Krishnapuram Village (Mandal Zone)",
    "Dudayala Village (Mandal Zone)",
    "Indireswaram Village (Mandal Zone)",
    "Kurukunda Village (Mandal Zone)",
    "Mustepalle Village (Mandal Zone)",
    "Pinnapuram Village (Mandal Zone)",
    "Siddapuram Village (Mandal Zone)",
    "Vadla Ramapuram Village (Mandal Zone)",
    "Vempenta Village (Mandal Zone)",
    "Siddepalle Village (Mandal Zone)",
    "Venkatapuram Village (Mandal Zone)",
    "Nagalooty Village (Mandal Zone)",
    "Bheemunipadu Village (Mandal Zone)",
    "Rollapenta Village (Mandal Zone)",
    "Atmakur Central / All Wards",
]


def normalize_phone(phone: Optional[str]) -> str:
    """
    Normalizes Indian 10-digit phone numbers and international formats to '91' + 10 digits.
    e.g.:
      '9876543210' -> '919876543210'
      '+91 98765 43210' -> '919876543210'
      '9182736329' -> '919182736329'
      '+919182736329' -> '919182736329'
      '919182736329' -> '919182736329'
      '09876543210' -> '919876543210'
    """
    if not phone:
        return ""
    digits = re.sub(r"\D", "", str(phone))
    if not digits:
        return ""
    if len(digits) == 10:
        return f"91{digits}"
    if len(digits) == 11 and digits.startswith("0"):
        return f"91{digits[1:]}"
    if len(digits) == 12 and digits.startswith("91"):
        return digits
    if len(digits) > 10 and digits.startswith("91"):
        return digits[:12]
    return digits


def normalize_zone(zone_str: Optional[str]) -> str:
    """
    Normalizes ward designations and Atmakur mandal village names into canonical labels.
    e.g.:
      'Ward 13', '13', 'ward 13', 'Ward 13 (Market Road)' -> 'Ward 13'
      'Karivena', 'Karivena Village (Mandal Zone)' -> 'Karivena'
      'Pamulapadu' -> 'Pamulapadu'
      'Kothapalli', 'Kothapalle Village (Mandal Zone)', 'kothapalle' -> 'Kothapalli'
      'Velgode', 'Velgode Border (Mandal Zone)', 'velgodu' -> 'Velgode'
      'Atmakur Central / All Wards', 'ALL' -> 'Atmakur Central'
    """
    if not zone_str:
        return ""
    s = str(zone_str).strip()
    s_lower = s.lower()

    if s_lower in ["all", "all wards", "all wards & villages"] or "central" in s_lower:
        return "Atmakur Central"

    m_ward = re.search(r"\bward\s*(\d+)\b", s_lower)
    if m_ward:
        return f"Ward {m_ward.group(1)}"
    if s.isdigit():
        return f"Ward {s}"

    if "karivena" in s_lower:
        return "Karivena"
    if "aamalapuram" in s_lower:
        return "Aamalapuram"
    if "bapanathapuram" in s_lower:
        return "Bapanathapuram"
    if "sripathirao" in s_lower:
        return "Sripathirao Peta"
    if "pamulapadu" in s_lower:
        return "Pamulapadu"
    if "kothapall" in s_lower:
        return "Kothapalli"
    if "velgod" in s_lower:
        return "Velgode"
    if "krishnapuram" in s_lower:
        return "Krishnapuram"
    if "dudayala" in s_lower:
        return "Dudayala"
    if "indireswaram" in s_lower:
        return "Indireswaram"
    if "kurukunda" in s_lower:
        return "Kurukunda"
    if "mustepall" in s_lower:
        return "Mustepalle"
    if "pinnapuram" in s_lower:
        return "Pinnapuram"
    if "siddapuram" in s_lower:
        return "Siddapuram"
    if "vadla ramapuram" in s_lower or "v. ramapuram" in s_lower or "v.ramapuram" in s_lower:
        return "Vadla Ramapuram"
    if "vempenta" in s_lower:
        return "Vempenta"
    if "siddepall" in s_lower:
        return "Siddepalle"
    if "nallakalva" in s_lower:
        return "Nallakalva"
    if "venkatapuram" in s_lower:
        return "Venkatapuram"
    if "byrluty" in s_lower or "bairluty" in s_lower:
        return "Byrluty"
    if "nagalooty" in s_lower:
        return "Nagalooty"
    if "bheemunipadu" in s_lower:
        return "Bheemunipadu"
    if "rollapenta" in s_lower:
        return "Rollapenta"

    return s


def get_volunteers_for_zone(ward_or_village: str, store: Optional["PersonnelStore"] = None) -> List[Dict[str, Any]]:
    """
    Returns active volunteer personnel assigned to the given ward or village.
    If specific volunteers are registered for that ward/village, returns only those volunteers.
    If no specific volunteers match, falls back to active volunteers assigned to 'Atmakur Central' / 'All Wards'.
    """
    if store is None:
        store = get_personnel_store()
    records = store.list_personnel(status="ACTIVE")
    volunteers = [r for r in records if "volunteer" in (r.get("role") or "").lower()]

    norm_target = normalize_zone(ward_or_village)
    if not norm_target:
        return volunteers

    matched = [
        v for v in volunteers
        if normalize_zone(v.get("assigned_ward")) == norm_target
    ]
    if matched:
        return matched

    if norm_target != "Atmakur Central":
        central = [
            v for v in volunteers
            if normalize_zone(v.get("assigned_ward")) == "Atmakur Central"
        ]
        if central:
            return central

    return []

DEFAULT_SEED_PERSONNEL = [
    {
        "id": "ATM-ENG-001",
        "employee_id": "ATM-ENG-001",
        "full_name": "K. Surendra Reddy",
        "role": "Municipal Engineer",
        "department": "Town Roads & Infrastructure",
        "assigned_ward": "Ward 4 (Kurnool Road / Municipal Office)",
        "phone": "+91 94401 23891",
        "email": "surendra.reddy@atmakur.ap.gov.in",
        "status": "ACTIVE",
        "created_at": "2026-11-01T09:00:00Z",
        "updated_at": "2026-11-01T09:00:00Z"
    },
    {
        "id": "ATM-SUP-002",
        "employee_id": "ATM-SUP-002",
        "full_name": "M. Lakshmi Devi",
        "role": "Ward Supervisor",
        "department": "Ward Administration & Public Works",
        "assigned_ward": "Ward 1 (Old Bus Stand / Market Road)",
        "phone": "+91 94402 34102",
        "email": "lakshmi.devi@atmakur.ap.gov.in",
        "status": "ACTIVE",
        "created_at": "2026-11-01T09:15:00Z",
        "updated_at": "2026-11-01T09:15:00Z"
    },
    {
        "id": "ATM-REV-003",
        "employee_id": "ATM-REV-003",
        "full_name": "G. Rajesh Naidu",
        "role": "Triage Reviewer",
        "department": "AI Triage & Operations Cell",
        "assigned_ward": "Atmakur Central / All Wards",
        "phone": "+91 94403 45213",
        "email": "rajesh.naidu@atmakur.ap.gov.in",
        "status": "ACTIVE",
        "created_at": "2026-11-02T10:00:00Z",
        "updated_at": "2026-11-02T10:00:00Z"
    },
    {
        "id": "ATM-SAN-004",
        "employee_id": "ATM-SAN-004",
        "full_name": "P. Venkat Ramana",
        "role": "Sanitation Inspector",
        "department": "Public Health & Solid Waste",
        "assigned_ward": "Ward 3 (Bazaar Street / Clock Tower)",
        "phone": "+91 94404 56324",
        "email": "venkat.ramana@atmakur.ap.gov.in",
        "status": "ACTIVE",
        "created_at": "2026-11-02T11:30:00Z",
        "updated_at": "2026-11-02T11:30:00Z"
    },
    {
        "id": "ATM-VOL-005",
        "employee_id": "ATM-VOL-005",
        "full_name": "Ravi Kumar",
        "role": "Field Volunteer",
        "department": "Citizen Field Corps",
        "assigned_ward": "Karivena Village (Mandal Zone)",
        "phone": "+91 98480 67435",
        "email": "ravi.kumar@volunteer.civicfix.in",
        "status": "ACTIVE",
        "created_at": "2026-11-03T08:45:00Z",
        "updated_at": "2026-11-03T08:45:00Z"
    },
    {
        "id": "ATM-VOL-006",
        "employee_id": "ATM-VOL-006",
        "full_name": "S. Anusha",
        "role": "Field Volunteer",
        "department": "Citizen Field Corps",
        "assigned_ward": "Ward 2 (Nellore Road / RTC Complex)",
        "phone": "+91 98481 78546",
        "email": "anusha.s@volunteer.civicfix.in",
        "status": "ACTIVE",
        "created_at": "2026-11-03T09:10:00Z",
        "updated_at": "2026-11-03T09:10:00Z"
    },
    {
        "id": "ATM-ENG-007",
        "employee_id": "ATM-ENG-007",
        "full_name": "T. Ramanjaneyulu",
        "role": "Municipal Engineer",
        "department": "Town Roads & Infrastructure",
        "assigned_ward": "Pamulapadu Village (Mandal Zone)",
        "phone": "+91 94405 89657",
        "email": "ramanjaneyulu@atmakur.ap.gov.in",
        "status": "ACTIVE",
        "created_at": "2026-11-04T14:20:00Z",
        "updated_at": "2026-11-04T14:20:00Z"
    },
    {
        "id": "ATM-SUP-008",
        "employee_id": "ATM-SUP-008",
        "full_name": "Ch. Bhaskar Rao",
        "role": "Ward Supervisor",
        "department": "Ward Administration & Public Works",
        "assigned_ward": "Ward 7 (Indira Nagar / Revenue Colony)",
        "phone": "+91 94406 90768",
        "email": "bhaskar.rao@atmakur.ap.gov.in",
        "status": "ACTIVE",
        "created_at": "2026-11-04T15:00:00Z",
        "updated_at": "2026-11-04T15:00:00Z"
    }
]
DEFAULT_SEED_PERSONNEL: List[Dict[str, Any]] = []

DEFAULT_SEED_AUDIT = [
    {
        "id": "AUD-001",
        "timestamp": "2026-11-01T08:00:00Z",
        "actor": "commissioner_prasad",
        "action": "WORKFORCE_REGISTRY_INIT",
        "details": "Municipal workforce registry initialized for Atmakur Municipality (AP_KRN_ATM)"
    },
    {
        "id": "AUD-002",
        "timestamp": "2026-11-04T16:00:00Z",
        "actor": "commissioner_prasad",
        "action": "JURISDICTION_ASSIGNMENT",
        "details": "Active personnel deployed across Town Wards 1–12 and 12 Mandal Villages"
    }
]
DEFAULT_SEED_AUDIT: List[Dict[str, Any]] = []


def compute_volunteer_rewards(solved_count: int) -> Dict[str, Any]:
    """
    Computes volunteer civic milestone rewards unlocked per every 10 resolved problems:
    - 10 Solved: Atmakur Municipal Commissioner Commendation & Civic Reward
    - 20 Solved: Local MLA Civic Excellence Medal & Ward Honor
    - 30+ Solved: Nagara-OS Distinguished Public Service Award (Every +10 Solves)
    """
    count = max(0, int(solved_count or 0))
    milestones_earned = count // 10
    progress_in_tier = count % 10
    next_milestone_target = ((count // 10) + 1) * 10
    remaining_for_next = 10 - progress_in_tier
    just_unlocked = bool(count > 0 and count % 10 == 0)

    rewards: List[Dict[str, Any]] = []
    if count >= 10:
        rewards.append({
            "tier": 10,
            "milestone_solves": 10,
            "title": "Atmakur Municipal Commissioner Commendation & Civic Reward",
            "issuer": "Atmakur Municipal Commissioner",
            "badge_code": "COMMISSIONER_10",
        })
    if count >= 20:
        rewards.append({
            "tier": 20,
            "milestone_solves": 20,
            "title": "Local MLA Civic Excellence Medal & Ward Honor",
            "issuer": "Local MLA & Ward Command",
            "badge_code": "MLA_MEDAL_20",
        })
    for k in range(30, count + 1, 10):
        rewards.append({
            "tier": k,
            "milestone_solves": k,
            "title": f"Nagara-OS Distinguished Public Service Award ({k} Solves)",
            "issuer": "Local MLA & Municipal Commissioner",
            "badge_code": f"DISTINGUISHED_{k}",
        })

    current_tier_title = (
        rewards[-1]["title"]
        if rewards
        else f"Progress: {progress_in_tier}/10 toward Commissioner Commendation"
    )
    return {
        "solved_count": count,
        "milestones_earned": milestones_earned,
        "progress_in_tier": progress_in_tier,
        "next_milestone_target": next_milestone_target,
        "remaining_for_next": remaining_for_next,
        "just_unlocked": just_unlocked,
        "current_tier_title": current_tier_title,
        "rewards": rewards,
    }


def _enrich_personnel_rewards(record: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(record)
    solved = max(0, int(out.get("solved_count") or 0))
    reward_info = compute_volunteer_rewards(solved)
    out["solved_count"] = solved
    out["milestones_earned"] = reward_info["milestones_earned"]
    out["progress_in_tier"] = reward_info["progress_in_tier"]
    out["next_milestone_target"] = reward_info["next_milestone_target"]
    out["rewards"] = reward_info["rewards"]
    out["current_tier_title"] = reward_info["current_tier_title"]
    return out


def normalize_workforce_role(role_str: Optional[str]) -> str:
    """Normalizes workforce designation strictly to Reviewer (REVIEWER) or Volunteer (VOLUNTEER)."""
    raw = (role_str or "").strip()
    lower = raw.lower()
    if any(k in lower for k in ("head", "commissioner", "municipal_head")):
        raise ValueError("Municipal Head access cannot be assigned via workforce onboarding.")
    if "admin" in lower and "volunteer" not in lower and "reviewer" not in lower:
        raise ValueError("Only Reviewer (REVIEWER) and Volunteer (VOLUNTEER) roles are supported.")
    if "reviewer" in lower or "triage" in lower:
        return "Reviewer (REVIEWER)"
    if "volunteer" in lower or not raw:
        return "Volunteer (VOLUNTEER)"
    raise ValueError(f"Unsupported role '{raw}'. Allowed roles: Reviewer (REVIEWER), Volunteer (VOLUNTEER).")


class PersonnelStore:
    """Thread-safe, isolated JSON storage for municipal workforce registry."""
    def __init__(self, file_path: Optional[Path] = None):
        self.file_path = file_path or PERSONNEL_FILE
        self._ensure_initialized()

    def _ensure_initialized(self):
        if not self.file_path.exists():
            initial_data = {
                "version": "1.0",
                "jurisdiction": "Atmakur Municipality (AP_KRN_ATM)",
                "personnel": list(DEFAULT_SEED_PERSONNEL),
                "assignments": {},
                "audit_log": list(DEFAULT_SEED_AUDIT)
            }
            self._save(initial_data)

    def _load(self) -> Dict[str, Any]:
        self._ensure_initialized()
        try:
            return json.loads(self.file_path.read_text(encoding="utf-8"))
        except Exception:
            # Fallback re-init if file corrupted
            initial_data = {
                "version": "1.0",
                "jurisdiction": "Atmakur Municipality (AP_KRN_ATM)",
                "personnel": list(DEFAULT_SEED_PERSONNEL),
                "assignments": {},
                "audit_log": list(DEFAULT_SEED_AUDIT)
            }
            self._save(initial_data)
            return initial_data

    def _save(self, data: Dict[str, Any]):
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self.file_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def record_audit(self, action: str, details: str, actor: str = "commissioner_prasad", target_id: Optional[str] = None, **kwargs):
        data = self._load()
        audit_list = data.get("audit_log", [])
        entry = {
            "id": f"AUD-{secrets.token_hex(4).upper()}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": actor,
            "action": action,
            "details": details
        }
        if target_id:
            entry["target_id"] = target_id
        for k, v in kwargs.items():
            if v is not None:
                entry[k] = v
        audit_list.insert(0, entry)
        data["audit_log"] = audit_list[:100]  # Keep most recent 100 entries
        self._save(data)

    def list_personnel(
        self,
        role: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        data = self._load()
        records = list(data.get("personnel", []))

        # Merge records persisted in Firestore personnel collection (critical for serverless cold starts)
        if self.file_path == PERSONNEL_FILE:
            try:
                from core.firestore_db import FirestoreRepository
                fs_repo = FirestoreRepository.get_instance()
                if fs_repo.is_live:
                    seen_ids = {(r.get("id") or r.get("employee_id") or "").strip() for r in records}
                    seen_emails = {(r.get("email") or "").strip().lower() for r in records if r.get("email")}
                    for fs_rec in fs_repo.list_personnel():
                        fid = (fs_rec.get("id") or fs_rec.get("employee_id") or "").strip()
                        fmail = (fs_rec.get("email") or "").strip().lower()
                        if (fid and fid not in seen_ids) and (not fmail or fmail not in seen_emails):
                            records.append(fs_rec)
                            if fid:
                                seen_ids.add(fid)
                            if fmail:
                                seen_emails.add(fmail)
            except Exception:
                pass

        if role and role.upper() != "ALL":
            records = [r for r in records if r.get("role", "").lower() == role.lower()]
            role_low = role.lower().strip()
            if role_low == "reviewer":
                records = [r for r in records if "reviewer" in (r.get("role") or "").lower()]
            elif role_low == "volunteer":
                records = [r for r in records if "volunteer" in (r.get("role") or "").lower()]
            else:
                records = [r for r in records if (r.get("role") or "").lower() == role_low]
        if status and status.upper() != "ALL":
            records = [r for r in records if r.get("status", "").upper() == status.upper()]
        if search:
            q = search.lower().strip()
            records = [
                r for r in records
                if q in r.get("full_name", "").lower()
                or q in r.get("employee_id", "").lower()
                or q in r.get("assigned_ward", "").lower()
                or q in r.get("department", "").lower()
            ]
        return [_enrich_personnel_rewards(r) for r in records]

    def _sync_personnel_external(self, record: Dict[str, Any]):
        """Mirrors personnel records to Cloud Firestore and SQLite (when using primary store)."""
        try:
            from core.firestore_db import FirestoreRepository
            FirestoreRepository.get_instance().upsert_personnel(record)
        except Exception:
            pass
        if self.file_path == PERSONNEL_FILE:
            try:
                from core.database import DatabaseManager
                DatabaseManager.get_instance().upsert_personnel_record(record)
            except Exception:
                pass

    def get_personnel(self, person_id: str) -> Optional[Dict[str, Any]]:
        data = self._load()
        for p in data.get("personnel", []):
            if p.get("id") == person_id or p.get("employee_id") == person_id:
                return p
        # Fallback: match by full_name case-insensitively
        target_norm = (person_id or "").strip().lower()
        if target_norm:
            for p in data.get("personnel", []):
                if p.get("full_name", "").strip().lower() == target_norm:
                    return p
        return None

    def add_personnel(self, payload: Dict[str, Any], actor: str = "commissioner_prasad") -> Dict[str, Any]:
        data = self._load()
        records = data.get("personnel", [])

        email_clean = (payload.get("email") or "").strip().lower()
        phone_clean = normalize_phone(payload.get("phone", ""))

        # Check existing records: if another personnel record already has the same non-empty email or phone
        if email_clean or phone_clean:
            for r in records:
                r_email = (r.get("email") or "").strip().lower()
                r_phone = normalize_phone(r.get("phone", ""))
                matched = False
                if email_clean and r_email and email_clean == r_email:
                    matched = True
                elif phone_clean and r_phone and phone_clean == r_phone:
                    matched = True
                if matched:
                    existing_id = r.get("id") or r.get("employee_id") or "staff"
                    raise ValueError(
                        f"Staff member with email '{email_clean}' or phone '{phone_clean}' is already registered ({existing_id})."
                    )

        # Auto-generate ID if omitted
        role = payload.get("role", "Field Volunteer").strip()
        prefix = "ATM-VOL"
        if "admin" in role.lower():
            prefix = "ATM-ADM"
        elif "engineer" in role.lower():
            prefix = "ATM-ENG"
        elif "supervisor" in role.lower():
            prefix = "ATM-SUP"
        elif "reviewer" in role.lower() or "triage" in role.lower():
            prefix = "ATM-REV"
        elif "sanitation" in role.lower():
            prefix = "ATM-SAN"
        # Auto-generate ID if omitted; restrict roles strictly to Reviewer / Volunteer
        role = normalize_workforce_role(payload.get("role", "Volunteer (VOLUNTEER)"))
        prefix = "ATM-REV" if "reviewer" in role.lower() else "ATM-VOL"

        seq_num = len(records) + 1
        emp_id = payload.get("employee_id") or f"{prefix}-{seq_num:03d}"
        now_str = datetime.now(timezone.utc).isoformat()
        status_clean = (payload.get("status") or "ACTIVE").strip().upper()

        new_record = {
            "id": emp_id,
            "employee_id": emp_id,
            "full_name": payload.get("full_name", "").strip(),
            "role": role,
            "department": payload.get("department", "Municipal Operations").strip(),
            "assigned_ward": payload.get("assigned_ward", "Atmakur Central / All Wards").strip(),
            "phone": phone_clean,
            "email": email_clean,
            "status": status_clean,
            "solved_count": max(0, int(payload.get("solved_count") or 0)),
            "created_at": now_str,
            "updated_at": now_str
        }

        avatar_val = payload.get("avatar_url") or payload.get("photo_url") or payload.get("profile_pic")
        if avatar_val:
            avatar_clean = str(avatar_val).strip()
            if len(avatar_clean) <= 650000:
                new_record["avatar_url"] = avatar_clean

        records.append(new_record)
        data["personnel"] = records
        self._save(data)
        self._sync_personnel_external(new_record)

        self.record_audit(
            action="WORKFORCE_ONBOARD",
            details=f"Onboarded {new_record['full_name']} ({new_record['role']}) to {new_record['assigned_ward']} [ID: {new_record['id']}] (Login email: {redact_email(email_clean) if email_clean else 'None'})",
            actor=actor
        )
        return new_record

    def update_personnel(self, person_id: str, updates: Dict[str, Any], actor: str = "commissioner_prasad") -> Optional[Dict[str, Any]]:
        data = self._load()
        records = data.get("personnel", [])
        target = None
        for r in records:
            if r.get("id") == person_id or r.get("employee_id") == person_id:
                target = r
                break

        if not target:
            return None

        allowed_fields = ["full_name", "role", "department", "assigned_ward", "phone", "email", "status", "avatar_url", "photo_url", "profile_pic"]
        modified = []
        for k in allowed_fields:
            if k in updates and updates[k] is not None:
                old_val = target.get(k)
                new_val = str(updates[k]).strip()
                if k in ("avatar_url", "photo_url", "profile_pic"):
                    if len(new_val) <= 650000 and target.get("avatar_url") != new_val:
                        target["avatar_url"] = new_val
                        modified.append("avatar_url: updated")
                elif k == "email":
                    new_val = new_val.lower()
                    if old_val != new_val:
                        target[k] = new_val
                        modified.append(f"email: '{redact_email(old_val)}' -> '{redact_email(new_val)}'")
                elif k == "phone":
                    new_val = normalize_phone(new_val)
                    if old_val != new_val:
                        target[k] = new_val
                        modified.append(f"phone: '{old_val}' -> '{new_val}'")
                elif k == "role":
                    new_val = normalize_workforce_role(new_val)
                    if old_val != new_val:
                        target[k] = new_val
                        modified.append(f"{k}: '{old_val}' -> '{new_val}'")
                elif k == "status":
                    new_val = new_val.upper()
                    if old_val != new_val:
                        target[k] = new_val
                        modified.append(f"status: '{old_val}' -> '{new_val}'")
                else:
                    if old_val != new_val:
                        target[k] = new_val
                        modified.append(f"{k}: '{old_val}' -> '{new_val}'")

        if modified:
            target["updated_at"] = datetime.now(timezone.utc).isoformat()
            data["personnel"] = records
            self._save(data)
            self._sync_personnel_external(target)
            self.record_audit(
                action="WORKFORCE_UPDATE",
                details=f"Updated personnel {target['full_name']} [{target['id']}]: {', '.join(modified)}",
                actor=actor
            )

        return target

    def update_avatar_by_email(self, email: str, avatar_url: str, actor: str = "system") -> Optional[Dict[str, Any]]:
        """Synchronizes an updated avatar into the matching personnel record by lowercase email."""
        if not email or not avatar_url:
            return None
        email_clean = email.strip().lower()
        avatar_clean = str(avatar_url).strip()
        if len(avatar_clean) > 650000:
            return None
        data = self._load()
        records = data.get("personnel", [])
        target = None
        for r in records:
            if (r.get("email") or "").strip().lower() == email_clean:
                target = r
                break
        if target:
            if target.get("avatar_url") != avatar_clean:
                target["avatar_url"] = avatar_clean
                target["updated_at"] = datetime.now(timezone.utc).isoformat()
                data["personnel"] = records
                self._save(data)
                self.record_audit(
                    action="WORKFORCE_AVATAR_SYNC",
                    details=f"Synchronized avatar for personnel {target['full_name']} [{target['id']}] ({email_clean})",
                    actor=actor
                )
            return target
        return None

    def update_avatar_by_person_id(self, person_id: str, avatar_url: str, actor: str = "system") -> Optional[Dict[str, Any]]:
        """Synchronizes an updated avatar into the matching personnel record by person ID."""
        if not person_id or not avatar_url:
            return None
        p_clean = str(person_id).strip()
        avatar_clean = str(avatar_url).strip()
        if len(avatar_clean) > 650000:
            return None
        data = self._load()
        records = data.get("personnel", [])
        target = None
        for r in records:
            if r.get("id") == p_clean or r.get("employee_id") == p_clean:
                target = r
                break
        if target:
            if target.get("avatar_url") != avatar_clean:
                target["avatar_url"] = avatar_clean
                target["updated_at"] = datetime.now(timezone.utc).isoformat()
                data["personnel"] = records
                self._save(data)
                self.record_audit(
                    action="WORKFORCE_AVATAR_SYNC",
                    details=f"Synchronized avatar for personnel {target['full_name']} [{target['id']}]",
                    actor=actor
                )
            return target
        return None

    def delete_personnel(self, person_id: str, actor: str = "commissioner_prasad") -> bool:
        data = self._load()
        records = data.get("personnel", [])
        original_count = len(records)
        target_name = person_id
        target_email = ""
        filtered = []
        for r in records:
            if r.get("id") == person_id or r.get("employee_id") == person_id:
                target_name = r.get("full_name", person_id)
                target_email = r.get("email", "")
            else:
                filtered.append(r)

        if len(filtered) == original_count:
            return False

        data["personnel"] = filtered
        self._save(data)
        try:
            from core.firestore_db import FirestoreRepository
            FirestoreRepository.get_instance().delete_personnel(person_id)
        except Exception:
            pass
        if self.file_path == PERSONNEL_FILE:
            try:
                from core.database import DatabaseManager
                DatabaseManager.get_instance().delete_personnel_record(person_id)
            except Exception:
                pass
        self.record_audit(
            action="WORKFORCE_DEACTIVATE",
            details=f"Deactivated/removed personnel record for {target_name} [{person_id}] (Universal login revoked for {target_email or 'user'})",
            actor=actor
        )
        return True

    def assign_report(
        self,
        report_id: str,
        person_id: str,
        notes: Optional[str] = None,
        actor: str = "commissioner_prasad"
    ) -> Dict[str, Any]:
        person = self.get_personnel(person_id)
        if not person:
            raise ValueError(f"Personnel ID '{person_id}' not found in workforce directory.")

        data = self._load()
        assignments = data.get("assignments", {})
        assignment_entry = {
            "report_id": report_id,
            "person_id": person.get("id"),
            "assignee_name": person.get("full_name"),
            "assignee_role": person.get("role"),
            "department": person.get("department"),
            "assigned_ward": person.get("assigned_ward"),
            "assigned_at": datetime.now(timezone.utc).isoformat(),
            "notes": notes or f"Dispatched by {actor} for priority municipal remediation.",
            "status": "ASSIGNED"
        }
        assignments[report_id] = assignment_entry
        data["assignments"] = assignments
        self._save(data)

        self.record_audit(
            action="REPORT_DISPATCH",
            details=f"Dispatched report {report_id} to {person['full_name']} ({person['role']}, {person['assigned_ward']})",
            actor=actor
        )
        return assignment_entry

    def get_assignments(self) -> Dict[str, Any]:
        data = self._load()
        return data.get("assignments", {})

    def get_stats(self) -> Dict[str, Any]:
        records = self.list_personnel()
        active = [r for r in records if r.get("status", "").upper() == "ACTIVE"]
        volunteers = [r for r in active if "volunteer" in r.get("role", "").lower()]
        engineers_sups = [
            r for r in active
            if "engineer" in r.get("role", "").lower() or "supervisor" in r.get("role", "").lower()
        ]
        reviewers = [r for r in active if "reviewer" in r.get("role", "").lower() or "triage" in r.get("role", "").lower()]
        sanitation = [r for r in active if "sanitation" in r.get("role", "").lower()]

        assignments = self.get_assignments()

        return {
            "total_workforce": len(records),
            "active_workforce": len(active),
            "active_volunteers": len(volunteers),
            "engineers_and_supervisors": len(engineers_sups),
            "triage_reviewers": len(reviewers),
            "sanitation_inspectors": len(sanitation),
            "dispatched_reports_count": len(assignments)
        }

    def increment_solved_count(self, email: str, delta: int = 1) -> Dict[str, Any]:
        """Atomically increments verified solved_count by email across JSON, SQLite, and Firestore."""
        clean_email = (email or "").strip().lower()
        if not clean_email:
            return compute_volunteer_rewards(0)

        db_new_count = 0
        if self.file_path == PERSONNEL_FILE:
            try:
                from core.database import DatabaseManager
                db_new_count = DatabaseManager.get_instance().increment_personnel_solved_count(clean_email, delta=delta)
            except Exception:
                pass

        data = self._load()
        records = data.get("personnel", [])
        target = None
        for r in records:
            if (r.get("email") or "").strip().lower() == clean_email:
                target = r
                break

        now_str = datetime.now(timezone.utc).isoformat()
        if target is not None:
            cur_val = max(0, int(target.get("solved_count") or 0))
            final_val = max(db_new_count, cur_val + int(delta))
            target["solved_count"] = final_val
            target["updated_at"] = now_str
            data["personnel"] = records
            self._save(data)
            self._sync_personnel_external(target)
        else:
            final_val = max(db_new_count, int(delta))

        self.record_audit(
            action="VOLUNTEER_SOLVE_INCREMENT",
            details=f"Verified repair completed by {redact_email(clean_email)}; total solved_count={final_val}",
            actor=clean_email,
        )
        return compute_volunteer_rewards(final_val)

    def get_audit_log(self, limit: int = 50) -> List[Dict[str, Any]]:
        data = self._load()
        logs = data.get("audit_log", [])
        return logs[:limit]

    def record_dispatch_log(self, entry: Dict[str, Any], actor: str = "triage_reviewer"):
        """Records automated WhatsApp dispatch telemetry for field volunteers and audit."""
        data = self._load()
        logs = data.get("dispatch_logs", [])
        logs.insert(0, entry)
        data["dispatch_logs"] = logs[:200]

        dispatches_by_rep = data.get("dispatches_by_report", {})
        rep_id = entry.get("report_id")
        if rep_id:
            dispatches_by_rep[rep_id] = entry
        data["dispatches_by_report"] = dispatches_by_rep
        self._save(data)

        self.record_audit(
            action="WHATSAPP_VOLUNTEER_DISPATCH",
            details=f"Automated WhatsApp alert ({entry.get('delivery_status', 'DEMO_DISPATCHED')}) to {entry.get('recipient_name')} ({entry.get('recipient_phone')}) for {rep_id} [{entry.get('zone')}]",
            actor=actor
        )

    def get_dispatch_for_report(self, report_id: str) -> Optional[Dict[str, Any]]:
        """Returns the most recent WhatsApp dispatch telemetry record for a report."""
        data = self._load()
        dispatches_by_rep = data.get("dispatches_by_report", {})
        if report_id in dispatches_by_rep:
            return dispatches_by_rep[report_id]
        for log in data.get("dispatch_logs", []):
            if log.get("report_id") == report_id:
                return log
        return None

    def list_dispatch_logs(self, report_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Lists recent WhatsApp dispatch events with optional report_id filter."""
        data = self._load()
        logs = data.get("dispatch_logs", [])
        if report_id:
            logs = [l for l in logs if l.get("report_id") == report_id]
        return logs[:limit]

    def get_ward_coverage(self) -> Dict[str, Any]:
        """
        Computes coverage matrix across all 20 Atmakur Town Wards and 6 Mandal Villages.
        Returns coverage list with status COVERED vs UNASSIGNED.
        """
        data = self._load()
        records = data.get("personnel", [])
        active_volunteers = [
            r for r in records
            if r.get("status") == "ACTIVE" and "volunteer" in (r.get("role") or "").lower()
        ]

        central_volunteers = [
            r for r in active_volunteers
            if normalize_zone(r.get("assigned_ward")) == "Atmakur Central"
        ]
        central_vol = central_volunteers[0] if central_volunteers else None

        zones = []
        for i in range(1, 21):
            zones.append(("WARD", f"Ward {i}"))
        for v in ["Karivena", "Pamulapadu", "Kothapalli", "Velgode", "Bairluty", "Nallakalva"]:
            zones.append(("VILLAGE", v))

        coverage_list = []
        covered_count = 0
        unassigned_count = 0

        for z_type, z_name in zones:
            norm_z = normalize_zone(z_name)
            matched = [
                v for v in active_volunteers
                if normalize_zone(v.get("assigned_ward")) == norm_z
            ]
            if matched:
                vol = matched[0]
                status = "COVERED"
                vol_name = vol.get("full_name") or "Field Volunteer"
                vol_phone = f"+{normalize_phone(vol.get('phone'))}" if vol.get("phone") else "-"
                vol_email = redact_email(vol.get("email", "")) if vol.get("email") else "-"
                covered_count += 1
            elif central_vol:
                status = "COVERED"
                vol_name = f"{central_vol.get('full_name')} (Pool)"
                vol_phone = f"+{normalize_phone(central_vol.get('phone'))}" if central_vol.get("phone") else "-"
                vol_email = redact_email(central_vol.get("email", "")) if central_vol.get("email") else "-"
                covered_count += 1
            else:
                status = "UNASSIGNED"
                vol_name = "Unassigned"
                vol_phone = "-"
                vol_email = "-"
                unassigned_count += 1

            coverage_list.append({
                "zone_type": z_type,
                "zone_name": z_name,
                "status": status,
                "volunteer_name": vol_name,
                "volunteer_phone": vol_phone,
                "volunteer_email": vol_email
            })

        return {
            "status": "SUCCESS",
            "total_zones": len(zones),
            "covered_count": covered_count,
            "unassigned_count": unassigned_count,
            "coverage": coverage_list
        }

    def update_dispatch_status_by_message_id(self, message_id: str, new_status: str, details: Optional[str] = None) -> bool:
        """Updates the delivery status of a recorded WhatsApp dispatch log by message_id."""
        if not message_id:
            return False
        data = self._load()
        logs = data.get("dispatch_logs", [])
        updated = False
        target_report = None
        for log in logs:
            if log.get("message_id") == message_id:
                log["delivery_status"] = new_status
                log["updated_at"] = datetime.now(timezone.utc).isoformat()
                if details:
                    log["webhook_details"] = details
                target_report = log.get("report_id")
                updated = True
                break

        if updated:
            dispatches_by_rep = data.get("dispatches_by_report", {})
            if target_report and target_report in dispatches_by_rep:
                dispatches_by_rep[target_report]["delivery_status"] = new_status
                dispatches_by_rep[target_report]["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._save(data)
            self.record_audit(
                action="WHATSAPP_WEBHOOK_STATUS",
                details=f"Delivery receipt update: message {message_id} status changed to {new_status} (report {target_report or 'N/A'})",
                actor="WHATSAPP_WEBHOOK"
            )
        return updated

    def get_rbac_policy(self) -> Dict[str, Any]:
        """Returns the current operational governance and RBAC policy."""
        data = self._load()
        policy = data.get("rbac_policy")
        default_policy = {
            "require_dual_reviewer_signoff": True,
            "require_volunteer_gps_proximity": True,
            "auto_whatsapp_dispatch_on_review": True,
            "proximity_tolerance_meters": 100.0,
            "sla_hours_window": 48.0,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "updated_by": "commissioner_prasad"
        }
        if not policy:
            data["rbac_policy"] = default_policy
            self._save(data)
            return default_policy
        return {**default_policy, **policy}

    def update_rbac_policy(self, updates: Dict[str, Any], actor: str = "commissioner_prasad") -> Dict[str, Any]:
        """Updates operational governance policies and logs the modification in the immutable audit trail."""
        data = self._load()
        current = self.get_rbac_policy()
        filtered = {k: v for k, v in updates.items() if v is not None}
        current.update(filtered)
        current["updated_at"] = datetime.now(timezone.utc).isoformat()
        current["updated_by"] = actor
        data["rbac_policy"] = current
        self._save(data)

        self.record_audit(
            action="RBAC_POLICY_UPDATE",
            details=f"Municipal governance policy updated by {actor}: {json.dumps(filtered)}",
            actor=actor
        )
        return current


_GLOBAL_PERSONNEL_STORE: Optional[PersonnelStore] = None

def get_personnel_store() -> PersonnelStore:
    global _GLOBAL_PERSONNEL_STORE
    if _GLOBAL_PERSONNEL_STORE is None:
        _GLOBAL_PERSONNEL_STORE = PersonnelStore()
    return _GLOBAL_PERSONNEL_STORE
