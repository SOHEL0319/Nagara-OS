"""
CivicFix AI — Core Authentication & Role-Based Access Control (SEC-02)
Standard library-only, cryptographically secure authentication engine.
Supports HMAC-SHA256 bearer tokens, PBKDF2-HMAC-SHA256 password hashing,
and strict role-based permission enforcement without external services.
"""

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import time
from typing import Optional, Dict, Any, List, Tuple

from fastapi import HTTPException, Security, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

# Storage directory for local secrets and credentials
BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.environ.get("CIVICFIX_STORAGE_DIR", BASE_DIR / "storage")).resolve()
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
SECRET_FILE = STORAGE_DIR / ".auth_secret"
CREDENTIALS_FILE = STORAGE_DIR / ".credentials.json"

# Defined Roles
class Role:
    CITIZEN = "citizen"
    STAFF = "staff"
    ADMIN = "admin"

ROLE_HIERARCHY: Dict[str, int] = {
    Role.CITIZEN: 1,
    Role.STAFF: 2,
    Role.ADMIN: 3
}

# --- Secret Management ---
def get_or_create_secret_key() -> str:
    """
    Retrieves the HMAC signing secret from environment or local git-ignored storage.
    Never stores or hardcodes secrets in source code.
    """
    env_secret = os.environ.get("CIVICFIX_SECRET_KEY")
    if env_secret and len(env_secret.strip()) >= 32:
        return env_secret.strip()

    if SECRET_FILE.exists():
        try:
            stored = SECRET_FILE.read_text(encoding="utf-8").strip()
            if len(stored) >= 32:
                return stored
        except Exception:
            pass

    # Generate cryptographically secure random 256-bit secret
    new_secret = secrets.token_hex(32)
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

# --- Password Hashing (PBKDF2-HMAC-SHA256) ---
PBKDF2_ITERATIONS = 100_000

def hash_password(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    """Hashes a password with PBKDF2-HMAC-SHA256 and a random 128-bit salt."""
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
    """Constant-time verification of password against stored hash."""
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS
    )
    return hmac.compare_digest(dk.hex(), stored_hash)

# --- Token Management (HMAC-SHA256 Bearer Token) ---
def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")

def _b64url_decode(s: str) -> bytes:
    rem = len(s) % 4
    if rem > 0:
        s += "=" * (4 - rem)
    return base64.urlsafe_b64decode(s.encode("utf-8"))

def create_access_token(
    username: str,
    role: str,
    display_name: Optional[str] = None,
    expires_in_seconds: int = 86400  # 24 hours
) -> str:
    """Creates a cryptographically signed HMAC-SHA256 bearer token."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "CFToken"}
    payload = {
        "sub": username,
        "role": role,
        "name": display_name or username,
        "iat": now,
        "exp": now + expires_in_seconds
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
    sig = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    sig_b64 = _b64url_encode(sig)
    return f"{header_b64}.{payload_b64}.{sig_b64}"

class AuthenticatedUser:
    def __init__(
        self,
        username: str,
        role: str,
        display_name: str,
        uid: Optional[str] = None,
        email: Optional[str] = None
    ):
        self.username = username
        self.role = role
        self.display_name = display_name
        self.uid = uid or username
        self.email = email

    def to_dict(self) -> Dict[str, Any]:
        data = {
            "username": self.username,
            "role": self.role,
            "display_name": self.display_name
        }
        if self.uid:
            data["uid"] = self.uid
        if self.email:
            data["email"] = self.email
        return data

def _is_candidate_firebase_jwt(token: str, expected_project_id: str) -> bool:
    """
    Lightweight, zero-network pre-validation (Layer 1 Defense).
    Returns True ONLY if the token exhibits the exact structural claims of a 
    Google Firebase ID token issued for this project.
    Rejects malformed strings, local HMAC tokens, and cross-project JWTs in <0.05ms.
    """
    if not token or not isinstance(token, str):
        return False
    parts = token.strip().split(".")
    if len(parts) != 3:
        return False

    try:
        header_bytes = _b64url_decode(parts[0])
        header = json.loads(header_bytes.decode("utf-8"))
        # Google Firebase tokens strictly use RS256 and include a Key ID (kid)
        if not isinstance(header, dict) or header.get("alg") != "RS256" or not header.get("kid"):
            return False

        payload_bytes = _b64url_decode(parts[1])
        payload = json.loads(payload_bytes.decode("utf-8"))
        if not isinstance(payload, dict):
            return False

        # Verify audience and issuer match our specific Firebase project
        expected_iss = f"https://securetoken.google.com/{expected_project_id}"
        if payload.get("aud") != expected_project_id or payload.get("iss") != expected_iss:
            return False

        # Reject expired tokens before hitting Google API
        exp = payload.get("exp")
        if not isinstance(exp, (int, float)) or time.time() > exp:
            return False

        return True
    except Exception:
        return False


def decode_access_token(token: str) -> Optional[AuthenticatedUser]:
    """
    Validates bearer token (Local HMAC-SHA256 or Google Firebase ID token).
    Guarantees zero unnecessary outbound network calls on malformed, forged, or expired tokens.
    """
    if not token or not isinstance(token, str):
        return None

    cleaned_token = token.strip()
    parts = cleaned_token.split(".")

    if len(parts) != 3:
        return None  # Immediately reject malformed tokens

    # 1. Attempt Local HMAC-SHA256 Token Verification
    # Local tokens have header: {"alg": "HS256", "typ": "CFToken"}
    try:
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
        expected_sig = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        
        if hmac.compare_digest(expected_sig, actual_sig):
            # Token signature was cryptographically verified by local secret
            payload_bytes = _b64url_decode(payload_b64)
            payload = json.loads(payload_bytes.decode("utf-8"))

            # Verify expiration
            exp = payload.get("exp")
            if not isinstance(exp, (int, float)) or time.time() > exp:
                return None

            username = payload.get("sub")
            role = payload.get("role", Role.CITIZEN)
            display_name = payload.get("name", username)
            if not username or role not in ROLE_HIERARCHY:
                return None

            return AuthenticatedUser(username=username, role=role, display_name=display_name)
        else:
            # Check if this token was intended as a local token (header specifies HS256 / CFToken)
            try:
                hdr = json.loads(_b64url_decode(header_b64).decode("utf-8"))
                if hdr.get("alg") == "HS256" or hdr.get("typ") == "CFToken":
                    # Forged local token! Reject immediately. NEVER fall through to Firebase!
                    return None
            except Exception:
                pass
    except Exception:
        pass

    # 2. Candidate Firebase ID Token Verification
    # Only delegates to Firebase SDK if structural pre-validation confirms it is an authentic candidate
    try:
        try:
            from source.firebase_auth import PROJECT_ID, verify_firebase_id_token, get_backend_assigned_role
        except ImportError:
            from core.firebase_auth import PROJECT_ID, verify_firebase_id_token, get_backend_assigned_role

        if not _is_candidate_firebase_jwt(cleaned_token, PROJECT_ID):
            return None  # Rejects arbitrary JWTs, wrong projects, and expired tokens in <0.05ms

        decoded = verify_firebase_id_token(cleaned_token)
        if decoded and "uid" in decoded:
            uid = decoded["uid"]
            email = decoded.get("email")
            username = email or uid
            display_name = decoded.get("name") or (email.split("@")[0].capitalize() if email else uid)
            role = get_backend_assigned_role(email, uid, decoded)
            if role in ROLE_HIERARCHY:
                return AuthenticatedUser(
                    username=username,
                    role=role,
                    display_name=display_name,
                    uid=uid,
                    email=email
                )
    except Exception:
        pass

    return None

# --- User & Credential Registry ---
def _load_or_bootstrap_credentials() -> Dict[str, Dict[str, Any]]:
    """
    Loads user accounts from CREDENTIALS_FILE.
    Never stores or persists plaintext passwords. Discloses bootstrap info
    only once through controlled initialization without logging secrets.
    """
    if CREDENTIALS_FILE.exists():
        try:
            data = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "admin" in data:
                # Sanitize any legacy plaintext fields from disk if present
                modified = False
                for u_data in data.values():
                    if isinstance(u_data, dict) and "_initial_cleartext" in u_data:
                        del u_data["_initial_cleartext"]
                        modified = True
                if modified:
                    CREDENTIALS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
                return data
        except Exception:
            pass

    # Bootstrap accounts
    admin_pw = os.environ.get("CIVICFIX_ADMIN_PASSWORD") or secrets.token_urlsafe(16)
    staff_pw = os.environ.get("CIVICFIX_STAFF_PASSWORD") or secrets.token_urlsafe(16)

    admin_hash, admin_salt = hash_password(admin_pw)
    staff_hash, staff_salt = hash_password(staff_pw)

    # Secure credentials store: Only salted PBKDF2 hashes and salts are persisted
    creds = {
        "admin": {
            "password_hash": admin_hash,
            "salt": admin_salt,
            "role": Role.ADMIN,
            "display_name": "Municipal Administrator"
        },
        "inspector": {
            "password_hash": staff_hash,
            "salt": staff_salt,
            "role": Role.STAFF,
            "display_name": "Field Road Inspector"
        }
    }

    try:
        CREDENTIALS_FILE.write_text(json.dumps(creds, indent=2), encoding="utf-8")
        try:
            os.chmod(CREDENTIALS_FILE, 0o600)
        except Exception:
            pass
    except Exception as e:
        print(f"[AUTH] Notice: Could not persist credentials file: {e}")

    return creds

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

    user_info = _CREDENTIALS.get(username)
    if not user_info:
        return None

    if verify_password(password, user_info["password_hash"], user_info["salt"]):
        return AuthenticatedUser(
            username=username,
            role=user_info.get("role", Role.STAFF),
            display_name=user_info.get("display_name", username)
        )
    return None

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

def get_current_user_optional(request: Request) -> Optional[AuthenticatedUser]:
    """Returns authenticated user if valid token present, otherwise None."""
    token = extract_token_from_request(request)
    if not token:
        return None
    return decode_access_token(token)

def get_current_user(request: Request) -> AuthenticatedUser:
    """Strictly requires authentication; raises 401 if missing or invalid."""
    user = get_current_user_optional(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"}
        )
    return user

def require_role(min_role: str):
    """Factory creating dependency for minimum required role."""
    min_level = ROLE_HIERARCHY.get(min_role, 1)

    def role_checker(request: Request) -> AuthenticatedUser:
        user = get_current_user(request)
        user_level = ROLE_HIERARCHY.get(user.role, 1)
        if user_level < min_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access forbidden: role '{user.role}' is insufficient. Required: '{min_role}'."
            )
        return user

    return role_checker

require_staff_or_admin = require_role(Role.STAFF)
require_admin = require_role(Role.ADMIN)

# Schemas for auth endpoints
class LoginRequest(BaseModel):
    username: str = Field(..., description="Staff or Administrator username")
    password: str = Field(..., description="Password")

class LoginResponse(BaseModel):
    status: str = "SUCCESS"
    token: str
    token_type: str = "bearer"
    user: Dict[str, Any]
