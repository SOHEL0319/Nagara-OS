"""
CivicFix AI — Firebase Authentication & Admin SDK Integration
Project ID: civicfix-ai-f43bc (Spark Free Tier)
Provides:
1. Firebase ID token validation using the Firebase Admin SDK.
2. Backend-controlled Role-Based Access Control (RBAC) via custom claims and backend email registries.
3. Graceful fallback and mock support for offline testing and development environments.
"""

import json
import logging
import os
from pathlib import Path
from typing import Optional, Dict, Any

logger = logging.getLogger("civicfix.firebase_auth")

PROJECT_ID = "civicfix-ai-f43bc"
FIREBASE_SOCKET_TIMEOUT_SECONDS = 2.0

# Role definitions matching CivicFix core roles
class FirebaseRole:
    CITIZEN = "citizen"
    STAFF = "staff"
    ADMIN = "admin"

_firebase_app = None
_firebase_initialized = False
_mock_mode = False


def initialize_firebase_admin(service_account_path: Optional[str] = None) -> bool:
    r"""
    Initializes the Firebase Admin SDK singleton.
    Credentials priority:
    1. Explicit service_account_path argument
    2. FIREBASE_SERVICE_ACCOUNT_KEY environment variable (relative or absolute)
    3. GOOGLE_APPLICATION_CREDENTIALS environment variable
    4. Project default credentials file at C:\CivicFix_AI\credentials\serviceAccountKey.json
    """
    global _firebase_app, _firebase_initialized, _mock_mode

    if _firebase_initialized and _firebase_app is not None and not _mock_mode:
        return True

    try:
        import firebase_admin
        from firebase_admin import credentials

        # Check if an app is already initialized in the process
        if firebase_admin._apps:
            _firebase_app = firebase_admin.get_app()
            _firebase_initialized = True
            _mock_mode = False
            logger.info(f"[Firebase Admin] Re-attached to existing app: {_firebase_app.name}")
            return True

        base_dir = Path(__file__).resolve().parent.parent
        default_key = base_dir / "credentials" / "serviceAccountKey.json"

        raw_path = (
            service_account_path or
            os.environ.get("FIREBASE_SERVICE_ACCOUNT_KEY") or
            os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or
            (str(default_key) if default_key.is_file() else None)
        )

        resolved_path = None
        if raw_path:
            p = Path(raw_path)
            if not p.is_absolute():
                p = (base_dir / p).resolve()
            if p.is_file():
                resolved_path = p

        if resolved_path:
            cred = credentials.Certificate(str(resolved_path))
            _firebase_app = firebase_admin.initialize_app(cred, {
                "projectId": PROJECT_ID,
                "httpTimeout": FIREBASE_SOCKET_TIMEOUT_SECONDS
            })
            _firebase_initialized = True
            _mock_mode = False
            logger.info(f"[Firebase Admin] Initialized with service account from {resolved_path.name}")
            return True
        else:
            logger.info(f"[Firebase Admin] No service account key found on host. Operating in safe offline mock mode ({PROJECT_ID}).")
            _mock_mode = True
            _firebase_initialized = False
            return False

    except Exception as e:
        logger.warning(f"[Firebase Admin] Initialization deferred or failed: {e}")
        _mock_mode = True
        return False


def is_firebase_initialized() -> bool:
    return _firebase_initialized and not _mock_mode


def get_backend_assigned_role(email: Optional[str], uid: str, token_claims: Dict[str, Any]) -> str:
    """
    Strictly controls user roles on the backend.
    Priority:
    1. Custom claims explicitly set on the Firebase token by the backend ('role' / 'admin' / 'staff')
       ONLY IF email_verified is True.
    2. Backend environment-configured administrator emails (CIVICFIX_ADMIN_EMAILS) ONLY IF email_verified is True.
    3. Backend environment-configured staff/inspector emails (CIVICFIX_STAFF_EMAILS) ONLY IF email_verified is True.
    4. Default role for all authenticated citizens: Role.CITIZEN
    """
    is_verified = bool(token_claims.get("email_verified") is True)

    # 1. Custom Claims from Token (only honored if email is verified)
    if is_verified:
        claim_role = token_claims.get("role")
        if claim_role in [FirebaseRole.STAFF, FirebaseRole.ADMIN]:
            return claim_role

        if token_claims.get("admin") is True:
            return FirebaseRole.ADMIN
        if token_claims.get("staff") is True:
            return FirebaseRole.STAFF

    # If explicit citizen claim or unverified, citizen is preserved
    if token_claims.get("role") == FirebaseRole.CITIZEN:
        return FirebaseRole.CITIZEN

    # 2. Backend Email Whitelists (strictly requires email_verified == True)
    norm_email = (email or "").strip().lower()
    if norm_email and is_verified:
        admin_emails = [
            e.strip().lower() for e in os.environ.get("CIVICFIX_ADMIN_EMAILS", "admin@civicfix.pune.gov.in,admin@civicfix.gov").split(",") if e.strip()
        ]
        if norm_email in admin_emails:
            return FirebaseRole.ADMIN

        staff_emails = [
            e.strip().lower() for e in os.environ.get("CIVICFIX_STAFF_EMAILS", "inspector@civicfix.pune.gov.in,inspector@civicfix.gov,staff@civicfix.gov").split(",") if e.strip()
        ]
        if norm_email in staff_emails:
            return FirebaseRole.STAFF

    # 3. Default to CITIZEN
    return FirebaseRole.CITIZEN


def verify_firebase_id_token(id_token: str, check_revoked: bool = False) -> Optional[Dict[str, Any]]:
    """
    Verifies a Firebase ID token using the Firebase Admin SDK.
    Enforces offline mode bypass, socket timeouts, and zero mock-token leakage.
    Returns decoded token dictionary on success, or None on verification failure.
    """
    if not id_token or not isinstance(id_token, str):
        return None

    # Offline / Testing Circuit-Breaker: Zero network calls in offline or test mode
    if os.environ.get("CIVICFIX_OFFLINE_MODE") == "1" or os.environ.get("CIVICFIX_TESTING") == "1":
        return None

    # Defense-in-depth: Immediately reject any mock or forged token formats
    if id_token.startswith("MOCK_FIREBASE_TOKEN_"):
        logger.warning("[Firebase Auth] Rejected attempt to use mock token format in production.")
        return None

    try:
        import socket
        import firebase_admin
        from firebase_admin import auth

        if not _firebase_initialized:
            if not initialize_firebase_admin():
                return None

        # Set bounded socket timeout to prevent worker thread hang
        old_timeout = socket.getdefaulttimeout()
        try:
            socket.setdefaulttimeout(FIREBASE_SOCKET_TIMEOUT_SECONDS)
            decoded = auth.verify_id_token(id_token, check_revoked=check_revoked)
            return decoded
        finally:
            socket.setdefaulttimeout(old_timeout)

    except Exception as err:
        logger.warning(f"[Firebase Auth] Token verification rejected: {err}")
        return None


def set_firebase_user_role(uid: str, role: str) -> bool:
    """
    Sets custom claims on a Firebase user.
    Restricted to server-side execution.
    """
    if role not in [FirebaseRole.CITIZEN, FirebaseRole.STAFF, FirebaseRole.ADMIN]:
        raise ValueError(f"Invalid role '{role}'. Allowed: CITIZEN, STAFF, ADMIN.")

    try:
        import firebase_admin
        from firebase_admin import auth

        if not _firebase_initialized:
            initialize_firebase_admin()

        auth.set_custom_user_claims(uid, {"role": role})
        logger.info(f"[Firebase Auth] Assigned role '{role}' to user {uid}")
        return True
    except Exception as e:
        logger.error(f"[Firebase Auth] Failed to assign role to user {uid}: {e}")
        return False

