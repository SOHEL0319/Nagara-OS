"""
test_graceful_lifecycle.py
--------------------------
Unit and integration test battery for Objective 3:
Windows Graceful Server Lifecycle & Clean Process Management.
CivicFix AI - EXP11 Phase 9.2.1-B1

Tests all 6 required lifecycle acceptance tests:
- Test 3.1: Preflight Loopback Socket Verification
- Test 3.2: Log Redirection & Safe Buffer Flushing
- Test 3.3: Windows Graceful Shutdown via CTRL_BREAK_EVENT (Exit Code 0)
- Test 3.4: Sockets and Port Release Confirmation
- Test 3.5: Orphan Process Audit & Forced Fallback Verification
- Test 3.6: Server Restart & SQLite Database Persistence Verification
"""

import os
import sys
import time
import socket
import unittest
import sqlite3
import requests

tools_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
sys.path.insert(0, tools_dir)
import manage_labelstudio_server as mgr

TEST_PORT = 8089
TEST_DATA_DIR = r"C:\CivicFix_AI\label_studio_data_synthetic\lifecycle_test"

TEST_FORCED_PORT = 8092
TEST_FORCED_DIR = r"C:\CivicFix_AI\label_studio_data_synthetic\forced_test"

class TestGracefulLifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TEST_DATA_DIR, exist_ok=True)
        os.makedirs(TEST_FORCED_DIR, exist_ok=True)
        mgr.stop_server(data_dir=TEST_DATA_DIR, port=TEST_PORT, timeout=5, force_only=True)
        mgr.stop_server(data_dir=TEST_FORCED_DIR, port=TEST_FORCED_PORT, timeout=5, force_only=True)

    @classmethod
    def tearDownClass(cls):
        mgr.stop_server(data_dir=TEST_DATA_DIR, port=TEST_PORT, timeout=5, force_only=True)
        mgr.stop_server(data_dir=TEST_FORCED_DIR, port=TEST_FORCED_PORT, timeout=5, force_only=True)

    def test_3_1_preflight_socket_verification(self):
        """Test 3.1: Preflight Loopback Socket Verification."""
        print("\n--- Running Test 3.1: Preflight Loopback Socket Verification ---")
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", TEST_PORT))
        s.listen(1)
        try:
            started = mgr.start_server(port=TEST_PORT, host="127.0.0.1", data_dir=TEST_DATA_DIR, timeout=5)
            self.assertFalse(started, "Server should have refused to start on occupied port!")
            print("  [PASS] Preflight port conflict detected and handled properly.")
        finally:
            s.close()

    def test_3_2_log_redirection_and_health(self):
        """Test 3.2: Log Redirection & Safe Buffer Flushing."""
        print("\n--- Running Test 3.2: Log Redirection & Health Probing ---")
        started = mgr.start_server(port=TEST_PORT, host="127.0.0.1", data_dir=TEST_DATA_DIR, timeout=45)
        self.assertTrue(started, "Failed to start Label Studio server.")

        pid = mgr.read_saved_pid(TEST_DATA_DIR)
        self.assertIsNotNone(pid, "PID file was not written.")
        self.assertTrue(mgr.check_process_alive(pid), f"PID {pid} is not alive.")

        # Verify disk log creation and growth
        log_path = mgr.get_log_file_path(TEST_DATA_DIR)
        self.assertTrue(os.path.exists(log_path), "Log file was not created on disk.")
        log_size = os.path.getsize(log_path)
        self.assertGreater(log_size, 0, "Log file is 0 bytes.")
        print(f"  [PASS] Disk log active ({log_size} bytes) with zero pipe deadlock.")

        # Health probe
        r = requests.get(f"http://127.0.0.1:{TEST_PORT}/api/version/", timeout=3.0)
        self.assertEqual(r.status_code, 200)
        print(f"  [PASS] Health probe HTTP 200 OK (Release: {r.json().get('release')}).")
        mgr.stop_server(data_dir=TEST_DATA_DIR, port=TEST_PORT, timeout=15)

    def test_3_3_graceful_shutdown_exit_code_zero(self):
        """Test 3.3: Windows Graceful Shutdown via CTRL_BREAK_EVENT (Exit Code 0)."""
        print("\n--- Running Test 3.3: Graceful Shutdown (Exit Code 0) & WAL Flush ---")
        started = mgr.start_server(port=TEST_PORT, host="127.0.0.1", data_dir=TEST_DATA_DIR, timeout=45)
        self.assertTrue(started, "Failed to start server for graceful shutdown test.")

        pid = mgr.read_saved_pid(TEST_DATA_DIR)
        self.assertIsNotNone(pid)

        # Dispatch CTRL_BREAK_EVENT
        port_released, term_type, exit_code = mgr.stop_server(
            data_dir=TEST_DATA_DIR, port=TEST_PORT, timeout=15, force_only=False
        )
        self.assertEqual(term_type, "GRACEFUL")
        self.assertEqual(exit_code, 0, f"Expected clean exit code 0, got {exit_code}")
        print("  [PASS] Process cleanly exited with exit code 0 (0x0).")

        # WAL & SHM cleanup check
        wal_path = os.path.join(TEST_DATA_DIR, "label_studio.sqlite3-wal")
        shm_path = os.path.join(TEST_DATA_DIR, "label_studio.sqlite3-shm")
        self.assertFalse(os.path.exists(wal_path), "WAL file still exists post-shutdown!")
        self.assertFalse(os.path.exists(shm_path), "SHM file still exists post-shutdown!")
        print("  [PASS] SQLite WAL and SHM files cleanly flushed and closed.")

    def test_3_4_sockets_and_port_release(self):
        """Test 3.4: Sockets and Port Release Confirmation."""
        print("\n--- Running Test 3.4: Sockets & Port Release Confirmation ---")
        # Ensure server stopped
        self.assertFalse(mgr.is_port_in_use(TEST_PORT), f"Port {TEST_PORT} still listening!")
        
        # Test socket binding immediately succeeds
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", TEST_PORT))
        s.close()
        print(f"  [PASS] Loopback port 127.0.0.1:{TEST_PORT} verified completely free.")

    def test_3_5_orphan_process_audit_and_forced_fallback(self):
        """Test 3.5: Orphan Process Audit & Forced Fallback Verification."""
        print("\n--- Running Test 3.5: Orphan Process Audit & Forced Fallback ---")
        # Check no orphans on test dir
        self.assertIsNone(mgr.read_saved_pid(TEST_DATA_DIR))

        # Test distinct forced termination fallback path
        started = mgr.start_server(port=TEST_FORCED_PORT, host="127.0.0.1", data_dir=TEST_FORCED_DIR, timeout=45)
        self.assertTrue(started)
        pid = mgr.read_saved_pid(TEST_FORCED_DIR)

        port_released, term_type, exit_code = mgr.stop_server(
            data_dir=TEST_FORCED_DIR, port=TEST_FORCED_PORT, timeout=10, force_only=True
        )
        self.assertEqual(term_type, "FORCED")
        self.assertTrue(port_released)
        self.assertFalse(mgr.check_process_alive(pid))
        print("  [PASS] Distinct forced termination fallback path certified.")

    def test_3_6_restart_and_sqlite_persistence(self):
        """Test 3.6: Server Restart & SQLite Database Persistence Verification."""
        print("\n--- Running Test 3.6: Server Restart & SQLite Persistence ---")
        db_path = os.path.join(TEST_DATA_DIR, "label_studio.sqlite3")

        # Perform 2 restart cycles and verify SQLite PRAGMA integrity_check
        for cycle in range(1, 3):
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cur = conn.cursor()
            cur.execute("PRAGMA integrity_check;")
            res = cur.fetchone()[0]
            conn.close()
            self.assertEqual(res, "ok", f"Cycle {cycle}: SQLite integrity check failed: {res}")
            print(f"  [PASS] Cycle {cycle}: SQLite integrity check returned 'ok'.")

            started = mgr.start_server(port=TEST_PORT, host="127.0.0.1", data_dir=TEST_DATA_DIR, timeout=45)
            self.assertTrue(started, f"Cycle {cycle}: Startup failed.")
            r = requests.get(f"http://127.0.0.1:{TEST_PORT}/api/version/", timeout=3.0)
            self.assertEqual(r.status_code, 200)

            port_rel, term_type, code = mgr.stop_server(data_dir=TEST_DATA_DIR, port=TEST_PORT, timeout=15)
            self.assertEqual(term_type, "GRACEFUL")
            self.assertEqual(code, 0)
        print("  [PASS] All restart cycles completed with zero database corruption.")

if __name__ == "__main__":
    unittest.main()
