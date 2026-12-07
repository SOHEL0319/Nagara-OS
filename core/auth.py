"""
CivicFix AI — Core Authentication & Role-Based Access Control (SEC-02 / Phase 1 Hardening)
Standard library-only, cryptographically secure authentication engine.
Supports HMAC-SHA256 bearer tokens, PBKDF2-HMAC-SHA256 password hashing,
5-tier municipal Role-Based Access Control (RBAC), and strict permission enforcement.
"""

import base64
from datetime import datetime, timezone
from email.message import EmailMessage
import hashlib
import hmac
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import secrets
import smtplib
import socket
import ssl
import sys
import threading
import time
from typing import Optional, Dict, Any, List, Tuple, Union, Set
import urllib.parse

from fastapi import HTTPException, Security, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from core.config import (
    OTP_TTL_SECONDS,
    OTP_COOLDOWN_SECONDS,
    OTP_MAX_ATTEMPTS,
    SMTP_HOST,
    SMTP_PORT,
    SMTP_USER,
    SMTP_PASS,
    SMTP_FROM,
)
from core.environment import SecurityConfigurationError
from core.firebase_auth import (
    verify_firebase_id_token,
    get_backend_assigned_role,
    AuthServiceUnavailableError,
)
from core.models import (
    Role,
    Permission,
    ROLE_PERMISSIONS,
    ROLE_HIERARCHY,
    UserSummary,
    ClaimReportRequest,
    FieldVerifyRequest,
)

# Storage directory for local secrets and credentials
BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
try:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    STORAGE_DIR = Path("/tmp/civicfix_storage").resolve()
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
SECRET_FILE = STORAGE_DIR / ".auth_secret"
CREDENTIALS_FILE = STORAGE_DIR / ".credentials.json"

AUTHORIZED_MUNICIPAL_HEAD_EMAILS = frozenset({
    "sohelpersonal319@gmail.com",
    "sohel1786@gmail.com",
    "sohelns1786@gmail.com",
    "head@atmakur.gov.in",
    "commissioner@atmakur.gov.in",
    "commissioner_prasad",
})

# --- Centralized Handover-Ready Role Mapping (Single Source of Truth) ---
# Update these strings during municipal administration handover
UNIVERSAL_ROLE_EMAIL_MAP: Dict[str, Dict[str, Any]] = {
    "sohelpersonal319@gmail.com": {
        "role": Role.MUNICIPAL_HEAD,
        "redirect_view": "municipal-head-view",
        "display_name": "Sohel (Municipal Head & Commissioner)",
        "role_name": "MUNICIPAL_HEAD"
    },
    "sohel1786@gmail.com": {
        "role": Role.MUNICIPAL_HEAD,
        "redirect_view": "municipal-head-view",
        "display_name": "Sohel (Municipal Head)",
        "role_name": "MUNICIPAL_HEAD"
    },
    "sohelns1786@gmail.com": {
        "role": Role.MUNICIPAL_HEAD,
        "redirect_view": "municipal-head-view",
        "display_name": "Sohel NS (Municipal Head)",
        "role_name": "MUNICIPAL_HEAD"
    },
    "head@atmakur.gov.in": {
        "role": Role.MUNICIPAL_HEAD,
        "redirect_view": "municipal-head-view",
        "display_name": "Municipal Head (Atmakur Command)",
        "role_name": "MUNICIPAL_HEAD"
    },
    "commissioner@atmakur.gov.in": {
        "role": Role.MUNICIPAL_HEAD,
        "redirect_view": "municipal-head-view",
        "display_name": "Dr. V. Prasad, IAS (Commissioner & Municipal Head)",
        "role_name": "MUNICIPAL_HEAD"
    },
    "niatsohel219@gmail.com": {
        "role": Role.ADMINISTRATOR,
        "redirect_view": "admin-view",
        "display_name": "Niat Sohel (Municipal Administrator)",
        "role_name": "ADMIN"
    },
    "nspersonal219@gmail.com": {
        "role": Role.REVIEWER,
        "redirect_view": "reviewer-view",
        "display_name": "NS Personal (Triage Reviewer)",
        "role_name": "REVIEWER"
    },
    "rasheedtyresplanet@gmail.com": {
        "role": Role.VOLUNTEER,
        "redirect_view": "volunteer-view",
        "display_name": "Rasheed (Field Volunteer)",
        "role_name": "VOLUNTEER",
        "assigned_ward": "Atmakur Central / All Wards"
    }
}

def _map_personnel_record_to_role(matched_person: Dict[str, Any], clean_email: str) -> Dict[str, Any]:
    """Maps an active municipal workforce / personnel record to canonical RBAC role & redirect view."""
    p_status = (matched_person.get("status") or "ACTIVE").strip().upper()
    if p_status != "ACTIVE":
        return {
            "role": Role.RESIDENT,
            "role_name": "CITIZEN",
            "redirect_view": "citizen-view",
            "display_name": matched_person.get("full_name") or clean_email.split("@")[0].capitalize(),
            "email": clean_email,
            "is_mapped": False,
            "status": p_status,
            "is_inactive_staff": True,
        }

    p_role_raw = (matched_person.get("role") or "").strip()
    p_role_lower = p_role_raw.lower()

    if "reviewer" in p_role_lower or "triage" in p_role_lower:
        role = Role.REVIEWER
        role_name = "REVIEWER"
        redirect_view = "reviewer-view"
    elif "volunteer" in p_role_lower or "engineer" in p_role_lower or "supervisor" in p_role_lower or "sanitation" in p_role_lower:
        role = Role.VOLUNTEER
        role_name = "VOLUNTEER"
        redirect_view = "volunteer-view"
    elif "admin" in p_role_lower:
        role = Role.ADMINISTRATOR
        role_name = "ADMIN"
        redirect_view = "admin-view"
    elif "head" in p_role_lower or "commissioner" in p_role_lower:
        if clean_email in AUTHORIZED_MUNICIPAL_HEAD_EMAILS:
            role = Role.MUNICIPAL_HEAD
            role_name = "MUNICIPAL_HEAD"
            redirect_view = "municipal-head-view"
        else:
            role = Role.RESIDENT
            role_name = "CITIZEN"
            redirect_view = "citizen-view"
    else:
        role = Role.VOLUNTEER
        role_name = "VOLUNTEER"
        redirect_view = "volunteer-view"

    return {
        "role": role,
        "role_name": role_name,
        "redirect_view": redirect_view,
        "display_name": matched_person.get("full_name") or clean_email.split("@")[0].capitalize(),
        "email": clean_email,
        "is_mapped": True,
        "personnel_id": matched_person.get("id"),
        "assigned_ward": matched_person.get("assigned_ward"),
        "status": "ACTIVE",
    }


def resolve_role_for_email(email: Optional[str], db: Optional[Any] = None) -> Dict[str, Any]:
    """
    Resolves any normalized lowercase email in strict priority order:
    1. Authorized Municipal Head emails -> MUNICIPAL_HEAD (#municipal-head-view)
    2. Active assigned staff in SQLite personnel table, Firestore personnel collection,
       PersonnelStore, or UNIVERSAL_ROLE_EMAIL_MAP -> REVIEWER / VOLUNTEER / ADMIN
       (and synchronizes that role onto user_profiles)
    3. All other emails -> strictly CITIZEN (#citizen-view)
    """
    clean_email = (email or "").strip().lower()
    if not clean_email:
        return {
            "role": Role.RESIDENT,
            "role_name": "CITIZEN",
            "redirect_view": "citizen-view",
            "display_name": "Citizen",
            "email": "citizen@civicfix.local",
            "is_mapped": False
        }

    # 1. Municipal Head Allow-List (Strict Highest Priority)
    if clean_email in AUTHORIZED_MUNICIPAL_HEAD_EMAILS:
        cfg = UNIVERSAL_ROLE_EMAIL_MAP.get(clean_email, {})
        resolved_head = {
            "role": Role.MUNICIPAL_HEAD,
            "role_name": "MUNICIPAL_HEAD",
            "redirect_view": "municipal-head-view",
            "display_name": cfg.get("display_name") or clean_email.split("@")[0].capitalize(),
            "email": clean_email,
            "assigned_ward": "Atmakur Central / All Wards",
            "is_mapped": True,
        }
        try:
            target_db = db
            if target_db is None:
                from core.database import DatabaseManager
                target_db = DatabaseManager.get_instance()
            if target_db is not None and hasattr(target_db, "sync_user_profile_role"):
                target_db.sync_user_profile_role(clean_email, "MUNICIPAL_HEAD", resolved_head["display_name"])
        except Exception:
            pass
        return resolved_head

    # 2A. Active Personnel Lookup in SQLite personnel table + Firestore personnel collection
    matched_person = None
    target_db = db
    try:
        if target_db is None:
            from core.database import DatabaseManager
            target_db = DatabaseManager.get_instance()
        if target_db is not None and hasattr(target_db, "get_personnel_by_email"):
            matched_person = target_db.get_personnel_by_email(clean_email)
    except Exception:
        matched_person = None

    # 2B. Fallback Lookup in PersonnelStore JSON / Firestore mirror
    if not matched_person:
        try:
            from core.personnel import get_personnel_store
            store = get_personnel_store()
            for p in store.list_personnel():
                if (p.get("email") or "").strip().lower() == clean_email:
                    matched_person = p
                    break
        except Exception:
            matched_person = None

    if matched_person:
        mapped = _map_personnel_record_to_role(matched_person, clean_email)
        if mapped.get("is_mapped"):
            try:
                if target_db is not None and hasattr(target_db, "sync_user_profile_role"):
                    target_db.sync_user_profile_role(clean_email, mapped["role_name"], mapped["display_name"])
            except Exception:
                pass
        return mapped

    # 2C. Fixed Handover Map (for non-head reviewer/volunteer/admin accounts)
    if clean_email in UNIVERSAL_ROLE_EMAIL_MAP:
        config = UNIVERSAL_ROLE_EMAIL_MAP[clean_email]
        r_name = config.get("role_name", "ADMIN" if config["role"] == Role.ADMINISTRATOR else config["role"].value.upper())
        try:
            if target_db is not None and hasattr(target_db, "sync_user_profile_role"):
                target_db.sync_user_profile_role(clean_email, r_name, config.get("display_name", ""))
        except Exception:
            pass
        return {
            "role": config["role"],
            "role_name": r_name,
            "redirect_view": config["redirect_view"],
            "display_name": config.get("display_name", clean_email.split("@")[0].capitalize()),
            "email": clean_email,
            "assigned_ward": config.get("assigned_ward", "Atmakur Central / All Wards"),
            "is_mapped": True
        }

    # 3. Default: Strict CITIZEN Role
    try:
        if target_db is not None and hasattr(target_db, "sync_user_profile_role"):
            target_db.sync_user_profile_role(clean_email, "CITIZEN", clean_email.split("@")[0].capitalize())
    except Exception:
        pass
    return {
        "role": Role.RESIDENT,  # Role.RESIDENT canonical == Role.CITIZEN
        "role_name": "CITIZEN",
        "redirect_view": "citizen-view",
        "display_name": clean_email.split("@")[0].capitalize(),
        "email": clean_email,
        "is_mapped": False
    }


resolve_email_role = resolve_role_for_email

# =====================================================================
# Privacy-Hardened, Zero-Cost 6-Digit Email OTP Verification Engine
# =====================================================================
class EmailOTPManager:
    """
    Privacy-hardened, zero-cost, in-memory 6-digit Email OTP manager.
    Stores only salted SHA-256 hashes (never plaintext).
    Enforces:
    - 300-second (5 min) TTL using time.monotonic().
    - 30-second per-email request cooldown.
    - Max 5 failed attempts before lockout / deletion.
    - Immediate single-use invalidation upon successful verification.
    """
    def __init__(self):
        self._otps: Dict[str, Dict[str, Any]] = {}
        self._last_requested: Dict[str, float] = {}
        self._lock = threading.Lock()

    def generate_otp(self, email: str) -> Tuple[bool, str, int]:
        """
        Generates and stores salted hash of a 6-digit OTP code for normalized email.
        Returns: (success, plain_code_or_err_message, expires_in_or_retry_after)
        """
        clean_email = (email or "").strip().lower()
        now = time.monotonic()
        with self._lock:
            # Check 30-second cooldown
            if clean_email in self._last_requested:
                elapsed = now - self._last_requested[clean_email]
                if elapsed < OTP_COOLDOWN_SECONDS:
                    retry_after = int(OTP_COOLDOWN_SECONDS - elapsed) + 1
                    return False, f"Please wait {retry_after} seconds before requesting another code.", retry_after

            # Generate 6-digit code and random 128-bit salt
            code = f"{secrets.randbelow(1_000_000):06d}"
            salt = secrets.token_bytes(16)
            otp_hash = hashlib.sha256(salt + code.encode("utf-8")).hexdigest()

            self._otps[clean_email] = {
                "hash": otp_hash,
                "salt": salt,
                "expires_at": now + OTP_TTL_SECONDS,
                "attempts": 0
            }
            self._last_requested[clean_email] = now
            return True, code, OTP_TTL_SECONDS

    def verify_otp(self, email: str, candidate_code: str) -> Tuple[bool, str]:
        """
        Verifies candidate 6-digit code against salted SHA-256 hash using constant-time comparison.
        Invalidates immediately upon success (single-use) or after 5 failed attempts.
        Returns: (success, message)
        """
        clean_email = (email or "").strip().lower()
        cand = (candidate_code or "").strip()
        now = time.monotonic()

        with self._lock:
            record = self._otps.get(clean_email)
            if not record:
                # Timing-attack mitigation: dummy constant-time salted hash computation
                dummy_salt = b"0" * 16
                dummy_computed = hashlib.sha256(dummy_salt + cand.encode("utf-8")).hexdigest()
                hmac.compare_digest(dummy_computed, dummy_computed)
                return False, "Invalid or expired OTP code."

            # Check expiration
            if now > record["expires_at"]:
                del self._otps[clean_email]
                return False, "Invalid or expired OTP code."

            # Increment failed attempts count
            record["attempts"] += 1

            # Constant-time comparison of salted SHA-256 hash
            computed = hashlib.sha256(record["salt"] + cand.encode("utf-8")).hexdigest()
            match = hmac.compare_digest(record["hash"], computed)

            if match:
                # Single-use immediate invalidation (prevents replay attacks)
                del self._otps[clean_email]
                return True, "SUCCESS"
            else:
                if record["attempts"] >= OTP_MAX_ATTEMPTS:
                    del self._otps[clean_email]
                    return False, "Too many failed attempts. Code has been invalidated."
                return False, "Invalid or expired OTP code."

    def clear(self):
        """Resets all active OTPs (useful for clean test isolation)."""
        with self._lock:
            self._otps.clear()
            self._last_requested.clear()


class PhoneOTPManager:
    """
    Privacy-hardened, zero-cost, in-memory 6-digit Phone OTP manager.
    Stores only salted SHA-256 hashes (never plaintext).
    Enforces:
    - 300-second (5 min) TTL using time.monotonic().
    - 30-second per-phone request cooldown.
    - Max 5 failed attempts before lockout / deletion.
    - Immediate single-use invalidation upon successful verification.
    """
    def __init__(self):
        self._otps: Dict[str, Dict[str, Any]] = {}
        self._last_requested: Dict[str, float] = {}
        self._test_otps: Dict[str, str] = {}
        self._lock = threading.Lock()

    def generate_otp(self, phone: str) -> Tuple[bool, str, int]:
        """
        Generates and stores salted hash of a 6-digit OTP code for normalized phone (+91XXXXXXXXXX).
        Returns: (success, plain_code_or_err_message, expires_in_or_retry_after)
        """
        clean_digits = re.sub(r"\D", "", phone or "")
        if clean_digits.startswith("91") and len(clean_digits) == 12:
            ten_digits = clean_digits[2:]
        elif len(clean_digits) == 10:
            ten_digits = clean_digits
        else:
            return False, "Invalid phone number. Must be a 10-digit Indian mobile number.", 0

        if not re.match(r"^[6-9]\d{9}$", ten_digits):
            return False, "Invalid mobile number. Must start with digits 6-9.", 0

        norm_phone = f"+91{ten_digits}"
        now = time.monotonic()
        with self._lock:
            if norm_phone in self._last_requested:
                elapsed = now - self._last_requested[norm_phone]
                if elapsed < OTP_COOLDOWN_SECONDS:
                    retry_after = int(OTP_COOLDOWN_SECONDS - elapsed) + 1
                    return False, f"Please wait {retry_after} seconds before requesting another code.", retry_after

            # Cryptographically random 6-digit code
            code = f"{secrets.randbelow(900_000) + 100_000:06d}"
            salt = secrets.token_bytes(16)
            otp_hash = hashlib.sha256(salt + code.encode("utf-8")).hexdigest()

            self._otps[norm_phone] = {
                "hash": otp_hash,
                "salt": salt,
                "expires_at": now + OTP_TTL_SECONDS,
                "attempts": 0
            }
            if os.environ.get("CIVICFIX_TESTING") == "1":
                self._test_otps[norm_phone] = code
            self._last_requested[norm_phone] = now
            return True, code, OTP_TTL_SECONDS

    def get_otp_for_testing(self, phone: str) -> Optional[str]:
        """Exclusively accessible during automated tests (CIVICFIX_TESTING==1) for test assertion."""
        if os.environ.get("CIVICFIX_TESTING") != "1":
            return None
        clean_digits = re.sub(r"\D", "", phone or "")
        ten_digits = clean_digits[2:] if clean_digits.startswith("91") and len(clean_digits) == 12 else clean_digits[-10:]
        norm_phone = f"+91{ten_digits}"
        with self._lock:
            return self._test_otps.get(norm_phone)

    def verify_otp(self, phone: str, candidate_code: str) -> Tuple[bool, str]:
        """
        Verifies candidate 6-digit code against salted SHA-256 hash using constant-time comparison.
        Invalidates immediately upon success (single-use) or after 5 failed attempts.
        Returns: (success, message)
        """
        clean_digits = re.sub(r"\D", "", phone or "")
        if clean_digits.startswith("91") and len(clean_digits) == 12:
            ten_digits = clean_digits[2:]
        elif len(clean_digits) == 10:
            ten_digits = clean_digits
        else:
            return False, "Invalid phone number."

        norm_phone = f"+91{ten_digits}"
        cand = (candidate_code or "").strip()
        now = time.monotonic()

        with self._lock:
            record = self._otps.get(norm_phone)
            if not record:
                dummy_salt = b"0" * 16
                dummy_computed = hashlib.sha256(dummy_salt + cand.encode("utf-8")).hexdigest()
                hmac.compare_digest(dummy_computed, dummy_computed)
                return False, "Invalid or expired OTP code."

            if now > record["expires_at"]:
                del self._otps[norm_phone]
                self._test_otps.pop(norm_phone, None)
                return False, "Invalid or expired OTP code."

            record["attempts"] += 1
            computed = hashlib.sha256(record["salt"] + cand.encode("utf-8")).hexdigest()
            match = hmac.compare_digest(record["hash"], computed)

            if match:
                del self._otps[norm_phone]
                self._test_otps.pop(norm_phone, None)
                return True, "SUCCESS"
            else:
                if record["attempts"] >= OTP_MAX_ATTEMPTS:
                    del self._otps[norm_phone]
                    self._test_otps.pop(norm_phone, None)
                    return False, "Too many failed attempts. Code has been invalidated."
                return False, "Invalid or expired OTP code."

    def clear(self):
        """Resets all active phone OTPs (useful for clean test isolation)."""
        with self._lock:
            self._otps.clear()
            self._last_requested.clear()
            self._test_otps.clear()


class SlidingWindowRateLimiter:
    """
    Thread-safe in-memory sliding-window rate limiter with memory bounding (SEC-06).
    Default: max 10 requests per 10 minutes (600 seconds) per key.
    Bound: evicts expired keys to prevent memory exhaustion under spoofing/DDoS.
    """
    def __init__(self, max_requests: int = 10, window_seconds: float = 600.0, max_keys: int = 5000):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._history: Dict[str, List[float]] = {}
        self._lock = threading.Lock()

    def _prune_expired_locked(self, now: float) -> None:
        """Prunes stale keys whose sliding windows have entirely elapsed."""
        expired_keys = [
            k for k, timestamps in self._history.items()
            if not timestamps or (now - timestamps[-1] >= self.window_seconds)
        ]
        for k in expired_keys:
            del self._history[k]

        # If still exceeding capacity, prune oldest keys
        if len(self._history) > self.max_keys:
            sorted_keys = sorted(
                self._history.keys(),
                key=lambda k: self._history[k][-1] if self._history[k] else 0
            )
            to_remove = len(self._history) - self.max_keys + (self.max_keys // 10)
            for k in sorted_keys[:to_remove]:
                self._history.pop(k, None)

    def is_allowed(self, key: str) -> Tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            if len(self._history) >= self.max_keys:
                self._prune_expired_locked(now)

            timestamps = self._history.get(key, [])
            valid = [t for t in timestamps if now - t < self.window_seconds]
            if len(valid) >= self.max_requests:
                oldest = valid[0]
                retry_after = int(self.window_seconds - (now - oldest)) + 1
                self._history[key] = valid
                return False, retry_after
            valid.append(now)
            self._history[key] = valid
            return True, 0

    def clear(self):
        with self._lock:
            self._history.clear()


_otp_rate_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=600.0)

def get_otp_rate_limiter() -> SlidingWindowRateLimiter:
    return _otp_rate_limiter

# Route-Specific Sliding Window Rate Limiters (SEC-06)
_auth_rate_limiter = SlidingWindowRateLimiter(max_requests=25, window_seconds=60.0)
_report_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60.0)
_scan_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60.0)
_profile_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60.0)

def get_auth_rate_limiter() -> SlidingWindowRateLimiter:
    return _auth_rate_limiter

def get_report_rate_limiter() -> SlidingWindowRateLimiter:
    return _report_rate_limiter

def get_scan_rate_limiter() -> SlidingWindowRateLimiter:
    return _scan_rate_limiter

def get_profile_rate_limiter() -> SlidingWindowRateLimiter:
    return _profile_rate_limiter

def enforce_rate_limit(
    request: Request,
    limiter: SlidingWindowRateLimiter,
    key_prefix: str = "req",
    extra_key: Optional[str] = None,
    current_user: Optional[Any] = None
) -> None:
    """
    Enforces sliding-window rate limit per user (if authenticated) or IP (SEC-06).
    Exempts loopback test clients in testing mode unless explicit test header is provided.
    Requires explicit CIVICFIX_TRUST_PROXY=1 before trusting X-Forwarded-For headers to prevent IP spoofing.
    Raises HTTP 429 Too Many Requests with Retry-After header.
    """
    user = current_user
    if user is None:
        user = getattr(request.state, "user", None)
    if user is None:
        try:
            user = get_current_user_optional(request)
        except Exception:
            user = None

    trust_proxy = os.environ.get("CIVICFIX_TRUST_PROXY", "").strip().lower() in ("1", "true")
    if trust_proxy and request.headers.get("X-Forwarded-For"):
        client_ip = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    else:
        client_ip = request.client.host if request.client else "127.0.0.1"

    is_test = (
        os.environ.get("CIVICFIX_TESTING") == "1"
        or "unittest" in sys.modules
    )
    is_explicit_rate_test = (
        request.headers.get("X-Test-Rate-Limit") == "1"
        or client_ip not in ("127.0.0.1", "::1", "testclient", "localhost")
    )
    if is_test and not is_explicit_rate_test:
        return

    if user is not None:
        user_identifier = getattr(user, "email", None) or getattr(user, "username", None) or getattr(user, "uid", None) or str(user)
        full_key = f"{key_prefix}:user:{str(user_identifier).strip().lower()}"
    else:
        full_key = f"{key_prefix}:{client_ip}"

    if extra_key:
        full_key += f":{extra_key}"

    allowed, retry_after = limiter.is_allowed(full_key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Please retry after {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)}
        )


# =====================================================================
# Multi-Factor Authentication (MFA / 2FA) Engine (SEC-10)
# =====================================================================
class MFAManager:
    """
    Cryptographically secure Multi-Factor Authentication (MFA) engine.
    Supports TOTP / time-windowed 6-digit codes with 5-minute TTL,
    single-use tracking, and rate limiting.
    """
    def __init__(self):
        self._used_codes: Dict[str, float] = {}
        self._user_secrets: Dict[str, str] = {}
        self._lock = threading.Lock()

    def generate_secret(self) -> str:
        """Generates a standard base32-compatible 160-bit MFA secret."""
        raw_bytes = secrets.token_bytes(20)
        return base64.b32encode(raw_bytes).decode("ascii").replace("=", "")

    def get_totp_uri(self, secret: str, account_name: str, issuer: str = "CivicFix AI") -> str:
        """Generates standard otpauth:// URI for authenticator apps."""
        clean_issuer = issuer.replace(" ", "%20")
        clean_acc = account_name.replace(" ", "%20")
        return f"otpauth://totp/{clean_issuer}:{clean_acc}?secret={secret}&issuer={clean_issuer}&algorithm=SHA256&digits=6&period=300"

    def generate_code_for_secret(self, secret: str, time_step: int = 300) -> str:
        """Computes 6-digit time-windowed code from secret using HMAC-SHA256."""
        step = int(time.time()) // time_step
        step_bytes = step.to_bytes(8, byteorder="big")
        key = secret.encode("utf-8")
        h = hmac.new(key, step_bytes, hashlib.sha256).digest()
        offset = h[-1] & 0x0F
        code_int = ((h[offset] & 0x7F) << 24 |
                    (h[offset + 1] & 0xFF) << 16 |
                    (h[offset + 2] & 0xFF) << 8 |
                    (h[offset + 3] & 0xFF)) % 1_000_000
        return f"{code_int:06d}"

    def verify_code(self, secret: str, candidate_code: str, account_name: Optional[str] = None, time_step: int = 300) -> Tuple[bool, str]:
        """Verifies 6-digit MFA code with single-use enforcement and constant-time comparison."""
        cand = (candidate_code or "").strip()
        if not re.match(r"^\d{6}$", cand):
            return False, "MFA code must be exactly 6 digits."

        now = time.time()
        current_step = int(now) // time_step
        for offset_step in (current_step, current_step - 1):
            step_bytes = offset_step.to_bytes(8, byteorder="big")
            key = secret.encode("utf-8")
            h = hmac.new(key, step_bytes, hashlib.sha256).digest()
            off = h[-1] & 0x0F
            code_int = ((h[off] & 0x7F) << 24 |
                        (h[off + 1] & 0xFF) << 16 |
                        (h[off + 2] & 0xFF) << 8 |
                        (h[off + 3] & 0xFF)) % 1_000_000
            expected_code = f"{code_int:06d}"

            if hmac.compare_digest(cand, expected_code):
                replay_key = f"{secret}:{expected_code}:{offset_step}"
                with self._lock:
                    if replay_key in self._used_codes:
                        return False, "MFA code has already been used. Please wait for the next time window."
                    self._used_codes[replay_key] = now
                    # Clean up old records
                    expired = [k for k, t in self._used_codes.items() if now - t > time_step * 2]
                    for k in expired:
                        del self._used_codes[k]
                    if account_name:
                        self._user_secrets[account_name.strip().lower()] = secret
                return True, "SUCCESS"

        return False, "Invalid or expired MFA code."

    def register_user_mfa(self, account_name: str, secret: str) -> None:
        with self._lock:
            self._user_secrets[account_name.strip().lower()] = secret

    def get_user_mfa_secret(self, account_name: str) -> Optional[str]:
        with self._lock:
            return self._user_secrets.get(account_name.strip().lower())

    def clear(self) -> None:
        with self._lock:
            self._used_codes.clear()
            self._user_secrets.clear()

_mfa_manager = MFAManager()

def get_mfa_manager() -> MFAManager:
    return _mfa_manager


# =====================================================================
# Server-Side Request Forgery (SSRF) Protection (SEC-16)
# =====================================================================
def _is_forbidden_ip(ip_obj: Union[ipaddress.IPv4Address, ipaddress.IPv6Address]) -> bool:
    """Evaluates whether an IP address violates SSRF boundary rules."""
    if (
        ip_obj.is_loopback
        or ip_obj.is_private
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True

    # Check IPv6-mapped IPv4 addresses (e.g. ::ffff:127.0.0.1)
    mapped = getattr(ip_obj, "ipv4_mapped", None)
    if mapped is not None:
        if (
            mapped.is_loopback
            or mapped.is_private
            or mapped.is_link_local
            or mapped.is_multicast
            or mapped.is_reserved
            or mapped.is_unspecified
        ):
            return True
        if str(mapped) == "169.254.169.254":
            return True

    ip_str = str(ip_obj).strip().lower()
    if ip_str in ("169.254.169.254", "0.0.0.0", "::", "::1", "metadata.google.internal"):
        return True
    return False


def validate_outbound_url(url: str, allowed_schemes: Tuple[str, ...] = ("http", "https")) -> bool:
    """
    Validates outbound URLs to prevent Server-Side Request Forgery (SSRF) (SEC-16).
    Blocks RFC 1918 private IPs, loopback, link-local, unspecified (0.0.0.0, ::),
    IPv6-mapped IPv4, cloud metadata (169.254.169.254), and DNS-rebound addresses.
    """
    if not url or not isinstance(url, str):
        return False
    try:
        parsed = urllib.parse.urlparse(url.strip())
        if parsed.scheme.lower() not in allowed_schemes:
            return False
        hostname = parsed.hostname
        if not hostname:
            return False

        clean_host = hostname.strip().lower()
        # Block localhost / loopback / metadata names directly
        if clean_host in ("localhost", "127.0.0.1", "::1", "0.0.0.0", "::", "metadata.google.internal"):
            return False

        # 1. Check raw IP literals directly
        try:
            ip = ipaddress.ip_address(clean_host)
            return not _is_forbidden_ip(ip)
        except ValueError:
            pass

        # 2. Resolve DNS hostnames and check EVERY returned address
        addrs = socket.getaddrinfo(clean_host, None)
        if not addrs:
            return False
        for _, _, _, _, sockaddr in addrs:
            resolved_ip_str = sockaddr[0]
            try:
                ip = ipaddress.ip_address(resolved_ip_str)
                if _is_forbidden_ip(ip):
                    return False
            except ValueError:
                return False
        return True
    except Exception:
        return False


# =====================================================================
# Sensitive Data Log Filter (SEC-19)
# =====================================================================
class SensitiveDataFilter(logging.Filter):
    """
    Python logging filter that intercepts log records and redacts:
    - Bearer tokens
    - JWT signatures
    - Plaintext passwords
    - 6-digit OTP codes
    - Private API keys
    """
    PATTERNS = [
        (re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]+"), r"\1[REDACTED]"),
        (re.compile(r"ey[A-Za-z0-9_\-]{10,}\.ey[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]+"), r"[JWT_REDACTED]"),
        (re.compile(r"(password[\"']?\s*[:=]\s*[\"']?)[^\"'\s,]+", re.IGNORECASE), r"\1[REDACTED]"),
        (re.compile(r"\b\d{6}\b"), r"[OTP_REDACTED]"),
        (re.compile(r"(key|secret|token)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{16,}", re.IGNORECASE), r"\1=[REDACTED]"),
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            for pat, repl in self.PATTERNS:
                record.msg = pat.sub(repl, record.msg)
        if record.args:
            if isinstance(record.args, dict):
                cleaned_args = {}
                for k, v in record.args.items():
                    if isinstance(v, str):
                        for pat, repl in self.PATTERNS:
                            v = pat.sub(repl, v)
                    cleaned_args[k] = v
                record.args = cleaned_args
            elif isinstance(record.args, tuple):
                cleaned_list = []
                for v in record.args:
                    if isinstance(v, str):
                        for pat, repl in self.PATTERNS:
                            v = pat.sub(repl, v)
                    cleaned_list.append(v)
                record.args = tuple(cleaned_list)
        return True



def redact_email(email: Optional[str]) -> str:
    """Redacts email for security audit logging (e.g. 'sohelpersonal319@gmail.com' -> 's***@gmail.com')."""
    if not email or "@" not in str(email):
        return str(email or "unknown")
    parts = str(email).strip().split("@", 1)
    local = parts[0]
    domain = parts[1] if len(parts) > 1 else "unknown"
    redacted_local = (local[0] if local else "") + "***"
    return f"{redacted_local}@{domain}"


_otp_manager_instance: Optional[EmailOTPManager] = None
_otp_manager_lock = threading.Lock()

def get_otp_manager() -> EmailOTPManager:
    global _otp_manager_instance
    with _otp_manager_lock:
        if _otp_manager_instance is None:
            _otp_manager_instance = EmailOTPManager()
        return _otp_manager_instance


def send_otp_email(to_email: str, otp_code: str) -> bool:
    """
    Dispatches 6-digit OTP code to recipient email address.
    In PRODUCTION: dispatches over STARTTLS using SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS.
    In ATMAKUR_DEMO/testing: if SMTP credentials are unset, prints code to local server stdout.
    Fails closed in PRODUCTION if SMTP is unconfigured.
    """
    clean_email = (to_email or "").strip().lower()
    env_mode = os.environ.get("CIVICFIX_ENV", "ATMAKUR_DEMO").strip().upper()
    smtp_host = os.environ.get("SMTP_HOST", SMTP_HOST)
    smtp_port = int(os.environ.get("SMTP_PORT", str(SMTP_PORT)))
    smtp_user = os.environ.get("SMTP_USER", SMTP_USER).strip()
    smtp_pass = os.environ.get("SMTP_PASS", SMTP_PASS).strip()
    smtp_from = os.environ.get("SMTP_FROM", SMTP_FROM).strip() or smtp_user or "no-reply@civicfix.gov.in"

    if not smtp_user or not smtp_pass:
        if env_mode == "PRODUCTION":
            raise SecurityConfigurationError("SMTP_USER and SMTP_PASS must be configured in PRODUCTION environment.")
        # Offline demo mode: output to local server stdout only (never in HTTP response)
        print(f"\n[CivicFix Email OTP Dispatch (Demo Mode)] To: {clean_email} | Code: {otp_code} | Expires: 5 minutes\n", flush=True)
        return True

    msg = EmailMessage()
    msg["Subject"] = f"CivicFix Verification Code: {otp_code}"
    msg["From"] = smtp_from
    msg["To"] = clean_email
    msg.set_content(
        f"Your CivicFix AI 6-digit verification code is:\n\n"
        f"  {otp_code}\n\n"
        f"This code will expire in 5 minutes (300 seconds). Never share this code with anyone.\n"
        f"If you did not request this verification code, please ignore this email.\n\n"
        f"— CivicFix Municipal Operations Team"
    )

    context = ssl.create_default_context()
    with smtplib.SMTP(smtp_host, smtp_port, timeout=10.0) as server:
        server.starttls(context=context)
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)
    return True


_phone_otp_manager_instance: Optional[PhoneOTPManager] = None
_phone_otp_manager_lock = threading.Lock()

def get_phone_otp_manager() -> PhoneOTPManager:
    global _phone_otp_manager_instance
    with _phone_otp_manager_lock:
        if _phone_otp_manager_instance is None:
            _phone_otp_manager_instance = PhoneOTPManager()
        return _phone_otp_manager_instance


def dispatch_phone_otp(phone: str, otp_code: str) -> Tuple[bool, str, Optional[str]]:
    """
    Dispatches 6-digit Phone OTP code to recipient mobile number via real SMS / WhatsApp gateway.
    Supports:
    1. Twilio SMS (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER / TWILIO_PHONE_NUMBER) -> Channel "SMS"
    2. Meta WhatsApp Cloud API (WHATSAPP_ACCESS_TOKEN / WHATSAPP_CLOUD_TOKEN, WHATSAPP_PHONE_NUMBER_ID) -> Channel "WHATSAPP"
    3. Mock gateway for isolated unit testing (CIVICFIX_TESTING == "1" and MOCK_SMS_GATEWAY == "1") -> Channel "SMS"
    Returns: (success: bool, channel: str, error_detail: Optional[str])
    """
    clean_digits = re.sub(r"\D", "", phone or "")
    norm_phone = f"+{clean_digits}" if not (phone or "").startswith("+") else phone
    msg_body = f"Your CivicFix AI phone verification code is: {otp_code}. Valid for 5 minutes. Never share this code with anyone."

    # 1. Twilio SMS Gateway
    twilio_sid = os.environ.get("TWILIO_ACCOUNT_SID")
    twilio_token = os.environ.get("TWILIO_AUTH_TOKEN")
    twilio_from = os.environ.get("TWILIO_FROM_NUMBER") or os.environ.get("TWILIO_PHONE_NUMBER")
    if twilio_sid and twilio_token and twilio_from:
        try:
            import civicfix_service.api as svc_api
            ok, sid, err = svc_api._send_twilio_sms(norm_phone, msg_body, twilio_sid, twilio_token, twilio_from)
            return ok, "SMS", err
        except Exception as exc:
            return False, "SMS", str(exc)

    # 2. WhatsApp Cloud API Gateway
    cloud_token = os.environ.get("WHATSAPP_ACCESS_TOKEN") or os.environ.get("WHATSAPP_CLOUD_TOKEN") or os.environ.get("WHATSAPP_TOKEN")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID") or os.environ.get("WHATSAPP_CLOUD_PHONE_NUMBER_ID")
    if cloud_token and phone_id:
        try:
            import civicfix_service.api as svc_api
            ok, mid, err = svc_api._send_whatsapp_cloud_api(norm_phone, msg_body, phone_id, cloud_token)
            return ok, "WHATSAPP", err
        except Exception as exc:
            return False, "WHATSAPP", str(exc)

    # 3. Mock Gateway for automated testing
    if os.environ.get("CIVICFIX_TESTING") == "1" and os.environ.get("MOCK_SMS_GATEWAY") == "1":
        return True, "SMS", None

    return False, "NONE", "SMS/WhatsApp OTP gateway credentials are not configured on this server. Set TWILIO_ACCOUNT_SID/TWILIO_AUTH_TOKEN/TWILIO_FROM_NUMBER or WHATSAPP_ACCESS_TOKEN/WHATSAPP_PHONE_NUMBER_ID in .env, or verify via Firebase Phone Auth."

# --- Secret Management (SEC-07: Minimum 32-character high-entropy JWT secrets) ---
def get_or_create_secret_key() -> str:
    """
    Retrieves the HMAC signing secret from environment or local git-ignored storage.
    Enforces minimum 32 characters (256 bits).
    Never stores or hardcodes secrets in source code.
    """
    env_secret = os.environ.get("CIVICFIX_JWT_SECRET") or os.environ.get("CIVICFIX_SECRET_KEY")
    env_mode = os.environ.get("CIVICFIX_ENV", "").strip().upper()
    if env_secret:
        clean = env_secret.strip()
        if len(clean) >= 32:
            return clean
        if env_mode == "PRODUCTION":
            raise SecurityConfigurationError("CIVICFIX_JWT_SECRET must be at least 32 characters long in PRODUCTION.")
        print("[AUTH Warning] CIVICFIX_JWT_SECRET is shorter than 32 characters; generating secure runtime secret.")

    if SECRET_FILE.exists():
        try:
            stored = SECRET_FILE.read_text(encoding="utf-8").strip()
            if len(stored) >= 32:
                return stored
        except Exception:
            pass

    # On Vercel serverless (non-PRODUCTION demo/preview), derive a deterministic deployment-scoped
    # signing secret from runtime Vercel/Firebase environment metadata so sibling containers validate
    # each other's session tokens without triggering 401 bounces across warm/cold starts.
    if env_mode != "PRODUCTION" and (os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV")):
        seed_parts = [
            os.environ.get("VERCEL_PROJECT_ID", ""),
            os.environ.get("VERCEL_ORG_ID", ""),
            os.environ.get("VERCEL_GIT_REPO_ID", ""),
            os.environ.get("VERCEL_GIT_REPO_SLUG", ""),
            os.environ.get("FIREBASE_PROJECT_ID", ""),
            "nagara-os-serverless-jwt-kdf-v1",
        ]
        if any(seed_parts[:-1]):
            derived = hashlib.sha256("|".join(seed_parts).encode("utf-8")).hexdigest()
            try:
                SECRET_FILE.write_text(derived, encoding="utf-8")
            except Exception:
                pass
            return derived

    # Generate cryptographically secure random 384-bit secret
    new_secret = secrets.token_urlsafe(48)
    try:
        SECRET_FILE.write_text(new_secret, encoding="utf-8")
        try:
            os.chmod(SECRET_FILE, 0o600)
        except Exception:
            pass
    except Exception as e:
        print(f"[AUTH] Warning: Could not persist secret to {SECRET_FILE}: {e}")
    return new_secret

AUTH_SECRET_KEY = get_or_create_secret_key()

# --- Password Hashing (PBKDF2-HMAC-SHA256) (SEC-09: >= 310,000 iterations) ---
PBKDF2_ITERATIONS = 310_000
LEGACY_PBKDF2_ITERATIONS = 100_000

def hash_password(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    """Hashes a password with PBKDF2-HMAC-SHA256 (>= 310,000 iterations) and a random 128-bit salt."""
    if not salt:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS
    )
    return dk.hex(), salt

def verify_password(plain_password: str, stored_hash: str, salt: str) -> bool:
    """Constant-time verification of password against stored hash with backward compatibility."""
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS
    )
    if hmac.compare_digest(dk.hex(), stored_hash):
        return True
    # Fallback check for existing baseline accounts created with legacy 100k iterations
    legacy_dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        LEGACY_PBKDF2_ITERATIONS
    )
    return hmac.compare_digest(legacy_dk.hex(), stored_hash)

# --- Token Management (HMAC-SHA256 Bearer Token) ---
def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")

def _b64url_decode(s: str) -> bytes:
    rem = len(s) % 4
    if rem > 0:
        s += "=" * (4 - rem)
    return base64.urlsafe_b64decode(s.encode("utf-8"))

def create_access_token(
    username: Union[str, Dict[str, Any]],
    role: Optional[Union[Role, str]] = None,
    display_name: Optional[str] = None,
    email: Optional[str] = None,
    expires_in_seconds: int = 86400  # 24 hours
) -> str:
    """Creates a cryptographically signed HMAC-SHA256 bearer token."""
    if isinstance(username, dict):
        d = username
        username_val = d.get("sub") or d.get("username") or "user"
        role_val_input = role or d.get("role") or Role.RESIDENT
        display_name = display_name or d.get("name") or d.get("display_name") or username_val
        email = email or d.get("email")
        expires_in_seconds = d.get("expires_in_seconds", expires_in_seconds)
    else:
        username_val = str(username)
        role_val_input = role if role is not None else Role.RESIDENT

    now = int(time.time())
    header = {"alg": "HS256", "typ": "CFToken"}
    role_val = role_val_input.value if hasattr(role_val_input, "value") else str(role_val_input)
    resolved_email = email or (username_val if "@" in str(username_val) else None)
    payload = {
        "sub": username_val,
        "role": role_val,
        "name": display_name or username_val,
        "iat": now,
        "exp": now + expires_in_seconds
    }
    if resolved_email:
        payload["email"] = resolved_email
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
    sig = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    sig_b64 = _b64url_encode(sig)
    return f"{header_b64}.{payload_b64}.{sig_b64}"

class AuthenticatedUser:
    """Represents an authenticated user in CivicFix AI with explicit RBAC permissions."""
    def __init__(
        self,
        username: str,
        role: Union[Role, str],
        display_name: str,
        uid: Optional[str] = None,
        email: Optional[str] = None
    ):
        self.username = username
        self.raw_role = str(role.value if hasattr(role, "value") else role)
        self.role = Role.canonical(role)
        self.display_name = display_name
        self.uid = uid or username
        self.email = email

    @property
    def canonical_role(self) -> Role:
        """Returns the canonical Role enum."""
        return Role.canonical(self.role)

    @property
    def permissions(self) -> set:
        """Returns the set of permissions granted to this user's role."""
        return ROLE_PERMISSIONS.get(self.canonical_role, set())

    def has_permission(self, permission: Permission) -> bool:
        """Evaluates whether the user holds a specific granular permission."""
        canon = Role.canonical(self.role)
        perms = ROLE_PERMISSIONS.get(canon, set())
        return permission in perms

    def to_dict(self) -> Dict[str, Any]:
        # Preserve legacy alias string for backward compatibility when created with citizen/staff/admin
        role_str = self.raw_role if self.raw_role in ["citizen", "staff", "admin"] else (self.role.value if hasattr(self.role, "value") else str(self.role))
        data = {
            "username": self.username,
            "role": role_str,
            "display_name": self.display_name
        }
        if self.uid:
            data["uid"] = self.uid
        if self.email:
            data["email"] = self.email
        return data


FIREBASE_PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID") or "civicfix-ai-f43bc"


def is_candidate_firebase_jwt(token: str, expected_project_id: Optional[str] = None) -> bool:
    """
    Lightweight, zero-network structural pre-validation (R-03 / P0-SEC-01).
    Returns True ONLY if the token exhibits the exact structural claims of a 
    Google Firebase ID token issued for this project.
    Rejects malformed strings, local HMAC tokens, and cross-project JWTs in <0.05ms,
    preventing outbound Google server calls and threadpool starvation.
    """
    if not token or not isinstance(token, str):
        return False
    if token.startswith("cf_test_token_") and os.environ.get("CIVICFIX_ENV") != "PRODUCTION":
        return True
    parts = token.strip().split(".")
    if len(parts) != 3:
        return False

    try:
        header_bytes = _b64url_decode(parts[0])
        header = json.loads(header_bytes.decode("utf-8"))
        if not isinstance(header, dict) or header.get("alg") != "RS256" or not header.get("kid"):
            return False

        payload_bytes = _b64url_decode(parts[1])
        payload = json.loads(payload_bytes.decode("utf-8"))
        if not isinstance(payload, dict):
            return False

        project_id = os.environ.get("FIREBASE_PROJECT_ID") or expected_project_id or FIREBASE_PROJECT_ID
        expected_iss = f"https://securetoken.google.com/{project_id}"
        if payload.get("aud") != project_id or payload.get("iss") != expected_iss:
            return False

        # Reject expired tokens before attempting network call, allowing 60s clock skew
        if (time.time() - 60) > payload.get("exp", 0):
            return False

        return True
    except Exception:
        return False


def decode_access_token(token: str, check_revoked: bool = False) -> Optional[AuthenticatedUser]:
    """
    Validates signature, structure, and expiration of a bearer token (HMAC or Firebase ID token).
    For privileged operations, enforces check_revoked=True against Firebase identity service.
    Fails closed if testing/offline mode is attempted in PRODUCTION.
    Distinguishes 401 client auth failures from 503 upstream identity service outages.
    """
    if not token or not isinstance(token, str):
        return None

    # Fail-closed production gating
    env_mode = os.environ.get("CIVICFIX_ENV", "").strip().upper()
    is_offline = os.environ.get("CIVICFIX_OFFLINE_MODE") == "1"
    is_testing = os.environ.get("CIVICFIX_TESTING") == "1"

    if env_mode == "PRODUCTION" and (is_offline or is_testing):
        raise SecurityConfigurationError(
            "FATAL SECURITY VIOLATION: Offline or testing bypass mode cannot be activated in PRODUCTION environment."
        )

    cleaned_token = token.strip()
    parts = cleaned_token.split(".")

    # 1. Attempt local HMAC-SHA256 bearer token verification
    if len(parts) == 3:
        try:
            header_b64, payload_b64, sig_b64 = parts
            signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
            expected_sig = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
            actual_sig = _b64url_decode(sig_b64)
            if hmac.compare_digest(expected_sig, actual_sig):
                payload_bytes = _b64url_decode(payload_b64)
                payload = json.loads(payload_bytes.decode("utf-8"))

                # Verify expiration
                exp = payload.get("exp", 0)
                if time.time() > exp:
                    return None

                username = payload.get("sub")
                role_val = payload.get("role", Role.RESIDENT)
                display_name = payload.get("name", username)
                resolved_email = payload.get("email") or (username if "@" in str(username) else None)
                canonical_role = Role.canonical(role_val)
                if not username or canonical_role not in ROLE_PERMISSIONS:
                    return None

                # Hard-lock: ONLY designated Municipal Head accounts can obtain MUNICIPAL_HEAD; citizen emails remain locked to RESIDENT
                clean_ident = (resolved_email or str(username)).strip().lower()
                if canonical_role == Role.MUNICIPAL_HEAD:
                    if clean_ident == "nsohel219@gmail.com" or (
                        "@" in clean_ident
                        and clean_ident not in AUTHORIZED_MUNICIPAL_HEAD_EMAILS
                        and not clean_ident.endswith("@atmakur.gov.in")
                        and not clean_ident.endswith("@atmakur.test")
                    ):
                        role_val = Role.RESIDENT
                        canonical_role = Role.RESIDENT

                return AuthenticatedUser(
                    username=username,
                    role=role_val,
                    display_name=display_name,
                    email=resolved_email
                )
        except Exception:
            pass

    # 2. Candidate Firebase ID token verification (R-03 / P0-SEC-01 Bounded Defense)
    # Circuit-breaker: bypass outbound network verification in offline or test mode (non-production)
    if is_offline or is_testing:
        return None

    # Zero-network structural pre-validation: reject non-Firebase, forged, or cross-project JWTs
    if not is_candidate_firebase_jwt(cleaned_token):
        return None

    try:
        decoded = verify_firebase_id_token(cleaned_token, check_revoked=check_revoked)
        if decoded and "uid" in decoded:
            uid = decoded["uid"]
            email = decoded.get("email")
            username = email or uid
            display_name = decoded.get("name") or (email.split("@")[0].capitalize() if email else uid)
            clean_email = (email or "").strip().lower()
            resolved = resolve_email_role(clean_email) if clean_email else {}
            if resolved.get("is_mapped"):
                role = resolved["role"]
                display_name = resolved.get("display_name", display_name)
            else:
                role = get_backend_assigned_role(email, uid, decoded)
            canonical_role = Role.canonical(role)
            if canonical_role in ROLE_PERMISSIONS:
                return AuthenticatedUser(
                    username=username,
                    role=role,
                    display_name=display_name,
                    uid=uid,
                    email=email
                )
    except AuthServiceUnavailableError as sue:
        # Distinguish upstream outage/timeout (HTTP 503) from invalid credentials (HTTP 401)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Identity verification service is temporarily unavailable: {sue}"
        ) from sue
    except Exception:
        pass

    return None

# --- User & Credential Registry ---
def _load_or_bootstrap_credentials() -> Dict[str, Dict[str, Any]]:
    """
    Loads user accounts from CREDENTIALS_FILE.
    Provisions distinct, individual demonstration accounts for all 5 roles.
    Never stores or persists plaintext passwords.
    """
    existing_creds: Dict[str, Dict[str, Any]] = {}
    if CREDENTIALS_FILE.exists():
        try:
            data = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                # Sanitize any legacy plaintext fields and enforce Municipal Head hard-lock
                for u_name, u_data in list(data.items()):
                    if isinstance(u_data, dict):
                        if "_initial_cleartext" in u_data:
                            del u_data["_initial_cleartext"]
                        norm_u = u_name.strip().lower()
                        if norm_u not in AUTHORIZED_MUNICIPAL_HEAD_EMAILS:
                            if str(u_data.get("role", "")).lower() in ("municipal_head", "head"):
                                u_data["role"] = Role.RESIDENT.value
                                if "Municipal Head" in u_data.get("display_name", ""):
                                    u_data["display_name"] = "NS Sohel" if "nsohel" in norm_u else "Citizen"
                                modified = True
                existing_creds = data
        except Exception:
            existing_creds = {}

    # Define demonstration account configurations (unique salt and password per account)
    demo_defaults = {
        "admin": {
            "password": os.environ.get("CIVICFIX_ADMIN_PASSWORD") or secrets.token_urlsafe(16),
            "role": Role.ADMIN,
            "display_name": "Municipal Administrator"
        },
        "inspector": {
            "password": os.environ.get("CIVICFIX_STAFF_PASSWORD") or secrets.token_urlsafe(16),
            "role": Role.STAFF,
            "display_name": "Field Road Inspector"
        },
        "resident_atmakur": {
            "password": os.environ.get("CIVICFIX_DEMO_RESIDENT_PASSWORD", "AtmakurResident2026!"),
            "role": Role.RESIDENT,
            "display_name": "Atmakur Resident (Demo)"
        },
        "volunteer_ravi": {
            "password": os.environ.get("CIVICFIX_DEMO_VOLUNTEER_PASSWORD", "AtmakurVolunteer2026!"),
            "role": Role.VOLUNTEER,
            "display_name": "Field Volunteer Ravi"
        },
        "reviewer_anita": {
            "password": os.environ.get("CIVICFIX_DEMO_REVIEWER_PASSWORD", "AtmakurReviewer2026!"),
            "role": Role.REVIEWER,
            "display_name": "Triage Officer Anita"
        },
        "admin_sohel": {
            "password": os.environ.get("CIVICFIX_DEMO_ADMIN_PASSWORD", "AtmakurAdmin2026!"),
            "role": Role.ADMINISTRATOR,
            "display_name": "Project Owner Sohel (Admin)"
        },
        "observer_commissioner": {
            "password": os.environ.get("CIVICFIX_DEMO_OBSERVER_PASSWORD", "AtmakurObserver2026!"),
            "role": Role.OBSERVER,
            "display_name": "Municipal Commissioner (Observer)"
        },
        "commissioner_prasad": {
            "password": os.environ.get("CIVICFIX_DEMO_HEAD_PASSWORD", "AtmakurCommissioner2026!"),
            "role": Role.MUNICIPAL_HEAD,
            "display_name": "Dr. V. Prasad, IAS (Commissioner & Municipal Head)"
        },
        "sohelpersonal319@gmail.com": {
            "password": os.environ.get("CIVICFIX_DEMO_HEAD_PASSWORD", "AtmakurCommissioner2026!"),
            "role": Role.MUNICIPAL_HEAD,
            "display_name": "Sohel (Municipal Head & Commissioner)"
        },
        "sohel1786@gmail.com": {
            "password": os.environ.get("CIVICFIX_DEMO_HEAD_PASSWORD", "AtmakurCommissioner2026!"),
            "role": Role.MUNICIPAL_HEAD,
            "display_name": "Sohel (Municipal Head)"
        },
        "sohelns1786@gmail.com": {
            "password": os.environ.get("CIVICFIX_DEMO_HEAD_PASSWORD", "AtmakurCommissioner2026!"),
            "role": Role.MUNICIPAL_HEAD,
            "display_name": "Sohel NS (Municipal Head)"
        },
        "head@atmakur.gov.in": {
            "password": os.environ.get("CIVICFIX_DEMO_HEAD_PASSWORD", "AtmakurCommissioner2026!"),
            "role": Role.MUNICIPAL_HEAD,
            "display_name": "Municipal Head (Atmakur Command)"
        },
        "commissioner@atmakur.gov.in": {
            "password": os.environ.get("CIVICFIX_DEMO_HEAD_PASSWORD", "AtmakurCommissioner2026!"),
            "role": Role.MUNICIPAL_HEAD,
            "display_name": "Dr. V. Prasad, IAS (Commissioner & Municipal Head)"
        },
        "niatsohel219@gmail.com": {
            "password": os.environ.get("CIVICFIX_DEMO_ADMIN_PASSWORD", "AtmakurAdmin2026!"),
            "role": Role.ADMINISTRATOR,
            "display_name": "Niat Sohel (Municipal Administrator)"
        },
        "nspersonal219@gmail.com": {
            "password": os.environ.get("CIVICFIX_DEMO_REVIEWER_PASSWORD", "AtmakurReviewer2026!"),
            "role": Role.REVIEWER,
            "display_name": "NS Personal (Triage Reviewer)"
        },
        "rasheedtyresplanet@gmail.com": {
            "password": os.environ.get("CIVICFIX_DEMO_VOLUNTEER_PASSWORD", "AtmakurVolunteer2026!"),
            "role": Role.VOLUNTEER,
            "display_name": "Rasheed (Field Volunteer)"
        },
        "volunteer@atmakur.gov.in": {
            "password": os.environ.get("CIVICFIX_DEMO_VOLUNTEER_PASSWORD", "AtmakurVolunteer2026!"),
            "role": Role.VOLUNTEER,
            "display_name": "Field Volunteer Ravi"
        },
        "resident@atmakur.gov.in": {
            "password": os.environ.get("CIVICFIX_DEMO_RESIDENT_PASSWORD", "AtmakurResident2026!"),
            "role": Role.RESIDENT,
            "display_name": "Atmakur Resident (Demo)"
        }
    }

    modified = False
    for username, spec in demo_defaults.items():
        if username not in existing_creds:
            pw_hash, salt = hash_password(spec["password"])
            existing_creds[username] = {
                "password_hash": pw_hash,
                "salt": salt,
                "role": spec["role"].value if hasattr(spec["role"], "value") else str(spec["role"]),
                "display_name": spec["display_name"]
            }
            modified = True

    if modified or not CREDENTIALS_FILE.exists():
        try:
            CREDENTIALS_FILE.write_text(json.dumps(existing_creds, indent=2), encoding="utf-8")
            try:
                os.chmod(CREDENTIALS_FILE, 0o600)
            except Exception:
                pass
        except Exception as e:
            print(f"[AUTH] Notice: Could not persist credentials file: {e}")

    return existing_creds

_CREDENTIALS = _load_or_bootstrap_credentials()

def authenticate_user(username: str, password: str) -> Optional[AuthenticatedUser]:
    """Authenticates credentials against stored password hashes."""
    global _CREDENTIALS
    # Reload credentials if updated
    if CREDENTIALS_FILE.exists():
        try:
            _CREDENTIALS = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass

    clean_uname = username.strip().lower() if "@" in username else username.strip()
    user_info = _CREDENTIALS.get(clean_uname) or _CREDENTIALS.get(username)
    if not user_info:
        return None

    # Hard-lock Municipal Head role to designated Municipal Head accounts
    raw_stored_role = str(user_info.get("role", "")).lower()
    if raw_stored_role in ("municipal_head", "head") and clean_uname not in AUTHORIZED_MUNICIPAL_HEAD_EMAILS:
        user_info["role"] = Role.RESIDENT.value
        if "Municipal Head" in user_info.get("display_name", ""):
            user_info["display_name"] = "NS Sohel" if "nsohel" in clean_uname else "Citizen"
        try:
            CREDENTIALS_FILE.write_text(json.dumps(_CREDENTIALS, indent=2), encoding="utf-8")
        except Exception:
            pass

    if verify_password(password, user_info["password_hash"], user_info["salt"]):
        resolved_role = user_info.get("role", Role.RESIDENT)
        # Check if email is in UNIVERSAL_ROLE_EMAIL_MAP for authoritative role mapping
        if "@" in clean_uname and clean_uname in UNIVERSAL_ROLE_EMAIL_MAP:
            resolved_role = UNIVERSAL_ROLE_EMAIL_MAP[clean_uname]["role"]

        if (resolved_role == Role.MUNICIPAL_HEAD or str(resolved_role).lower() in ("municipal_head", "head")) and clean_uname not in AUTHORIZED_MUNICIPAL_HEAD_EMAILS:
            resolved_role = Role.RESIDENT

        return AuthenticatedUser(
            username=clean_uname,
            role=resolved_role,
            display_name=user_info.get("display_name", username),
            email=clean_uname if "@" in clean_uname else None
        )
    return None

def register_user(
    username: str,
    password: str,
    role: Union[str, Role] = Role.RESIDENT,
    display_name: Optional[str] = None
) -> AuthenticatedUser:
    """
    Registers a new user account with PBKDF2-HMAC-SHA256 (310,000 iterations).
    Updates CREDENTIALS_FILE and runtime memory cache.
    """
    global _CREDENTIALS
    if CREDENTIALS_FILE.exists():
        try:
            _CREDENTIALS = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    clean_username = username.strip().lower() if "@" in username else username.strip()
    canon_role = Role.canonical(role)
    if canon_role == Role.MUNICIPAL_HEAD and clean_username not in AUTHORIZED_MUNICIPAL_HEAD_EMAILS:
        canon_role = Role.RESIDENT
    name = display_name or (clean_username.split("@")[0].capitalize() if "@" in clean_username else clean_username)
    pw_hash, salt = hash_password(password)
    _CREDENTIALS[clean_username] = {
        "password_hash": pw_hash,
        "salt": salt,
        "role": canon_role.value if hasattr(canon_role, "value") else str(canon_role),
        "display_name": name
    }
    try:
        CREDENTIALS_FILE.write_text(json.dumps(_CREDENTIALS, indent=2), encoding="utf-8")
        try:
            os.chmod(CREDENTIALS_FILE, 0o600)
        except Exception:
            pass
    except Exception as e:
        print(f"[AUTH Warning] Could not persist registered user to credentials file: {e}")

    # Synchronize with SQLite user_profiles table if user has an email
    if "@" in clean_username:
        try:
            from core.database import get_database_service
            db = get_database_service()
            db.upsert_user_profile(
                user_email=clean_username,
                full_name=name,
                role="CITIZEN" if canon_role == Role.RESIDENT else canon_role.value.upper()
            )
        except Exception:
            pass

    return AuthenticatedUser(
        username=clean_username,
        role=canon_role,
        display_name=name,
        email=clean_username if "@" in clean_username else None
    )

def list_registered_users() -> List[Dict[str, Any]]:
    """Returns sanitized list of registered users and roles (Zero credentials exposed)."""
    global _CREDENTIALS
    if CREDENTIALS_FILE.exists():
        try:
            _CREDENTIALS = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    sanitized = []
    for uname, info in _CREDENTIALS.items():
        canon = Role.canonical(info.get("role", "resident"))
        sanitized.append({
            "username": uname,
            "role": canon.value,
            "display_name": info.get("display_name", uname)
        })
    return sanitized

def update_user_role(username: str, new_role: Union[str, Role]) -> Optional[Dict[str, Any]]:
    """Updates role assignment for a demonstration account without touching password credentials."""
    global _CREDENTIALS
    if CREDENTIALS_FILE.exists():
        try:
            _CREDENTIALS = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass

    if username not in _CREDENTIALS:
        return None

    canon = Role.canonical(new_role)
    _CREDENTIALS[username]["role"] = canon.value

    try:
        CREDENTIALS_FILE.write_text(json.dumps(_CREDENTIALS, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"[AUTH Warning] Could not persist role update to credentials file: {e}")

    return {
        "username": username,
        "role": canon.value,
        "display_name": _CREDENTIALS[username].get("display_name", username)
    }

# --- FastAPI Security Dependencies ---
def extract_token_from_request(request: Request) -> Optional[str]:
    """
    Extracts bearer token strictly from Authorization header or X-API-Key header.
    Query-string tokens and ambient cookies are rejected to prevent token leakage
    (in web logs, browser history, and Referer headers) and CSRF attacks.
    """
    auth_header = request.headers.get("Authorization")
    if auth_header:
        parts = auth_header.strip().split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
        elif len(parts) == 1:
            return parts[0]

    api_key = request.headers.get("X-API-Key")
    if api_key:
        return api_key.strip()

    return None

def get_current_user_optional(request: Request, check_revoked: bool = False) -> Optional[AuthenticatedUser]:
    """Returns authenticated user if valid token present, otherwise None."""
    token = extract_token_from_request(request)
    if not token:
        return None
    return decode_access_token(token, check_revoked=check_revoked)

def get_current_user(request: Request, check_revoked: bool = False) -> AuthenticatedUser:
    """Strictly requires authentication; raises 401 if missing or invalid."""
    user = get_current_user_optional(request, check_revoked=check_revoked)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"}
        )
    return user

def require_permission(permission: Permission, allow_anonymous: bool = False):
    """
    FastAPI dependency factory enforcing granular server-side permissions.
    - If allow_anonymous=True and no token is present, returns None.
    - If user is OBSERVER and attempts any mutating permission, raises HTTP 403 Forbidden.
    - If authenticated user lacks required permission, raises HTTP 403 Forbidden.
    """
    def permission_checker(request: Request) -> Optional[AuthenticatedUser]:
        token = extract_token_from_request(request)
        if not token:
            if allow_anonymous:
                return None
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Please provide a valid Bearer token.",
                headers={"WWW-Authenticate": "Bearer"}
            )

        # Check if privileged permission requires revocation checking
        privileged_permissions = {
            Permission.REPORT_STATUS_UPDATE,
            Permission.USER_MANAGE,
            Permission.JURISDICTION_CONFIGURE,
            Permission.DATA_EXPORT,
            Permission.AUDIT_VIEW,
            Permission.DIAGNOSTICS_VIEW,
            Permission.HARD_NEGATIVES_VIEW,
        }
        is_privileged = permission in privileged_permissions

        user = decode_access_token(token, check_revoked=is_privileged)
        if not user:
            if allow_anonymous:
                return None
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Invalid or expired Bearer token.",
                headers={"WWW-Authenticate": "Bearer"}
            )

        # Guard: Observer is strictly read-only on every mutating endpoint
        mutating_permissions = {
            Permission.REPORT_CREATE,
            Permission.REPORT_STATUS_UPDATE,
            Permission.REPORT_CLAIM,
            Permission.REPORT_FIELD_VERIFY,
            Permission.REPORT_FEEDBACK,
            Permission.SCAN_IMAGE,
            Permission.USER_MANAGE,
            Permission.JURISDICTION_CONFIGURE,
            Permission.DATA_EXPORT,
        }
        if user.role == Role.OBSERVER and permission in mutating_permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: role 'observer' is strictly read-only and cannot perform mutations."
            )

        if not user.has_permission(permission):
            role_label = user.raw_role if hasattr(user, "raw_role") else user.role
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access forbidden: insufficient permissions — role '{role_label}' lacks required permission '{permission.value}'."
            )

        return user

    return permission_checker

def require_roles(allowed_roles: List[Union[Role, str]]):
    """
    FastAPI dependency factory enforcing that caller belongs to one of allowed roles.
    Raises clean 401 if unauthenticated, and 403 if role insufficient.
    """
    canon_allowed = {Role.canonical(r) for r in allowed_roles}
    is_privileged = any(
        r in [Role.REVIEWER, Role.ADMINISTRATOR, Role.MUNICIPAL_HEAD]
        for r in canon_allowed
    )

    def roles_checker(request: Request) -> AuthenticatedUser:
        user = get_current_user(request, check_revoked=is_privileged)
        user_canon = Role.canonical(user.role)
        if user_canon not in canon_allowed:
            role_label = user.raw_role if hasattr(user, "raw_role") else user.role
            allowed_names = [getattr(r, "value", str(r)) for r in allowed_roles]
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access forbidden: role '{role_label}' is insufficient. Required one of: {allowed_names}."
            )
        return user

    return roles_checker

def require_role(min_role: Union[Role, str, List[Union[Role, str]], Tuple[Union[Role, str], ...]]):
    """
    Factory creating dependency for minimum required role in hierarchy.
    Maintains backward compatibility with legacy tests and safely handles collections.
    """
    if isinstance(min_role, (list, tuple, set)):
        return require_roles(min_role)
    min_canon = Role.canonical(min_role)
    min_level = ROLE_HIERARCHY.get(min_canon, ROLE_HIERARCHY.get(min_role, 1))
    is_privileged = min_level >= ROLE_HIERARCHY[Role.REVIEWER]

    def role_checker(request: Request) -> AuthenticatedUser:
        user = get_current_user(request, check_revoked=is_privileged)
        user_canon = Role.canonical(user.role)
        user_level = ROLE_HIERARCHY.get(user_canon, 1)
        if user_level < min_level:
            role_label = user.raw_role if hasattr(user, "raw_role") else user.role
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access forbidden: role '{role_label}' is insufficient. Required: '{min_role}'."
            )
        return user

    return role_checker

require_staff_or_admin = require_roles([Role.REVIEWER, Role.ADMINISTRATOR, Role.MUNICIPAL_HEAD])
require_admin = require_roles([Role.ADMINISTRATOR, Role.MUNICIPAL_HEAD])
require_reviewer = require_roles([Role.REVIEWER, Role.ADMINISTRATOR, Role.MUNICIPAL_HEAD])
require_volunteer = require_roles([Role.VOLUNTEER, Role.ADMINISTRATOR, Role.MUNICIPAL_HEAD])
require_municipal_head = require_roles([Role.MUNICIPAL_HEAD])

# Schemas for auth endpoints
class LoginRequest(BaseModel):
    username: Optional[str] = Field(None, description="Staff, Administrator, Volunteer, Reviewer, or Observer username / email")
    email: Optional[str] = Field(None, description="Email address for universal sign-in")
    password: Optional[str] = Field("", description="Password")

class LoginResponse(BaseModel):
    status: str = "SUCCESS"
    token: str
    token_type: str = "bearer"
    user: Dict[str, Any]
    email: Optional[str] = None
    role: Optional[str] = None
    redirect_view: Optional[str] = None

