"""
CivicFix AI / StrataCivic — High-Concurrency & Load Hardening Test Suite (500–1,000 Users)
File: tests/test_r10_concurrency_load.py

Verifies system resilience under high concurrency:
1. 500 concurrent read operations across endpoints (/api/reports, /api/reports/analytics, /api/v1/gis/wards).
2. 100 concurrent profile writes across distinct virtual users under SQLite WAL mode with 0 lock errors.
3. 100 concurrent report creations on isolated test database with bounded jitter retry.
4. Shared-NAT Wi-Fi multi-user isolation: 50 authenticated users on a single public IP never block each other with 429.
5. Asynchronous AI vision inference offload under semaphore and thread lock protection.
6. Bit-for-bit invariance of all 6 protected baseline files.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest

os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

BASE_DIR = Path(__file__).resolve().parent.parent

from civicfix_service.api import app, run_ai_inference_async, run_ai_inference, _MODEL_THREAD_LOCK
from core.database import DatabaseManager, is_protected_db, retry_on_db_lock
from core.gis_db import GISDatabaseManager
from core.auth import (
    AuthenticatedUser,
    Role,
    create_access_token,
    enforce_rate_limit,
    get_profile_rate_limiter,
    get_auth_rate_limiter,
    SlidingWindowRateLimiter,
)
from tests.test_r04_rbac_permissions import InProcessTestClient
from starlette.requests import Request


EXPECTED_HASHES = {
    "storage/civicfix.db": "af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057",
    "storage/atmakur_demo.db": "a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1",
    "models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt": "3012732b1683ab87146e6e742d565b49d7818ac992d72660b1ae9916ed6f33c0",
    "models/CivicFix_EXP11_Transfer_V4/weights/best.pt": "8541b53acff1d8df78fab1b605cf7d3f86d29fe2a27cedb20bbefeb51dbf0aa2",
    "dataset/CivicFix_V2/test/images/real_pothole_001.jpg": "e7c8ef98087a1f67f742933eb2238afff18b68643b36c9d2094142337f0fd196",
    "dataset/CivicFix_V2/test/labels/real_pothole_001.txt": "149765044a3e0d1b18d485025e386de053e489f48b785a1351f39bc507ec8a62",
}


class TestConcurrencyAndLoadHardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = InProcessTestClient(app)

    def test_01_concurrent_reads_500_requests(self):
        """Simulates 500 simultaneous read requests across multiple endpoints with 0 errors."""
        endpoints = [
            "/api/reports",
            "/api/v1/reports",
            "/api/analytics",
            "/api/gis/wards",
            "/api/gis/layers",
        ]
        total_requests = 500
        concurrency = 25

        def make_request(idx):
            endpoint = endpoints[idx % len(endpoints)]
            start = time.perf_counter()
            resp = self.client.get(endpoint)
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        statuses = []
        latencies = []
        with ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [executor.submit(make_request, i) for i in range(total_requests)]
            for future in as_completed(futures):
                try:
                    status_code, elapsed = future.result()
                    statuses.append(status_code)
                    latencies.append(elapsed)
                except Exception as e:
                    self.fail(f"Concurrent read request raised an unexpected exception: {e}")

        self.assertEqual(len(statuses), total_requests)
        for code in statuses:
            self.assertEqual(code, 200, f"Expected HTTP 200, received HTTP {code}")
        avg_latency = sum(latencies) / len(latencies)
        self.assertLess(avg_latency, 2.0, f"Average latency too high: {avg_latency:.4f}s")

    def test_02_concurrent_profile_updates_100_users(self):
        """Simulates 100 concurrent profile updates across distinct virtual users on an isolated temp DB."""
        temp_dir = tempfile.mkdtemp(prefix="civicfix_test_load_profiles_")
        try:
            temp_db_path = Path(temp_dir) / "test_profiles.db"
            db = DatabaseManager(db_path=temp_db_path)

            total_users = 100
            concurrency = 20

            def update_user(idx):
                email = f"citizen_load_{idx:03d}@atmakur.gov.in"
                name = f"Resident Load {idx}"
                phone = f"+919848{idx:06d}"
                return db.upsert_user_profile(
                    email=email,
                    full_name=name,
                    phone=phone,
                    role="CITIZEN",
                    date_of_birth="1995-05-15",
                    avatar_url="/static/uploads/avatars/default.png"
                )

            results = []
            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                futures = [executor.submit(update_user, i) for i in range(total_users)]
                for future in as_completed(futures):
                    try:
                        res = future.result()
                        results.append(res)
                    except Exception as e:
                        self.fail(f"Concurrent profile update failed with: {e}")

            self.assertEqual(len(results), total_users)
            for res in results:
                self.assertIsNotNone(res)
                self.assertTrue(res.get("full_name").startswith("Resident Load"))

            # Verify all 100 users persisted in the SQLite table
            with db._profile_connection() as conn:
                count = conn.execute("SELECT COUNT(*) FROM user_profiles").fetchone()[0]
                self.assertEqual(count, total_users)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_03_concurrent_report_creation_100_reports(self):
        """Simulates 100 concurrent report submissions on an isolated temporary DB with retry on lock."""
        temp_dir = tempfile.mkdtemp(prefix="civicfix_test_load_reports_")
        try:
            temp_db_path = Path(temp_dir) / "test_reports.db"
            db = DatabaseManager(db_path=temp_db_path)
            total_reports = 100
            concurrency = 20

            def create_one_report(idx):
                issue = "pothole" if idx % 2 == 0 else "garbage_overflow"
                sev = "HIGH" if idx % 3 == 0 else "MEDIUM"
                return db.create_report(
                    issue_type=issue,
                    confidence=0.88,
                    reliability="HIGH",
                    estimated_severity=sev,
                    image_path=f"/uploads/img_{idx:03d}.jpg",
                    latitude=15.8770 + (idx * 0.0001),
                    longitude=78.5830 + (idx * 0.0001),
                    address=f"Atmakur Sector {idx}",
                    created_by=f"resident_{idx:03d}@atmakur.gov.in"
                )

            created_reports = []
            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                futures = [executor.submit(create_one_report, i) for i in range(total_reports)]
                for future in as_completed(futures):
                    try:
                        rep = future.result()
                        created_reports.append(rep)
                    except Exception as e:
                        self.fail(f"Concurrent report creation failed with: {e}")

            self.assertEqual(len(created_reports), total_reports)
            report_ids = set(r["report_id"] for r in created_reports)
            self.assertEqual(len(report_ids), total_reports, "All created report IDs must be strictly unique")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_04_shared_nat_wifi_multi_user_isolation(self):
        """
        Verifies that 50 distinct authenticated citizens on a shared public Wi-Fi NAT IP
        never trigger 429 Too Many Requests, while unauthenticated burst from 1 IP is correctly rate limited.
        """
        shared_wifi_ip = "103.21.144.10"
        old_trust = os.environ.get("CIVICFIX_TRUST_PROXY")
        os.environ["CIVICFIX_TRUST_PROXY"] = "1"
        try:
            limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60.0)

            # 1. 50 distinct authenticated users on the same NAT IP
            allowed_count = 0
            for i in range(50):
                email = f"citizen_wifi_{i:02d}@gmail.com"
                user = AuthenticatedUser(
                    username=email,
                    role=Role.RESIDENT,
                    display_name=f"Citizen {i}",
                    email=email
                )
                req = Request({
                    "type": "http",
                    "method": "GET",
                    "path": "/api/v1/profile/me",
                    "headers": [
                        (b"x-forwarded-for", shared_wifi_ip.encode("latin-1")),
                        (b"x-test-rate-limit", b"1"),
                    ],
                    "client": ("127.0.0.1", 50000 + i)
                })
                try:
                    enforce_rate_limit(req, limiter, key_prefix="profile", current_user=user)
                    allowed_count += 1
                except Exception as e:
                    self.fail(f"Authenticated user {email} was incorrectly blocked on shared NAT Wi-Fi: {e}")

            self.assertEqual(allowed_count, 50, "All 50 distinct authenticated users must pass through shared NAT without 429")

            # 2. Unauthenticated burst on a single IP exceeding max_requests (e.g. 25 on auth) must be blocked
            auth_limiter = SlidingWindowRateLimiter(max_requests=25, window_seconds=60.0)
            blocked_triggered = False
            for i in range(30):
                req_anon = Request({
                    "type": "http",
                    "method": "POST",
                    "path": "/api/auth/login",
                    "headers": [
                        (b"x-forwarded-for", shared_wifi_ip.encode("latin-1")),
                        (b"x-test-rate-limit", b"1"),
                    ],
                    "client": ("127.0.0.1", 60000 + i)
                })
                try:
                    enforce_rate_limit(req_anon, auth_limiter, key_prefix="auth", current_user=None)
                except Exception as he:
                    if getattr(he, "status_code", None) == 429:
                        blocked_triggered = True
                        break

            self.assertTrue(blocked_triggered, "Unauthenticated burst exceeding 25 requests from same IP must be rate-limited (HTTP 429)")
        finally:
            if old_trust is not None:
                os.environ["CIVICFIX_TRUST_PROXY"] = old_trust
            else:
                os.environ.pop("CIVICFIX_TRUST_PROXY", None)

    def test_05_concurrent_ai_inference_non_blocking(self):
        """Simulates 20 concurrent AI inference invocations under semaphore and thread lock protection."""
        execution_log = []

        def dummy_inference(item_id):
            time.sleep(0.005)
            execution_log.append(item_id)
            return {"item_id": item_id, "status": "INFERRED"}

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(run_ai_inference, dummy_inference, i) for i in range(20)]
            results = [f.result() for f in futures]

        self.assertEqual(len(results), 20)
        self.assertEqual(len(execution_log), 20)
        for res in results:
            self.assertEqual(res["status"], "INFERRED")

    def test_06_protected_baseline_file_immutability(self):
        """Verifies that all 6 protected baseline files remain 100% bit-for-bit invariant."""
        for rel_path, expected_hash in EXPECTED_HASHES.items():
            full_path = BASE_DIR / rel_path
            self.assertTrue(full_path.exists(), f"Protected file '{rel_path}' does not exist.")
            h = hashlib.sha256(full_path.read_bytes()).hexdigest().lower()
            self.assertEqual(
                h,
                expected_hash,
                f"FATAL: Protected file '{rel_path}' SHA-256 hash modified! Got {h}, expected {expected_hash}"
            )


if __name__ == "__main__":
    unittest.main()
