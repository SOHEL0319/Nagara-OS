"""
CivicFix AI — Firebase Authentication & Admin SDK Integration
Project ID: civicfix-ai-f43bc (Spark Free Tier)
Provides:
1. Firebase ID token validation using the Firebase Admin SDK.
2. Backend-controlled Role-Based Access Control (RBAC) via custom claims and backend email registries.
3. Graceful fallback and mock support for offline testing and development environments.
"""

import concurrent.futures
import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Optional, Dict, Any
import urllib.request

from cryptography import x509
import jwt

from core.environment import SecurityConfigurationError

logger = logging.getLogger("civicfix.firebase_auth")

PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID") or "civicfix-ai-f43bc"
GOOGLE_CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
GOOGLE_OAUTH2_CERTS_URL = "https://www.googleapis.com/oauth2/v1/certs"
DEFAULT_GOOGLE_CLIENT_ID = "761221355259-ig0s9qlid6tgmcm5dtvl5fsor76qm6ag.apps.googleusercontent.com"
ALLOWED_GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")

# In-memory certificate caches for Google RS256 public keys
_google_public_certs: Dict[str, str] = {}
_certs_expiry: float = 0.0
_google_oauth2_certs: Dict[str, str] = {}
_oauth2_certs_expiry: float = 0.0
_certs_lock = threading.Lock()


def get_google_public_certs(force_refresh: bool = False) -> Dict[str, str]:
    """
    Fetches and caches Google's public x509 certificates used to verify Firebase RS256 ID tokens.
    Cached for up to 6 hours or HTTP Cache-Control max-age header.
    """
    global _google_public_certs, _certs_expiry
    now = time.time()
    with _certs_lock:
        if not force_refresh and _google_public_certs and now < _certs_expiry:
            return _google_public_certs

        try:
            req = urllib.request.Request(
                GOOGLE_CERTS_URL,
                headers={"User-Agent": "CivicFix-Auth/1.0"}
            )
            with urllib.request.urlopen(req, timeout=HTTP_TOTAL_TIMEOUT_SECONDS) as resp:
                raw_data = resp.read().decode("utf-8")
                certs_data = json.loads(raw_data)

                # Parse Cache-Control header if present
                cache_control = resp.headers.get("Cache-Control", "")
                max_age = 21600  # Default 6 hours
                if "max-age=" in cache_control:
                    try:
                        max_age = int(cache_control.split("max-age=")[1].split(",")[0].strip())
                    except Exception:
                        pass

                _google_public_certs = certs_data
                _certs_expiry = now + max_age
                return _google_public_certs
        except Exception as e:
            if _google_public_certs:
                # Fall back to stale cache during transient network errors
                return _google_public_certs
            logger.warning(f"[Firebase Auth] Failed to fetch Google public certs: {e}")
            return {}


def set_google_public_certs_for_testing(certs: Dict[str, str]) -> None:
    """Sets mock/test certificates for offline or unit test verification."""
    global _google_public_certs, _google_oauth2_certs, _certs_expiry, _oauth2_certs_expiry
    with _certs_lock:
        _google_public_certs = certs
        _google_oauth2_certs = certs
        _certs_expiry = time.time() + 86400
        _oauth2_certs_expiry = time.time() + 86400


def get_google_oauth2_certs(force_refresh: bool = False) -> Dict[str, str]:
    """Fetches and caches Google OAuth2 public x509 certificates for GIS ID tokens."""
    global _google_oauth2_certs, _oauth2_certs_expiry
    now = time.time()
    with _certs_lock:
        if not force_refresh and _google_oauth2_certs and now < _oauth2_certs_expiry:
            return _google_oauth2_certs
        try:
            req = urllib.request.Request(
                GOOGLE_OAUTH2_CERTS_URL,
                headers={"User-Agent": "CivicFix-Auth/1.0"}
            )
            with urllib.request.urlopen(req, timeout=HTTP_TOTAL_TIMEOUT_SECONDS) as resp:
                certs_data = json.loads(resp.read().decode("utf-8"))
                cache_control = resp.headers.get("Cache-Control", "")
                max_age = 21600
                if "max-age=" in cache_control:
                    try:
                        max_age = int(cache_control.split("max-age=")[1].split(",")[0].strip())
                    except Exception:
                        pass
                _google_oauth2_certs = certs_data
                _oauth2_certs_expiry = now + max_age
                return _google_oauth2_certs
        except Exception as e:
            if _google_oauth2_certs:
                return _google_oauth2_certs
            logger.warning(f"[Google GIS Auth] Failed to fetch Google OAuth2 public certs: {e}")
            return {}


def _get_allowed_google_client_ids() -> set:
    cids = set()
    for env_key in ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_CLIENT_ID", "FIREBASE_GOOGLE_CLIENT_ID"):
        val = (os.environ.get(env_key) or "").strip()
        if val:
            for part in val.split(","):
                p = part.strip()
                if p:
                    cids.add(p)
    cids.add(DEFAULT_GOOGLE_CLIENT_ID)
    return cids

# Bounded Network Transport & Concurrency Limits (R-03 / WP-03)
HTTP_CONNECT_TIMEOUT_SECONDS = 1.5
HTTP_READ_TIMEOUT_SECONDS = 2.5
HTTP_TOTAL_TIMEOUT_SECONDS = 3.0
MAX_AUTH_WORKERS = 16
MAX_CONCURRENT_AUTH_REQUESTS = 50


class FirebaseAuthError(Exception):
    """Base exception for Firebase authentication operations."""
    pass


class AuthServiceUnavailableError(FirebaseAuthError):
    """Raised when identity verification times out, upstream fails, or concurrency saturates (HTTP 503)."""
    pass


class AuthTokenInvalidError(FirebaseAuthError):
    """Raised when identity token is invalid, expired, revoked, or signature fails (HTTP 401)."""
    pass


# ThreadPool and Bounded Semaphore Management
_auth_executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
_auth_semaphore: Optional[threading.BoundedSemaphore] = None
_auth_lock = threading.Lock()


def get_auth_executor() -> concurrent.futures.ThreadPoolExecutor:
    """Returns the dedicated bounded thread pool for Firebase auth operations."""
    global _auth_executor
    with _auth_lock:
        if _auth_executor is None:
            _auth_executor = concurrent.futures.ThreadPoolExecutor(
                max_workers=MAX_AUTH_WORKERS,
                thread_name_prefix="civicfix_fb_auth_"
            )
        return _auth_executor


def get_auth_semaphore() -> threading.BoundedSemaphore:
    """Returns the process-wide bounded semaphore limiting concurrent auth operations."""
    global _auth_semaphore
    with _auth_lock:
        if _auth_semaphore is None:
            _auth_semaphore = threading.BoundedSemaphore(MAX_CONCURRENT_AUTH_REQUESTS)
        return _auth_semaphore


def shutdown_auth_executor(wait: bool = True) -> None:
    """Gracefully shuts down the auth executor and resets concurrency primitives."""
    global _auth_executor, _auth_semaphore
    with _auth_lock:
        if _auth_executor is not None:
            try:
                _auth_executor.shutdown(wait=wait, cancel_futures=True)
            except TypeError:
                _auth_executor.shutdown(wait=wait)
            _auth_executor = None
        _auth_semaphore = None


def reset_auth_concurrency_state() -> None:
    """Resets concurrency semaphore and executor for clean test isolation."""
    shutdown_auth_executor(wait=False)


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

    # Fail-closed production gating: Reject offline/testing bypass in PRODUCTION
    env_mode = os.environ.get("CIVICFIX_ENV", "").strip().upper()
    is_offline = os.environ.get("CIVICFIX_OFFLINE_MODE") == "1"
    is_testing = os.environ.get("CIVICFIX_TESTING") == "1"

    if env_mode == "PRODUCTION" and (is_offline or is_testing):
        raise SecurityConfigurationError(
            "FATAL SECURITY VIOLATION: Offline or testing bypass mode cannot be activated in PRODUCTION environment."
        )

    # Circuit breaker: offline or testing mode in non-production
    if is_offline or is_testing:
        _mock_mode = True
        _firebase_initialized = False
        return False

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
            _firebase_app = firebase_admin.initialize_app(cred, {"projectId": PROJECT_ID})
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

    # 2. Universal Handover Email Map, Live Personnel Store & Backend Whitelists
    norm_email = (email or "").strip().lower()
    if norm_email:
        try:
            from core.auth import resolve_email_role
            resolved = resolve_email_role(norm_email)
            if resolved.get("is_mapped"):
                mapped_role = resolved["role"]
                return mapped_role.value if hasattr(mapped_role, "value") else str(mapped_role)
        except Exception:
            pass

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
    Verifies a Firebase ID token using Google's public RS256 certificates with clock-skew tolerance (leeway=60s).
    Falls back to Firebase Admin SDK if certificates are offline or check_revoked=True.
    Returns decoded token dictionary on success, or None on verification failure.
    Raises AuthServiceUnavailableError on upstream timeout or saturation (HTTP 503).
    Zero mock-token bypasses in production.
    """
    if not id_token or not isinstance(id_token, str):
        return None

    # Fail-closed production gating: Reject offline/testing bypass in PRODUCTION
    env_mode = os.environ.get("CIVICFIX_ENV", "").strip().upper()
    is_offline = os.environ.get("CIVICFIX_OFFLINE_MODE") == "1"
    is_testing = os.environ.get("CIVICFIX_TESTING") == "1"

    if env_mode == "PRODUCTION" and (is_offline or is_testing):
        raise SecurityConfigurationError(
            "FATAL SECURITY VIOLATION: Offline or testing bypass mode cannot be activated in PRODUCTION environment."
        )

    # Defense-in-depth: Immediately reject any mock or forged token formats
    if id_token.startswith("MOCK_FIREBASE_TOKEN_"):
        logger.warning("[Firebase Auth] Rejected attempt to use mock token format.")
        return None

    # Circuit-breaker: If running in offline or test mode (non-production), bypass outbound network verification
    # unless test certs or candidate tokens are explicitly being tested
    if (is_offline or is_testing) and not _google_public_certs:
        logger.debug("[Firebase Auth] Offline/Testing mode active; bypassing outbound token verification.")
        return None

    project_id = os.environ.get("FIREBASE_PROJECT_ID") or PROJECT_ID
    expected_iss = f"https://securetoken.google.com/{project_id}"

    # Concurrency bounding: Bounded semaphore
    sem = get_auth_semaphore()
    acquired = sem.acquire(blocking=True, timeout=1.0)
    if not acquired:
        logger.error(f"[Firebase Auth] Concurrency limit saturated ({MAX_CONCURRENT_AUTH_REQUESTS} requests)")
        raise AuthServiceUnavailableError(
            f"Authentication service saturated: maximum concurrency ({MAX_CONCURRENT_AUTH_REQUESTS}) reached."
        )

    try:
        # 1. Primary Verification: Direct Google RS256 Public Certificate Verification with PyJWT and leeway=60
        unverified_header = None
        try:
            unverified_header = jwt.get_unverified_header(id_token)
        except Exception:
            pass

        if unverified_header and isinstance(unverified_header, dict):
            kid = unverified_header.get("kid")
            alg = unverified_header.get("alg")
            if alg == "RS256" and kid:
                certs = get_google_public_certs()
                if kid not in certs:
                    try:
                        certs = get_google_public_certs(force_refresh=True)
                    except Exception:
                        pass

                if kid in certs:
                    cert_pem = certs[kid]
                    try:
                        loaded_cert = x509.load_pem_x509_certificate(cert_pem.encode("utf-8"))
                        pub_key = loaded_cert.public_key()

                        decoded = jwt.decode(
                            id_token,
                            pub_key,
                            algorithms=["RS256"],
                            audience=project_id,
                            issuer=expected_iss,
                            leeway=60,  # 60s clock skew tolerance for Windows clock drift
                            options={
                                "verify_signature": True,
                                "verify_aud": True,
                                "verify_iss": True,
                                "verify_exp": True,
                                "verify_iat": True,
                            }
                        )
                        if not decoded.get("sub"):
                            logger.warning("[Firebase Auth] Token missing 'sub' claim")
                            return None

                        if "uid" not in decoded and "sub" in decoded:
                            decoded["uid"] = decoded["sub"]

                        return decoded
                    except jwt.ExpiredSignatureError as ese:
                        logger.warning(f"[Firebase Auth] Token expired: {ese}")
                        return None
                    except jwt.InvalidTokenError as ite:
                        logger.warning(f"[Firebase Auth] Token verification rejected (InvalidToken): {ite}")
                        return None
                    except Exception as exc:
                        logger.warning(f"[Firebase Auth] Token decoding exception: {type(exc).__name__}: {exc}")
                        return None

        # 2. Secondary Verification: Fallback to Firebase Admin SDK
        def _execute_verification():
            import firebase_admin
            from firebase_admin import auth

            if not _firebase_initialized:
                initialize_firebase_admin()

            return auth.verify_id_token(id_token, check_revoked=check_revoked)

        executor = get_auth_executor()
        future = executor.submit(_execute_verification)
        try:
            decoded = future.result(timeout=HTTP_TOTAL_TIMEOUT_SECONDS)
            if decoded and "uid" not in decoded and "sub" in decoded:
                decoded["uid"] = decoded["sub"]
            return decoded
        except concurrent.futures.TimeoutError as te:
            future.cancel()
            logger.warning(f"[Firebase Auth] Verification timed out after {HTTP_TOTAL_TIMEOUT_SECONDS}s: {te}")
            raise AuthServiceUnavailableError(
                f"Authentication identity provider timed out after {HTTP_TOTAL_TIMEOUT_SECONDS}s."
            ) from te
        except Exception as exc:
            exc_name = type(exc).__name__
            err_str = str(exc)
            # Upstream network or infrastructure failures -> raise AuthServiceUnavailableError (503)
            if any(k in exc_name for k in ["CertificateFetch", "Unavailable", "DeadlineExceeded", "Timeout", "Connection", "Transport", "URLError"]):
                logger.warning(f"[Firebase Auth] Upstream service failure ({exc_name}): {err_str}")
                raise AuthServiceUnavailableError(f"Upstream identity provider failure: {exc_name}") from exc
            # Client credential errors: invalid token, expired, revoked, tenant mismatch -> return None (401)
            logger.warning(f"[Firebase Auth] Token verification rejected ({exc_name}): {err_str}")
            return None
    finally:
        sem.release()


def verify_google_gis_id_token(id_token: str) -> Optional[Dict[str, Any]]:
    """
    Verifies a direct Google Identity Services (GIS) OAuth ID token
    (iss in accounts.google.com / https://accounts.google.com).
    """
    if not id_token or not isinstance(id_token, str):
        return None
    env_mode = os.environ.get("CIVICFIX_ENV", "").strip().upper()
    is_offline = os.environ.get("CIVICFIX_OFFLINE_MODE") == "1"
    is_testing = os.environ.get("CIVICFIX_TESTING") == "1"
    if env_mode == "PRODUCTION" and (is_offline or is_testing):
        raise SecurityConfigurationError(
            "FATAL SECURITY VIOLATION: Offline or testing bypass mode cannot be activated in PRODUCTION environment."
        )
    if (is_offline or is_testing) and not _google_oauth2_certs and not _google_public_certs:
        return None

    allowed_cids = _get_allowed_google_client_ids()
    try:
        unverified_header = jwt.get_unverified_header(id_token)
    except Exception:
        return None
    kid = (unverified_header or {}).get("kid")
    alg = (unverified_header or {}).get("alg")
    if alg != "RS256" or not kid:
        return None

    certs = get_google_oauth2_certs()
    if kid not in certs and _google_public_certs:
        certs = _google_public_certs
    if kid not in certs:
        try:
            certs = get_google_oauth2_certs(force_refresh=True)
        except Exception:
            pass

    if kid in certs:
        try:
            loaded_cert = x509.load_pem_x509_certificate(certs[kid].encode("utf-8"))
            pub_key = loaded_cert.public_key()
            decoded = jwt.decode(
                id_token,
                pub_key,
                algorithms=["RS256"],
                audience=list(allowed_cids),
                issuer=list(ALLOWED_GOOGLE_ISSUERS),
                leeway=60,
                options={
                    "verify_signature": True,
                    "verify_aud": True,
                    "verify_iss": True,
                    "verify_exp": True,
                    "verify_iat": True,
                },
            )
            if not decoded.get("sub"):
                return None
            decoded["uid"] = decoded["sub"]
            return decoded
        except jwt.ExpiredSignatureError:
            logger.warning("[Google GIS Auth] ID token expired.")
            return None
        except jwt.InvalidTokenError as ite:
            logger.warning(f"[Google GIS Auth] ID token rejected: {ite}")
            return None
        except Exception as exc:
            logger.warning(f"[Google GIS Auth] ID token verification exception: {exc}")
            return None

    # Optional fallback to google.oauth2.id_token if available and certs cache missed
    try:
        from google.oauth2 import id_token as g_id_token
        from google.auth.transport import requests as g_requests
        req = g_requests.Request()
        for cid in allowed_cids:
            try:
                info = g_id_token.verify_oauth2_token(id_token, req, cid)
                if info and info.get("iss") in ALLOWED_GOOGLE_ISSUERS and info.get("sub"):
                    info["uid"] = info["sub"]
                    return info
            except Exception:
                continue
    except Exception:
        pass
    return None


def verify_firebase_or_google_id_token(id_token: str, check_revoked: bool = False) -> Optional[Dict[str, Any]]:
    """
    Verifies both Firebase ID tokens (iss == https://securetoken.google.com/<project_id>)
    and direct Google Identity Services (GIS) OAuth ID tokens (iss in https://accounts.google.com, accounts.google.com).
    """
    if not id_token or not isinstance(id_token, str):
        return None
    iss = ""
    try:
        claims = jwt.decode(id_token, options={"verify_signature": False})
        if isinstance(claims, dict):
            iss = str(claims.get("iss") or "").strip()
    except Exception:
        pass

    if iss in ALLOWED_GOOGLE_ISSUERS:
        return verify_google_gis_id_token(id_token)
    return verify_firebase_id_token(id_token, check_revoked=check_revoked)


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

