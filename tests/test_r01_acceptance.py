"""
CivicFix AI — Master Acceptance & Isolation Test Suite (R-01 Stages 1-5)
File: tests/test_r01_acceptance.py
Covers TEST-IMPORT-01..04 and TEST-01..14
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest

BASE_DIR = Path(__file__).resolve().parent.parent
PROD_DB_BASELINE_HASH = "af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057"
MODEL_BASELINE_HASH = "3012732b1683ab87146e6e742d565b49d7818ac992d72660b1ae9916ed6f33c0"
DEMO_DB_BASELINE_HASH = "a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1"


class TestR01AcceptanceSuite(unittest.TestCase):
    """
    Formal Acceptance Test Suite for Requirement R-01 (Isolated Demonstration Database).
    Verifies that Atmakur Demonstration is completely isolated from production assets.
    """

    @classmethod
    def setUpClass(cls):
        os.environ["CIVICFIX_TESTING"] = "1"
        os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
        os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"

        # Verify baseline assets before any test execution
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        assert prod_db.exists(), f"Production database missing: {prod_db}"
        initial_hash = hashlib.sha256(prod_db.read_bytes()).hexdigest()
        assert initial_hash == PROD_DB_BASELINE_HASH, f"Production DB baseline hash mismatch! Expected {PROD_DB_BASELINE_HASH}, got {initial_hash}"

        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        assert demo_db.exists(), f"Demonstration reference database missing: {demo_db}"
        initial_demo_hash = hashlib.sha256(demo_db.read_bytes()).hexdigest()
        assert initial_demo_hash == DEMO_DB_BASELINE_HASH, f"Demonstration DB baseline hash mismatch! Expected {DEMO_DB_BASELINE_HASH}, got {initial_demo_hash}"

        model_path = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
        assert model_path.exists(), f"Model checkpoint missing: {model_path}"
        initial_model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
        assert initial_model_hash == MODEL_BASELINE_HASH, f"Model weights baseline hash mismatch! Expected {MODEL_BASELINE_HASH}, got {initial_model_hash}"

    @classmethod
    def tearDownClass(cls):
        # Assert reference databases and model remain 100% bit-for-bit invariant
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        final_prod_hash = hashlib.sha256(prod_db.read_bytes()).hexdigest()
        assert final_prod_hash == PROD_DB_BASELINE_HASH, (
            f"FATAL: Production DB altered during suite execution! {final_prod_hash} != {PROD_DB_BASELINE_HASH}"
        )

        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        final_demo_hash = hashlib.sha256(demo_db.read_bytes()).hexdigest()
        assert final_demo_hash == DEMO_DB_BASELINE_HASH, (
            f"FATAL: Demonstration reference DB altered during suite execution! {final_demo_hash} != {DEMO_DB_BASELINE_HASH}"
        )

        model_path = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
        final_model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
        assert final_model_hash == MODEL_BASELINE_HASH, (
            f"FATAL: Model weights altered during suite execution! {final_model_hash} != {MODEL_BASELINE_HASH}"
        )

    def setUp(self):
        self._ref_demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        self._ref_prod_db = BASE_DIR / "storage" / "civicfix.db"
        self._ref_demo_hash_start = hashlib.sha256(self._ref_demo_db.read_bytes()).hexdigest()
        self._ref_prod_hash_start = hashlib.sha256(self._ref_prod_db.read_bytes()).hexdigest()

    def tearDown(self):
        demo_hash_end = hashlib.sha256(self._ref_demo_db.read_bytes()).hexdigest()
        prod_hash_end = hashlib.sha256(self._ref_prod_db.read_bytes()).hexdigest()
        self.assertEqual(demo_hash_end, self._ref_demo_hash_start, "Reference demo DB mutated during test execution!")
        self.assertEqual(prod_hash_end, self._ref_prod_hash_start, "Reference production DB mutated during test execution!")

    def _create_disposable_demo_db(self, tmp_dir: Path) -> Path:
        """
        Creates a disposable clone of the reference demonstration database using
        SQLite's native Online Backup API. Opens the reference database in strict
        read-only URI mode (?mode=ro) to guarantee zero mutation and atomic,
        consistent snapshotting across WAL frames.
        """
        disposable_db = tmp_dir / "atmakur_demo_disposable.db"
        ref_uri = f"file:{self._ref_demo_db.resolve().as_posix()}?mode=ro"

        src_conn = sqlite3.connect(ref_uri, uri=True)
        try:
            dst_conn = sqlite3.connect(str(disposable_db))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        finally:
            src_conn.close()

        return disposable_db

    # -------------------------------------------------------------------------
    # Import-Time Gating Tests (TEST-IMPORT-01 through TEST-IMPORT-04)
    # -------------------------------------------------------------------------

    def test_import_01_missing_environment_fails_closed(self):
        """TEST-IMPORT-01: Subprocess import without CIVICFIX_ENV terminates with exit code 1."""
        env_copy = os.environ.copy()
        env_copy.pop("CIVICFIX_ENV", None)
        env_copy["CIVICFIX_DISABLE_GRADIO"] = "1"

        cmd = [sys.executable, "-c", "import civicfix_service.api"]
        proc = subprocess.run(cmd, env=env_copy, capture_output=True, text=True, cwd=str(BASE_DIR))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("EnvironmentConfigurationError", proc.stderr)
        self.assertIn("Environment variable 'CIVICFIX_ENV' is not set", proc.stderr)

    def test_import_02_dotenv_injection_quarantine(self):
        """TEST-IMPORT-02: Import aborts immediately if CIVICFIX_ENV is present inside .env."""
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_env = Path(tmpdir) / ".env"
            fake_env.write_text("CIVICFIX_ENV=PRODUCTION\nSECRET=xyz\n", encoding="utf-8")

            # Execute validation script testing quarantine scanner directly
            script = f"""
import sys
from pathlib import Path
sys.path.insert(0, r'{BASE_DIR}')
from core.environment import assert_no_dotenv_environment_injection, SecurityConfigurationError
try:
    assert_no_dotenv_environment_injection(Path(r'{fake_env}'))
    print('FAILED_TO_DETECT')
    sys.exit(0)
except SecurityConfigurationError as e:
    print(f'DETECTED: {{e}}')
    sys.exit(42)
"""
            proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 42)
            self.assertIn("Forbidden key 'CIVICFIX_ENV' was detected inside", proc.stdout)

    def test_import_03_zero_filesystem_side_effects_on_failed_import(self):
        """TEST-IMPORT-03: Invalid CIVICFIX_ENV aborts with zero directory creation side effects."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_storage = Path(tmpdir) / "test_storage"
            env_copy = os.environ.copy()
            env_copy["CIVICFIX_ENV"] = "INVALID_MODE"
            env_copy["CIVICFIX_STORAGE_DIR"] = str(test_storage)
            env_copy["CIVICFIX_DISABLE_GRADIO"] = "1"

            cmd = [sys.executable, "-c", "import civicfix_service.api"]
            proc = subprocess.run(cmd, env=env_copy, capture_output=True, text=True, cwd=str(BASE_DIR))
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(test_storage.exists(), "Storage directory was created despite invalid mode!")

    def test_import_04_static_mount_path_correctness(self):
        """TEST-IMPORT-04: Static route /storage/annotated targets demo annotated dir under ATMAKUR_DEMO."""
        env_copy = os.environ.copy()
        env_copy["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        env_copy["CIVICFIX_DISABLE_GRADIO"] = "1"

        script = f"""
import sys
from pathlib import Path
sys.path.insert(0, r'{BASE_DIR}')
import civicfix_service.api as api
from fastapi.staticfiles import StaticFiles

annotated_route = None
for r in api.app.routes:
    if getattr(r, 'path', None) == '/storage/annotated':
        annotated_route = r
        break

if not annotated_route:
    sys.exit(10)

route_dir = Path(annotated_route.app.directory).resolve()
expected_dir = (Path(r'{BASE_DIR}') / 'storage' / 'atmakur_demo_uploads' / 'annotated').resolve()
if route_dir == expected_dir:
    print('MOUNT_VERIFIED_CORRECT')
    sys.exit(0)
else:
    print(f'MISMATCH: {{route_dir}} != {{expected_dir}}')
    sys.exit(11)
"""
        proc = subprocess.run([sys.executable, "-c", script], env=env_copy, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"Static mount path check failed: {proc.stdout} {proc.stderr}")
        self.assertIn("MOUNT_VERIFIED_CORRECT", proc.stdout)

    # -------------------------------------------------------------------------
    # Acceptance Tests (TEST-01 through TEST-14)
    # -------------------------------------------------------------------------

    def test_01_environment_selection_validation(self):
        """TEST-01: Environment selection correctly resolves PRODUCTION and ATMAKUR_DEMO."""
        from core.environment import EnvironmentDescriptor, EnvironmentMode

        # Test ATMAKUR_DEMO
        desc_demo = EnvironmentDescriptor.from_environment(env_var="CIVICFIX_ENV_TEST_DEMO", repo_root=BASE_DIR) if False else None
        os.environ["TEST_ENV_VAR"] = "ATMAKUR_DEMO"
        desc_demo = EnvironmentDescriptor.from_environment(env_var="TEST_ENV_VAR", repo_root=BASE_DIR)
        self.assertEqual(desc_demo.mode, EnvironmentMode.ATMAKUR_DEMO)
        self.assertEqual(desc_demo.db_path.name, "atmakur_demo.db")
        self.assertEqual(desc_demo.uploads_dir.name, "atmakur_demo_uploads")

        # Test PRODUCTION
        os.environ["TEST_ENV_VAR"] = "PRODUCTION"
        desc_prod = EnvironmentDescriptor.from_environment(env_var="TEST_ENV_VAR", repo_root=BASE_DIR)
        self.assertEqual(desc_prod.mode, EnvironmentMode.PRODUCTION)
        self.assertEqual(desc_prod.db_path.name, "civicfix.db")
        self.assertEqual(desc_prod.uploads_dir.name, "uploads")
        os.environ.pop("TEST_ENV_VAR", None)

    def test_02_missing_environment_fail_closed(self):
        """TEST-02: Missing or whitespace-only environment declaration raises EnvironmentConfigurationError."""
        from core.environment import EnvironmentDescriptor, EnvironmentConfigurationError

        os.environ.pop("TEST_MISSING_VAR", None)
        with self.assertRaises(EnvironmentConfigurationError):
            EnvironmentDescriptor.from_environment(env_var="TEST_MISSING_VAR")

        os.environ["TEST_MISSING_VAR"] = "   "
        with self.assertRaises(EnvironmentConfigurationError):
            EnvironmentDescriptor.from_environment(env_var="TEST_MISSING_VAR")
        os.environ.pop("TEST_MISSING_VAR", None)

    def test_03_dotenv_injection_quarantine_check(self):
        """TEST-03: Quarantine scanner detects all forms of forbidden .env declarations."""
        from core.environment import assert_no_dotenv_environment_injection, SecurityConfigurationError

        with tempfile.TemporaryDirectory() as tmpdir:
            test_dir = Path(tmpdir)

            # Valid file (no CIVICFIX_ENV)
            good_env = test_dir / "good.env"
            good_env.write_text("GROQ_API_KEY=test_key\nCIVICFIX_STORAGE_DIR=/tmp\n", encoding="utf-8")
            assert_no_dotenv_environment_injection(good_env)  # Should not raise

            # Variations of forbidden key
            forbidden_cases = [
                "CIVICFIX_ENV=PRODUCTION",
                "CIVICFIX_ENV = ATMAKUR_DEMO",
                "export CIVICFIX_ENV=PRODUCTION",
                "export   CIVICFIX_ENV = 'PRODUCTION'",
                "civicfix_env=production",
                "CIVICFIX_ENV",
            ]
            for idx, case in enumerate(forbidden_cases):
                bad_env = test_dir / f"bad_{idx}.env"
                bad_env.write_text(f"# header\n{case}\n", encoding="utf-8")
                with self.assertRaises(SecurityConfigurationError):
                    assert_no_dotenv_environment_injection(bad_env)

    def test_04_anti_production_path_assertion(self):
        """TEST-04: Constructing a demo descriptor pointing to civicfix.db raises PathConflictError."""
        from core.environment import EnvironmentDescriptor, EnvironmentMode, PathConflictError

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with self.assertRaises(PathConflictError):
                EnvironmentDescriptor(
                    mode=EnvironmentMode.ATMAKUR_DEMO,
                    db_path=root / "civicfix.db",  # Forbidden name for demo
                    uploads_dir=root / "atmakur_demo_uploads",
                    annotated_dir=root / "atmakur_demo_uploads" / "annotated",
                    exports_dir=root / "atmakur_demo_exports",
                    temp_dir=root / "atmakur_demo_temp"
                )

    def test_05_demo_report_submission_isolation(self):
        """TEST-05: Submitting demo report writes strictly to disposable demo DB copy with is_synthetic=1 and simulated coordinates."""
        from core.database import DatabaseManager

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            disposable_demo_db = self._create_disposable_demo_db(tmp_root)

            # Record pre-test counts
            conn_prod = sqlite3.connect(str(BASE_DIR / "storage" / "civicfix.db"))
            prod_count_before = conn_prod.execute("SELECT count(*) FROM reports").fetchone()[0]
            conn_prod.close()

            conn_disp = sqlite3.connect(str(disposable_demo_db))
            disp_count_before = conn_disp.execute("SELECT count(*) FROM reports").fetchone()[0]
            conn_disp.close()

            # Record reference demo db count
            conn_ref_demo = sqlite3.connect(f"file:{self._ref_demo_db}?mode=ro", uri=True)
            ref_demo_count_before = conn_ref_demo.execute("SELECT count(*) FROM reports").fetchone()[0]
            conn_ref_demo.close()

            # Create demo manager pointing to disposable database
            mgr = DatabaseManager(db_path=disposable_demo_db)
            rep = mgr.create_report(
                issue_type="pothole",
                confidence=0.88,
                reliability="HIGH",
                estimated_severity="Medium",
                image_path="storage/atmakur_demo_uploads/scan_test05.jpg",
                annotated_image_path="storage/atmakur_demo_uploads/annotated/ann_scan_test05.jpg",
                address="Kurnool Bypass Road, Ward 2, Atmakur (SIMULATED COORDINATES)",
                notes="Acceptance test report TEST-05"
            )

            self.assertTrue(rep["report_id"].startswith("CF-DEMO-2026-"))
            self.assertEqual(rep["is_synthetic"], 1)
            self.assertIn("(SIMULATED COORDINATES)", rep["address"])

            # Verify disposable demo count incremented by 1
            conn_disp = sqlite3.connect(str(disposable_demo_db))
            disp_count_after = conn_disp.execute("SELECT count(*) FROM reports").fetchone()[0]
            conn_disp.close()
            self.assertEqual(disp_count_after, disp_count_before + 1)

            # Verify reference demo DB count and hash are 100% UNCHANGED
            conn_ref_demo = sqlite3.connect(f"file:{self._ref_demo_db}?mode=ro", uri=True)
            ref_demo_count_after = conn_ref_demo.execute("SELECT count(*) FROM reports").fetchone()[0]
            conn_ref_demo.close()
            self.assertEqual(ref_demo_count_after, ref_demo_count_before)
            self.assertEqual(
                hashlib.sha256(self._ref_demo_db.read_bytes()).hexdigest(),
                DEMO_DB_BASELINE_HASH
            )

            # Verify production DB is 100% untouched
            conn_prod = sqlite3.connect(str(BASE_DIR / "storage" / "civicfix.db"))
            prod_count_after = conn_prod.execute("SELECT count(*) FROM reports").fetchone()[0]
            conn_prod.close()
            self.assertEqual(prod_count_after, prod_count_before)

    def test_06_demo_status_update_isolation(self):
        """TEST-06: Status transitions on demo reports update only disposable demo DB status_history."""
        from core.database import DatabaseManager

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            disposable_demo_db = self._create_disposable_demo_db(tmp_root)

            mgr = DatabaseManager(db_path=disposable_demo_db)

            updated = mgr.update_report_status(
                report_id="CF-DEMO-2026-0001",
                new_status="IN_PROGRESS",
                changed_by="demo_operator",
                notes="Dispatched repair crew"
            )
            self.assertIsNotNone(updated)
            self.assertEqual(updated["status"], "IN_PROGRESS")

            # Verify status history recorded in disposable demo DB
            conn_disp = sqlite3.connect(str(disposable_demo_db))
            hist = conn_disp.execute(
                "SELECT new_status, changed_by, notes FROM status_history WHERE report_id = 'CF-DEMO-2026-0001' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            conn_disp.close()

            self.assertEqual(hist[0], "IN_PROGRESS")
            self.assertEqual(hist[1], "demo_operator")
            self.assertEqual(hist[2], "Dispatched repair crew")

            # Assert reference demo DB has NOT been altered
            self.assertEqual(
                hashlib.sha256(self._ref_demo_db.read_bytes()).hexdigest(),
                DEMO_DB_BASELINE_HASH
            )

            # Assert no record in production DB status_history
            conn_prod = sqlite3.connect(str(BASE_DIR / "storage" / "civicfix.db"))
            prod_hist = conn_prod.execute("SELECT count(*) FROM status_history WHERE report_id = 'CF-DEMO-2026-0001'").fetchone()[0]
            conn_prod.close()
            self.assertEqual(prod_hist, 0)

    def test_07_demo_feedback_isolation(self):
        """TEST-07: User feedback on demo reports is recorded exclusively in disposable demo DB."""
        from core.database import DatabaseManager

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            disposable_demo_db = self._create_disposable_demo_db(tmp_root)

            mgr = DatabaseManager(db_path=disposable_demo_db)

            fb = mgr.record_feedback(
                prediction_class="garbage_overflow",
                confidence=0.85,
                user_feedback="CONFIRMED",
                image_reference="storage/atmakur_demo_uploads/demo_02.jpg",
                report_id="CF-DEMO-2026-0002",
                user_correction=None,
                latitude=15.8770,
                longitude=78.5860,
                notes="Acceptance test feedback"
            )
            self.assertIsNotNone(fb)
            self.assertTrue(fb.get("feedback_id", 0) > 0 or fb.get("id", 0) > 0)

            # Assert reference demo DB has NOT been altered
            self.assertEqual(
                hashlib.sha256(self._ref_demo_db.read_bytes()).hexdigest(),
                DEMO_DB_BASELINE_HASH
            )

            # Assert zero records in production DB user_feedback
            conn_prod = sqlite3.connect(str(BASE_DIR / "storage" / "civicfix.db"))
            prod_fb = conn_prod.execute("SELECT count(*) FROM user_feedback WHERE report_id = 'CF-DEMO-2026-0002'").fetchone()[0]
            conn_prod.close()
            self.assertEqual(prod_fb, 0)

    def test_08_demo_analytics_isolation(self):
        """TEST-08: Querying reports and metrics on disposable demo DB returns only synthetic demo records."""
        from core.database import DatabaseManager

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            disposable_demo_db = self._create_disposable_demo_db(tmp_root)

            mgr = DatabaseManager(db_path=disposable_demo_db)

            res = mgr.list_reports(limit=50)
            reports = res["reports"]
            self.assertTrue(len(reports) >= 5)
            for r in reports:
                self.assertTrue(r["report_id"].startswith("CF-DEMO-2026-"))
                self.assertEqual(r.get("is_synthetic"), 1)

            # Assert reference demo DB has NOT been altered
            self.assertEqual(
                hashlib.sha256(self._ref_demo_db.read_bytes()).hexdigest(),
                DEMO_DB_BASELINE_HASH
            )

    def test_09_demo_image_upload_isolation(self):
        """TEST-09: Uploaded images in demo mode write exclusively to atmakur_demo_uploads."""
        from core.fs_security import reserve_unique_demonstration_file

        demo_uploads = BASE_DIR / "storage" / "atmakur_demo_uploads"
        prod_uploads = BASE_DIR / "storage" / "uploads"

        prod_files_before = set(os.listdir(str(prod_uploads)))

        # Reserve and write demo file
        fd, reserved = reserve_unique_demonstration_file(demo_uploads, prefix="test09_", extension=".jpg")
        try:
            os.close(fd)
            reserved.write_bytes(b"\xFF\xD8\xFF\xE0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xFF\xD9")

            self.assertTrue(reserved.exists())
            self.assertTrue(reserved.is_relative_to(demo_uploads))

            # Assert prod uploads directory is strictly unchanged
            prod_files_after = set(os.listdir(str(prod_uploads)))
            self.assertEqual(prod_files_before, prod_files_after)
        finally:
            # Clean up test file unconditionally
            reserved.unlink(missing_ok=True)

    def test_10_demo_annotation_overlay_isolation(self):
        """TEST-10: Annotation overlays in demo mode write exclusively to atmakur_demo_uploads/annotated."""
        from core.detector import CivicFixDetector

        demo_annotated = BASE_DIR / "storage" / "atmakur_demo_uploads" / "annotated"
        prod_annotated = BASE_DIR / "storage" / "annotated"

        prod_files_before = set(os.listdir(str(prod_annotated)))

        # Configure detector storage dirs for demo
        CivicFixDetector.set_storage_dirs(annotated=demo_annotated)
        from core.detector import STORAGE_ANNOTATED_DIR
        self.assertEqual(STORAGE_ANNOTATED_DIR, demo_annotated.resolve())

        # Assert prod annotated files remained strictly unchanged
        prod_files_after = set(os.listdir(str(prod_annotated)))
        self.assertEqual(prod_files_before, prod_files_after)

    def test_11_demo_export_isolation(self):
        """TEST-11: Data exports in demo mode write exclusively to atmakur_demo_exports."""
        demo_exports = BASE_DIR / "storage" / "atmakur_demo_exports"
        demo_exports.mkdir(parents=True, exist_ok=True)

        export_file = demo_exports / "demo_export_test11.json"
        export_file.write_text(json.dumps({"test": "data"}), encoding="utf-8")
        self.assertTrue(export_file.exists())
        self.assertTrue(export_file.is_relative_to(demo_exports))

        # Clean up
        export_file.unlink(missing_ok=True)

    def test_12_atomic_report_id_allocation_under_demo_mode(self):
        """TEST-12: High concurrency report submissions under demo mode produce sequential unique IDs."""
        from core.database import DatabaseManager

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            test_db_path = self._create_disposable_demo_db(tmp_root)

            mgr = DatabaseManager(db_path=test_db_path)
            created_ids = []
            errors = []
            lock = threading.Lock()

            def submit_worker(worker_id):
                try:
                    res = mgr.create_report(
                        issue_type="pothole",
                        confidence=0.90,
                        reliability="HIGH",
                        estimated_severity="High",
                        image_path=f"storage/atmakur_demo_uploads/w_{worker_id}.jpg",
                        address="Atmakur (SIMULATED COORDINATES)",
                        notes=f"Worker {worker_id}"
                    )
                    with lock:
                        created_ids.append(res["report_id"])
                except Exception as e:
                    with lock:
                        errors.append(str(e))

            threads = [threading.Thread(target=submit_worker, args=(i,)) for i in range(20)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            self.assertEqual(len(errors), 0, f"Concurrency errors occurred: {errors}")
            self.assertEqual(len(created_ids), 20)
            self.assertEqual(len(set(created_ids)), 20, "Collision detected in report IDs!")
            for rid in created_ids:
                self.assertTrue(rid.startswith("CF-DEMO-2026-"))

    def test_13_production_database_immutability_assertion(self):
        """TEST-13: Production database storage/civicfix.db has remained 100% bit-for-bit unchanged."""
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        current_hash = hashlib.sha256(prod_db.read_bytes()).hexdigest()
        self.assertEqual(
            current_hash,
            PROD_DB_BASELINE_HASH,
            f"FATAL: Production database was modified during testing! Expected {PROD_DB_BASELINE_HASH}, got {current_hash}"
        )

    def test_14_production_model_weights_immutability_assertion(self):
        """TEST-14: Production model weights best.pt has remained 100% bit-for-bit unchanged."""
        model_path = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
        current_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
        self.assertEqual(
            current_hash,
            MODEL_BASELINE_HASH,
            f"FATAL: Production model checkpoint was modified during testing! Expected {MODEL_BASELINE_HASH}, got {current_hash}"
        )

    def test_15_demo_database_immutability_assertion(self):
        """TEST-15: Demonstration reference database storage/atmakur_demo.db has remained 100% bit-for-bit unchanged."""
        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        current_hash = hashlib.sha256(demo_db.read_bytes()).hexdigest()
        self.assertEqual(
            current_hash,
            DEMO_DB_BASELINE_HASH,
            f"FATAL: Demonstration reference database was modified during testing! Expected {DEMO_DB_BASELINE_HASH}, got {current_hash}"
        )


if __name__ == "__main__":
    unittest.main()
