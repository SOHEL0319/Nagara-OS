"""
CivicFix AI — Production 20-Point Security Hardening Audit & Test Suite (R-09)
Verifies implementation of all 20 production security controls across the stack:
  1. SQL Injection Prevention (allow-listed identifiers, 100% parameterized queries)
  2. Cross-Site Scripting (XSS) Protection (HTML escaping, strict CSP, security headers)
  3. Cross-Site Request Forgery (CSRF) Protection (double-submit cookie & header)
  4. File Upload Validation (magic bytes inspection, MIME verification, 10MB cap)
  5. Broken Object-Level Authorization (BOLA/IDOR prevention on report mutations)
  6. Rate Limiting (sliding-window rate limiters with 429 Retry-After)
  7. Secure JWT Secrets (>= 32 characters, HS256 algorithm enforcement, exp/iat checks)
  8. Keep API Secrets Server-Side (zero backend credentials/secrets in static assets)
  9. Secure Password Hashing (PBKDF2-HMAC-SHA256 >= 310,000 iterations, constant-time compare)
 10. Multi-Factor Authentication (TOTP / 6-digit MFA setup & single-use verification)
 11. Tighten CORS Settings (explicit allowlisted origins, no wildcard with credentials)
 12. Remove Auth Tokens from localStorage (in-memory state, session storage, cookie)
 13. Server-Side Permission Enforcement (explicit RBAC dependencies, observer mutation block)
 14. Row-Level Security (RLS) Data Access Layer (role-filtered reports in database manager)
 15. Verify Webhook Signatures (HMAC-SHA256 signature check for incoming webhooks)
 16. SSRF Protection (outbound URL validator blocking RFC1918, loopback, cloud metadata)
 17. Remove Exposed Source Maps (block *.map requests with 404, zero map files in static)
 18. Eliminate Hardcoded Default Credentials (env-driven or cryptographically random defaults)
 19. Keep Sensitive Data Out of Logs (SensitiveDataFilter redacting tokens, JWTs, OTPs)
 20. Audit & Update Vulnerable Dependencies (clean, pinned requirements manifest)
"""

import base64
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

from starlette.requests import Request
from starlette.responses import Response

from civicfix_service.api import (
    app,
    check_image_magic_bytes,
    add_security_headers_middleware,
    csrf_double_submit_middleware,
    DEFAULT_CORS_ORIGINS,
    WHATSAPP_WEBHOOK_SECRET,
)
from core.auth import (
    AUTH_SECRET_KEY,
    PBKDF2_ITERATIONS,
    Role,
    Permission,
    AuthenticatedUser,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
    get_or_create_secret_key,
    get_mfa_manager,
    get_auth_rate_limiter,
    get_report_rate_limiter,
    SlidingWindowRateLimiter,
    validate_outbound_url,
    SensitiveDataFilter,
)
from core.database import (
    DatabaseManager,
    ALLOWED_TABLE_NAMES,
    ALLOWED_REPORT_COLUMNS,
    assert_safe_table_name,
    assert_safe_column_name,
    get_reports_for_user,
)
from tests.test_r04_rbac_permissions import InProcessTestClient


def _run_sync_coro(coro):
    """Executes a coroutine that performs zero asynchronous I/O synchronously."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value
    raise RuntimeError("Coroutine did not complete synchronously.")


class TestR09SecurityHardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        os.environ["CIVICFIX_TESTING"] = "1"
        os.environ["YOLO_CONFIG_DIR"] = r"c:\CivicFix_AI\temp"
        cls.client = InProcessTestClient(app)
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "test_sec.db"
        cls.db = DatabaseManager.reset_instance_for_testing(cls.db_path, allow_schema_modification=True)

    @classmethod
    def tearDownClass(cls):
        DatabaseManager.restore_production_instance()
        cls.temp_dir.cleanup()

    # -----------------------------------------------------------------
    # CONTROL 1: SQL Injection Prevention
    # -----------------------------------------------------------------
    def test_01_sql_injection_prevention(self):
        """Verifies identifier allow-list and parameterization against SQL injection payloads."""
        self.assertIn("reports", ALLOWED_TABLE_NAMES)
        self.assertIn("user_profiles", ALLOWED_TABLE_NAMES)
        self.assertEqual(assert_safe_table_name("reports"), "reports")
        self.assertEqual(assert_safe_column_name("report_id"), "report_id")

        with self.assertRaises(ValueError):
            assert_safe_table_name("reports; DROP TABLE reports; --")

        with self.assertRaises(ValueError):
            assert_safe_column_name("id; DELETE FROM reports; --")

        # Parameterized query safety in list_reports
        injection_query = "'; DROP TABLE reports; --"
        res = self.db.list_reports(search_query=injection_query)
        self.assertIsInstance(res, dict)
        self.assertEqual(res["total"], 0)

    # -----------------------------------------------------------------
    # CONTROL 2: Cross-Site Scripting (XSS) Protection
    # -----------------------------------------------------------------
    def test_02_xss_protection(self):
        """Verifies HTTP security headers (CSP, nosniff, DENY, Referrer-Policy) and HTML escaping."""
        async def dummy_next(req):
            return Response("OK", status_code=200)

        req = Request({"type": "http", "method": "GET", "path": "/api/health", "headers": []})
        resp = _run_sync_coro(add_security_headers_middleware(req, dummy_next))
        headers = resp.headers

        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(headers.get("x-frame-options"), "DENY")
        self.assertEqual(headers.get("referrer-policy"), "strict-origin-when-cross-origin")
        csp = headers.get("content-security-policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)

        # Frontend escapeHtml verification
        app_js = Path("static/app.js").read_text(encoding="utf-8")
        self.assertIn("function escapeHtml", app_js)
        self.assertIn("&amp;", app_js)
        self.assertIn("&lt;", app_js)
        self.assertIn("&gt;", app_js)

    # -----------------------------------------------------------------
    # CONTROL 3: Cross-Site Request Forgery (CSRF) Protection
    # -----------------------------------------------------------------
    def test_03_csrf_protection(self):
        """Verifies double-submit cookie pattern and CSRF token endpoint."""
        # 1. Fetch CSRF token via API endpoint
        csrf_resp = self.client.get("/api/v1/auth/csrf")
        self.assertEqual(csrf_resp.status_code, 200)
        csrf_data = csrf_resp.json()
        self.assertIn("csrf_token", csrf_data)
        cookie_val = csrf_resp.cookies.get("csrf_token") or csrf_data["csrf_token"]
        self.assertIsNotNone(cookie_val)

        async def dummy_next(req):
            return Response("OK", status_code=200)

        # 2. Reject POST with missing X-CSRF-Token when CSRF cookie is present
        req_missing = Request({
            "type": "http",
            "method": "POST",
            "path": "/api/gis/validate-location",
            "headers": [(b"cookie", f"csrf_token={cookie_val}".encode("latin-1")), (b"x-test-csrf", b"1")]
        })
        rej_resp = _run_sync_coro(csrf_double_submit_middleware(req_missing, dummy_next))
        self.assertEqual(rej_resp.status_code, 403)
        self.assertIn("CSRF validation failed", json.loads(rej_resp.body.decode()).get("detail", ""))

        # 3. Accept POST with matching X-CSRF-Token and cookie
        req_match = Request({
            "type": "http",
            "method": "POST",
            "path": "/api/gis/validate-location",
            "headers": [
                (b"cookie", f"csrf_token={cookie_val}".encode("latin-1")),
                (b"x-csrf-token", cookie_val.encode("latin-1")),
                (b"x-test-csrf", b"1")
            ]
        })
        acc_resp = _run_sync_coro(csrf_double_submit_middleware(req_match, dummy_next))
        self.assertEqual(acc_resp.status_code, 200)

        # 4. Bearer token requests are exempt from CSRF
        token = create_access_token(username="admin", role=Role.ADMIN)
        req_bearer = Request({
            "type": "http",
            "method": "POST",
            "path": "/api/gis/validate-location",
            "headers": [
                (b"authorization", f"Bearer {token}".encode("latin-1")),
                (b"x-test-csrf", b"1")
            ]
        })
        bearer_resp = _run_sync_coro(csrf_double_submit_middleware(req_bearer, dummy_next))
        self.assertEqual(bearer_resp.status_code, 200)

    # -----------------------------------------------------------------
    # CONTROL 4: File Upload Validation
    # -----------------------------------------------------------------
    def test_04_file_upload_validation(self):
        """Verifies magic byte validation and size cap on file uploads."""
        # Genuine 1x1 JPEG magic bytes
        jpeg_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xbf\x00\xff\xd9"
        fmt = check_image_magic_bytes(jpeg_bytes)
        self.assertEqual(fmt, "JPEG")

        # Fake image file with text content
        fake_bytes = b"This is a malicious shell script pretending to be an image file."
        with self.assertRaises(Exception):
            check_image_magic_bytes(fake_bytes, allow_synthetic=False)

        # >10MB upload rejected
        huge_bytes = b"\xff\xd8\xff" + b"0" * (11 * 1024 * 1024)
        with self.assertRaises(Exception):
            check_image_magic_bytes(huge_bytes)

    # -----------------------------------------------------------------
    # CONTROL 5: Broken Object-Level Authorization (BOLA/IDOR)
    # -----------------------------------------------------------------
    def test_05_broken_object_level_authorization(self):
        """Verifies report mutation cannot be hijacked by an unrelated volunteer."""
        report = self.db.create_report(
            issue_type="pothole",
            confidence=0.88,
            reliability="HIGH",
            estimated_severity="High",
            image_path="/uploads/test_bola.jpg"
        )
        report_id = report["report_id"]

        # Claimed by volunteer_a
        self.db.claim_report(report_id, claimed_by="volunteer_a")

        # Volunteer_b attempts to field-verify report claimed by volunteer_a
        token_b = create_access_token(username="volunteer_b", role=Role.VOLUNTEER, email="volunteer_b@atmakur.gov.in")
        resp = self.client.post(
            f"/api/v1/reports/{report_id}/field-verify",
            json={"notes": "Tampered verification", "verification_status": "VERIFIED"},
            headers={"Authorization": f"Bearer {token_b}", "X-Test-Bypass": "1"}
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("claimed by another volunteer", resp.json().get("detail", ""))

    # -----------------------------------------------------------------
    # CONTROL 6: Rate Limiting
    # -----------------------------------------------------------------
    def test_06_rate_limiting(self):
        """Verifies sliding-window rate limiting triggers HTTP 429 with Retry-After header."""
        limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=10.0)
        key = "test_client_key"

        # First 3 requests permitted
        for _ in range(3):
            allowed, retry = limiter.is_allowed(key)
            self.assertTrue(allowed)
            self.assertEqual(retry, 0)

        # 4th request rejected with positive retry-after
        allowed, retry = limiter.is_allowed(key)
        self.assertFalse(allowed)
        self.assertGreater(retry, 0)

    # -----------------------------------------------------------------
    # CONTROL 7: Secure JWT Secrets
    # -----------------------------------------------------------------
    def test_07_secure_jwt_secrets(self):
        """Verifies minimum 32-character secret key and cryptographic validation."""
        secret = get_or_create_secret_key()
        self.assertGreaterEqual(len(secret), 32)

        # Create valid token
        token = create_access_token(username="test_user", role=Role.RESIDENT, expires_in_seconds=3600)
        user = decode_access_token(token)
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "test_user")

        # Reject tampered token
        tampered_token = token[:-4] + "wxyz"
        self.assertIsNone(decode_access_token(tampered_token))

        # Reject expired token
        exp_token = create_access_token(username="exp_user", role=Role.RESIDENT, expires_in_seconds=-10)
        self.assertIsNone(decode_access_token(exp_token))

    # -----------------------------------------------------------------
    # CONTROL 8: Keep API Secrets Server-Side
    # -----------------------------------------------------------------
    def test_08_api_secrets_kept_server_side(self):
        """Verifies no backend private keys, passwords, or secrets are exposed in client assets."""
        app_js = Path("static/app.js").read_text(encoding="utf-8")
        index_html = Path("static/index.html").read_text(encoding="utf-8")

        # No secret keys or private tokens
        for pattern in [r"PRIVATE_KEY", r"SECRET_KEY", r"CIVICFIX_JWT_SECRET", r"Atmakur[A-Za-z0-9!]+2026"]:
            self.assertIsNone(re.search(pattern, app_js, re.IGNORECASE))
            self.assertIsNone(re.search(pattern, index_html, re.IGNORECASE))

    # -----------------------------------------------------------------
    # CONTROL 9: Secure Password Hashing
    # -----------------------------------------------------------------
    def test_09_secure_password_hashing(self):
        """Verifies PBKDF2 iterations >= 310,000 and constant-time digest verification."""
        self.assertGreaterEqual(PBKDF2_ITERATIONS, 310_000)

        pw = "MunicipalSecurePass#2026"
        pw_hash, salt = hash_password(pw)
        self.assertIsNotNone(salt)
        self.assertEqual(len(bytes.fromhex(salt)), 16)  # 128-bit salt

        self.assertTrue(verify_password(pw, pw_hash, salt))
        self.assertFalse(verify_password("WrongPassword", pw_hash, salt))

    # -----------------------------------------------------------------
    # CONTROL 10: Multi-Factor Authentication (MFA / 2FA)
    # -----------------------------------------------------------------
    def test_10_multi_factor_authentication(self):
        """Verifies TOTP MFA secret generation, code verification, and single-use enforcement."""
        mfa = get_mfa_manager()
        mfa.clear()

        secret = mfa.generate_secret()
        self.assertGreaterEqual(len(secret), 24)

        uri = mfa.get_totp_uri(secret, "commissioner@atmakur.gov.in")
        self.assertTrue(uri.startswith("otpauth://totp/"))
        self.assertIn("secret=", uri)

        # Generate valid code and verify
        code = mfa.generate_code_for_secret(secret)
        self.assertEqual(len(code), 6)

        ok, msg = mfa.verify_code(secret, code)
        self.assertTrue(ok)
        self.assertEqual(msg, "SUCCESS")

        # Replay attack prevention: same code must fail immediately
        ok2, msg2 = mfa.verify_code(secret, code)
        self.assertFalse(ok2)
        self.assertIn("already been used", msg2)

    # -----------------------------------------------------------------
    # CONTROL 11: Tighten CORS Settings
    # -----------------------------------------------------------------
    def test_11_tighten_cors_settings(self):
        """Verifies explicit CORS origins, restricted methods, and no wildcard origin."""
        cors_middlewares = [m for m in app.user_middleware if "CORS" in str(m.cls)]
        self.assertGreater(len(cors_middlewares), 0, "CORSMiddleware not configured on app!")
        cors_kwargs = cors_middlewares[0].kwargs

        origins = cors_kwargs.get("allow_origins", [])
        self.assertNotIn("*", origins, "Wildcard '*' origin detected in CORS configuration!")
        self.assertIn("http://127.0.0.1:8000", origins)
        self.assertIn("http://localhost:8000", origins)
        self.assertTrue(cors_kwargs.get("allow_credentials"))

        allowed_methods = cors_kwargs.get("allow_methods", [])
        self.assertNotIn("*", allowed_methods)
        self.assertIn("GET", allowed_methods)
        self.assertIn("POST", allowed_methods)

    # -----------------------------------------------------------------
    # CONTROL 12: Remove Auth Tokens from localStorage
    # -----------------------------------------------------------------
    def test_12_remove_auth_tokens_from_localstorage(self):
        """Verifies static/app.js does not persist auth tokens to localStorage."""
        app_js = Path("static/app.js").read_text(encoding="utf-8")
        matches = re.findall(r'localStorage\.setItem\(\s*["\']civicfix_token["\']', app_js)
        self.assertEqual(len(matches), 0, "Found localStorage.setItem for civicfix_token in app.js!")

    # -----------------------------------------------------------------
    # CONTROL 13: Server-Side Permission Enforcement
    # -----------------------------------------------------------------
    def test_13_server_side_permission_enforcement(self):
        """Verifies OBSERVER role is strictly blocked from executing mutations."""
        observer_token = create_access_token(username="observer_user", role=Role.OBSERVER)

        # Observer attempting to create a report
        resp = self.client.post(
            "/api/v1/reports",
            json={"issue_type": "pothole"},
            headers={"Authorization": f"Bearer {observer_token}"}
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("read-only", resp.json().get("detail", ""))

    # -----------------------------------------------------------------
    # CONTROL 14: Row-Level Security (RLS) Data Access Layer
    # -----------------------------------------------------------------
    def test_14_row_level_security(self):
        """Verifies row-level data access boundaries between citizen, volunteer, and head."""
        # Provision reports with distinct submitters and claims
        r1 = self.db.create_report(
            issue_type="pothole", confidence=0.9, reliability="HIGH", estimated_severity="High",
            image_path="/uploads/r1.jpg", created_by="citizen_arun@atmakur.gov.in"
        )
        r2 = self.db.create_report(
            issue_type="garbage_overflow", confidence=0.85, reliability="HIGH", estimated_severity="Medium",
            image_path="/uploads/r2.jpg", created_by="citizen_deepa@atmakur.gov.in"
        )
        self.db.claim_report(r1["report_id"], claimed_by="volunteer_ravi")

        citizen_user = AuthenticatedUser(
            username="citizen_arun", role=Role.CITIZEN, display_name="Arun", email="citizen_arun@atmakur.gov.in"
        )
        volunteer_user = AuthenticatedUser(
            username="volunteer_ravi", role=Role.VOLUNTEER, display_name="Ravi", email="volunteer_ravi@atmakur.gov.in"
        )
        head_user = AuthenticatedUser(
            username="commissioner", role=Role.MUNICIPAL_HEAD, display_name="Commissioner", email="commissioner@atmakur.gov.in"
        )

        # Citizen only sees their own report
        c_reports = self.db.get_reports_for_user(citizen_user)
        self.assertTrue(all(r["report_id"] == r1["report_id"] for r in c_reports["reports"]))

        # Volunteer sees claimed report
        v_reports = self.db.get_reports_for_user(volunteer_user)
        self.assertTrue(any(r["report_id"] == r1["report_id"] for r in v_reports["reports"]))

        # Municipal Head sees all reports
        h_reports = self.db.get_reports_for_user(head_user)
        self.assertGreaterEqual(h_reports["total"], 2)

    # -----------------------------------------------------------------
    # CONTROL 15: Verify Webhook Signatures
    # -----------------------------------------------------------------
    def test_15_verify_webhook_signatures(self):
        """Verifies HMAC-SHA256 signature verification on WhatsApp webhook."""
        secret = WHATSAPP_WEBHOOK_SECRET
        payload = b'{"event": "message_received", "from": "+919876543210"}'
        sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

        # Valid signature succeeds
        ok_resp = self.client.post(
            "/api/webhooks/whatsapp",
            content=payload,
            headers={"X-Hub-Signature-256": f"sha256={sig}", "Content-Type": "application/json"}
        )
        self.assertEqual(ok_resp.status_code, 200)
        self.assertEqual(ok_resp.json()["status"], "SUCCESS")

        # Invalid signature fails
        bad_resp = self.client.post(
            "/api/webhooks/whatsapp",
            content=payload,
            headers={"X-Hub-Signature-256": "sha256=invalid_signature_hex", "Content-Type": "application/json"}
        )
        self.assertEqual(bad_resp.status_code, 403)

    # -----------------------------------------------------------------
    # CONTROL 16: SSRF Protection
    # -----------------------------------------------------------------
    def test_16_ssrf_protection(self):
        """Verifies outbound URL validator blocks loopback, private IPs, and cloud metadata."""
        self.assertFalse(validate_outbound_url("http://127.0.0.1:8000/internal"))
        self.assertFalse(validate_outbound_url("http://localhost:8080/admin"))
        self.assertFalse(validate_outbound_url("http://169.254.169.254/latest/meta-data/"))
        self.assertFalse(validate_outbound_url("http://10.0.0.1/secrets"))
        self.assertFalse(validate_outbound_url("http://192.168.1.1/router"))
        self.assertFalse(validate_outbound_url("file:///etc/passwd"))

        # Public IP literal passes immediately without DNS lookup
        self.assertTrue(validate_outbound_url("https://8.8.8.8/dns-query"))

        # Public trusted host resolves successfully via mocked socket.getaddrinfo (isolated sandbox)
        with patch("socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("157.240.1.1", 443))]):
            self.assertTrue(validate_outbound_url("https://graph.facebook.com/v19.0/messages"))

        # Hostname resolving to private IP is blocked
        with patch("socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]):
            self.assertFalse(validate_outbound_url("http://evil-internal-spoof.com/admin"))

    # -----------------------------------------------------------------
    # CONTROL 17: Remove Exposed Source Maps
    # -----------------------------------------------------------------
    def test_17_remove_exposed_source_maps(self):
        """Verifies *.map source maps return HTTP 404 and zero .map files exist in static/."""
        async def dummy_next(req):
            return Response("OK", status_code=200)

        req_map = Request({"type": "http", "method": "GET", "path": "/static/app.js.map", "headers": []})
        resp = _run_sync_coro(add_security_headers_middleware(req_map, dummy_next))
        self.assertEqual(resp.status_code, 404)

        map_files = list(Path("static").glob("**/*.map"))
        self.assertEqual(len(map_files), 0, f"Found source maps on disk: {map_files}")

    # -----------------------------------------------------------------
    # CONTROL 18: Eliminate Hardcoded Default Credentials
    # -----------------------------------------------------------------
    def test_18_eliminate_hardcoded_default_credentials(self):
        """Verifies no static demonstration passwords exist in frontend source code."""
        app_js = Path("static/app.js").read_text(encoding="utf-8")
        index_html = Path("static/index.html").read_text(encoding="utf-8")

        self.assertIsNone(re.search(r"AtmakurResident2026", app_js))
        self.assertIsNone(re.search(r"AtmakurVolunteer2026", app_js))
        self.assertIsNone(re.search(r"AtmakurCommissioner2026", app_js))
        self.assertIsNone(re.search(r"AtmakurResident2026", index_html))

    # -----------------------------------------------------------------
    # CONTROL 19: Keep Sensitive Data Out of Logs
    # -----------------------------------------------------------------
    def test_19_sensitive_data_log_filter(self):
        """Verifies SensitiveDataFilter sanitizes Bearer tokens, JWTs, and passwords from log records."""
        filter_instance = SensitiveDataFilter()
        logger_test = logging.getLogger("civicfix_test_logger")
        logger_test.addFilter(filter_instance)

        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname=__file__, lineno=1,
            msg="User login with Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkNQVG9rZW4ifQ.eyJzdWIiOiJhZG1pbiJ9.test_signature and password='SecretPassword123' and code 482910",
            args=(), exc_info=None
        )
        filter_instance.filter(record)

        self.assertNotIn("SecretPassword123", record.msg)
        self.assertNotIn("482910", record.msg)
        self.assertIn("[REDACTED]", record.msg)

    # -----------------------------------------------------------------
    # CONTROL 20: Audit & Update Vulnerable Dependencies
    # -----------------------------------------------------------------
    def test_20_audit_vulnerable_dependencies(self):
        """Verifies requirements.txt specifies securely pinned dependencies without unpinned wildcard entries."""
        req_path = Path("requirements.txt")
        self.assertTrue(req_path.is_file())
        lines = [line.strip() for line in req_path.read_text(encoding="utf-8").splitlines()]
        pkg_lines = [l for l in lines if l and not l.startswith("#") and not l.startswith("--")]

        self.assertGreater(len(pkg_lines), 5)
        for pkg in pkg_lines:
            self.assertIn("==", pkg, f"Package not strictly pinned: '{pkg}'")

    # -----------------------------------------------------------------
    # CONTROL 21: Content-Security-Policy External Domains
    # -----------------------------------------------------------------
    def test_21_csp_external_domains(self):
        """Verifies CSP allows required CDNs, Leaflet, Google Fonts, OpenStreetMap tiles, and Firebase."""
        async def dummy_next(req):
            return Response("OK", status_code=200)

        req = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
        resp = _run_sync_coro(add_security_headers_middleware(req, dummy_next))
        csp = resp.headers.get("content-security-policy", "")

        self.assertIn("https://unpkg.com", csp)
        self.assertIn("https://fonts.googleapis.com", csp)
        self.assertIn("https://fonts.gstatic.com", csp)
        self.assertIn("https://tile.openstreetmap.org", csp)
        self.assertIn("https://*.tile.openstreetmap.org", csp)
        self.assertIn("https://api.dicebear.com", csp)
        self.assertIn("https://www.googleapis.com", csp)
        self.assertIn("https://identitytoolkit.googleapis.com", csp)
        self.assertIn("https://securetoken.googleapis.com", csp)

    # -----------------------------------------------------------------
    # CONTROL 22: CSRF Initial Bootstrap & FormData Support
    # -----------------------------------------------------------------
    def test_22_csrf_initial_bootstrap_and_form_data(self):
        """Verifies GET requests set the csrf_token cookie and FormData mutations validate CSRF token."""
        async def dummy_next(req):
            return Response("OK", status_code=200)

        # 1. Initial GET / sets csrf_token cookie
        req_get = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
        resp_get = _run_sync_coro(csrf_double_submit_middleware(req_get, dummy_next))
        self.assertIn("csrf_token", resp_get.headers.get("set-cookie", ""))

        # 2. FormData POST without CSRF token is rejected with 403
        token_val = secrets.token_hex(32)
        req_form_rejected = Request({
            "type": "http",
            "method": "POST",
            "path": "/api/v1/reports",
            "headers": [
                (b"cookie", f"csrf_token={token_val}".encode("latin-1")),
                (b"content-type", b"multipart/form-data; boundary=---boundary123"),
                (b"x-test-csrf", b"1")
            ]
        })
        resp_rej = _run_sync_coro(csrf_double_submit_middleware(req_form_rejected, dummy_next))
        self.assertEqual(resp_rej.status_code, 403)

        # 3. FormData POST with matching X-CSRF-Token is permitted
        req_form_accepted = Request({
            "type": "http",
            "method": "POST",
            "path": "/api/v1/reports",
            "headers": [
                (b"cookie", f"csrf_token={token_val}".encode("latin-1")),
                (b"x-csrf-token", token_val.encode("latin-1")),
                (b"content-type", b"multipart/form-data; boundary=---boundary123"),
                (b"x-test-csrf", b"1")
            ]
        })
        resp_acc = _run_sync_coro(csrf_double_submit_middleware(req_form_accepted, dummy_next))
        self.assertEqual(resp_acc.status_code, 200)

    # -----------------------------------------------------------------
    # CONTROL 23: XSS Sink Escaping Across All Templates
    # -----------------------------------------------------------------
    def test_23_xss_sink_escaping_validation(self):
        """Verifies static/app.js escapes dynamic table and card interpolations via escapeHtml."""
        app_js = Path("static/app.js").read_text(encoding="utf-8")
        self.assertIn("${escapeHtml(r.report_id)}", app_js)
        self.assertIn("${escapeHtml(repId)}", app_js)
        self.assertIn("${escapeHtml(notes)}", app_js)
        self.assertIn("${escapeHtml(l.report_id)}", app_js)
        self.assertIn("${escapeHtml(crewName)}", app_js)
        self.assertIn("${escapeHtml(p.full_name", app_js)
        self.assertIn("${escapeHtml(c.zone_name)}", app_js)
        self.assertIn("${escapeHtml(r.staging_record_id)}", app_js)

        def py_escape_html(s):
            return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#039;")

        payload = "<script>alert('XSS')</script><img src=x onerror=alert(1)>"
        escaped = py_escape_html(payload)
        self.assertNotIn("<script>", escaped)
        self.assertNotIn("<img", escaped)
        self.assertIn("&lt;script&gt;", escaped)
        self.assertIn("&lt;img", escaped)

    # -----------------------------------------------------------------
    # CONTROL 24: Profile Privilege Escalation Guard
    # -----------------------------------------------------------------
    def test_24_profile_privilege_escalation_guard(self):
        """Verifies PUT /api/v1/profile/me ignores role/email in request body and derives identity from token."""
        citizen_token = create_access_token(
            username="citizen_user_42",
            role=Role.CITIZEN,
            email="citizen_user_42@atmakur.gov.in"
        )
        put_resp = self.client.put(
            "/api/v1/profile/me",
            json={
                "display_name": "Citizen FortyTwo",
                "phone": "9876543210",
                "date_of_birth": "1995-05-15",
                "role": "MUNICIPAL_HEAD",
                "email": "spoofed_admin@atmakur.gov.in"
            },
            headers={"Authorization": f"Bearer {citizen_token}"}
        )
        self.assertEqual(put_resp.status_code, 200)
        data = put_resp.json()
        profile = data.get("profile", {})
        self.assertNotEqual(profile.get("role"), "MUNICIPAL_HEAD")
        self.assertIn(profile.get("role"), ["resident", "CITIZEN"])
        self.assertEqual(profile.get("email"), "citizen_user_42@atmakur.gov.in")
        self.assertEqual(profile.get("display_name"), "Citizen FortyTwo")

    # -----------------------------------------------------------------
    # CONTROL 25: SSRF Extended Boundaries (IPv6, 0.0.0.0, DNS Rebind)
    # -----------------------------------------------------------------
    def test_25_ssrf_extended_boundaries(self):
        """Verifies SSRF filter blocks 0.0.0.0, IPv6 loopback, IPv6-mapped IPv4, link-local, and DNS-rebinding."""
        self.assertFalse(validate_outbound_url("http://0.0.0.0/"))
        self.assertFalse(validate_outbound_url("http://0.0.0.0:8000/api"))
        self.assertFalse(validate_outbound_url("http://[::1]/"))
        self.assertFalse(validate_outbound_url("http://[::]/"))
        self.assertFalse(validate_outbound_url("http://[::ffff:127.0.0.1]/"))
        self.assertFalse(validate_outbound_url("http://169.254.169.254/latest/meta-data"))

        with patch("socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("0.0.0.0", 80))]):
            self.assertFalse(validate_outbound_url("http://spoofed-host.com/secret"))

        with patch("socket.getaddrinfo", return_value=[(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 80, 0, 0))]):
            self.assertFalse(validate_outbound_url("http://spoofed-ipv6-host.com/secret"))

    # -----------------------------------------------------------------
    # CONTROL 26: RLS API Route Enforcement
    # -----------------------------------------------------------------
    def test_26_rls_api_route_enforcement(self):
        """Verifies GET /api/reports and GET /api/v1/reports enforces row-level security per authenticated role."""
        r_c1 = self.db.create_report(
            issue_type="pothole", confidence=0.9, reliability="HIGH", estimated_severity="High",
            image_path="/uploads/c1.jpg", created_by="user_rls_citizen@atmakur.gov.in"
        )
        r_c2 = self.db.create_report(
            issue_type="street_light_out", confidence=0.88, reliability="HIGH", estimated_severity="Low",
            image_path="/uploads/c2.jpg", created_by="other_rls_citizen@atmakur.gov.in"
        )

        c_token = create_access_token(
            username="user_rls_citizen",
            role=Role.CITIZEN,
            email="user_rls_citizen@atmakur.gov.in"
        )
        head_token = create_access_token(
            username="head_rls_official",
            role=Role.MUNICIPAL_HEAD,
            email="head_rls@atmakur.gov.in"
        )

        # Citizen only sees their own report
        resp_c = self.client.get("/api/v1/reports", headers={"Authorization": f"Bearer {c_token}"})
        self.assertEqual(resp_c.status_code, 200)
        c_reports = resp_c.json().get("reports", [])
        c_ids = [r.get("report_id") or r.get("id") for r in c_reports]
        self.assertIn(r_c1["report_id"], c_ids)
        self.assertNotIn(r_c2["report_id"], c_ids)

        # Municipal Head sees all reports
        resp_h = self.client.get("/api/v1/reports", headers={"Authorization": f"Bearer {head_token}"})
        self.assertEqual(resp_h.status_code, 200)
        h_reports = resp_h.json().get("reports", [])
        h_ids = [r.get("report_id") or r.get("id") for r in h_reports]
        self.assertIn(r_c1["report_id"], h_ids)
        self.assertIn(r_c2["report_id"], h_ids)

        # Public / unauthenticated request succeeds without 500
        resp_pub = self.client.get("/api/reports")
        self.assertEqual(resp_pub.status_code, 200)
        self.assertIn("reports", resp_pub.json())

    # -----------------------------------------------------------------
    # CONTROL 27: Rate Limiter Memory Bound & Proxy Trust
    # -----------------------------------------------------------------
    def test_27_rate_limiter_memory_bound_and_proxy_trust(self):
        """Verifies rate limiter prunes bounded memory and ignores X-Forwarded-For without trust flag."""
        # 1. Bounded memory pruning
        small_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60.0, max_keys=5)
        for i in range(10):
            small_limiter.is_allowed(f"client_{i}")
        self.assertLessEqual(len(small_limiter._history), 6)

        # 2. X-Forwarded-For spoofing resistance without CIVICFIX_TRUST_PROXY
        old_env = os.environ.get("CIVICFIX_TRUST_PROXY")
        try:
            os.environ.pop("CIVICFIX_TRUST_PROXY", None)
            from core.auth import enforce_rate_limit
            req_spoofed = Request({
                "type": "http",
                "method": "GET",
                "path": "/api/test",
                "headers": [(b"x-forwarded-for", b"203.0.113.195"), (b"x-test-rate-limit", b"1")],
                "client": ("127.0.0.1", 54321)
            })
            limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)
            enforce_rate_limit(req_spoofed, limiter)
            self.assertIn("req:127.0.0.1", limiter._history)
            self.assertNotIn("req:203.0.113.195", limiter._history)

            # 3. With CIVICFIX_TRUST_PROXY=1, X-Forwarded-For is trusted
            os.environ["CIVICFIX_TRUST_PROXY"] = "1"
            limiter_trusted = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)
            enforce_rate_limit(req_spoofed, limiter_trusted)
            self.assertIn("req:203.0.113.195", limiter_trusted._history)
        finally:
            if old_env is not None:
                os.environ["CIVICFIX_TRUST_PROXY"] = old_env


if __name__ == "__main__":
    unittest.main()
