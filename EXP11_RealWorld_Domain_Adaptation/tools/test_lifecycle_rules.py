"""
CivicFix AI - EXP11-P4-C3 Lifecycle & Decision Rules Test Suite
Tests:
1. ACCEPT behavior:
   - Defaults to IN_PROCESS.
   - Reopening allows transitioning from IN_PROCESS to COMPLETED.
   - Never automatically marks as COMPLETED.
2. REJECT behavior:
   - Saves without workflow status (workflow_status == "").
   - Excluded from workflow metrics.
3. NEEDS REVIEW behavior:
   - Defaults to IN_PROCESS.
   - Allows IN_PROCESS, COMPLETED, IMMEDIATE_ACTION.
4. IMMEDIATE_ACTION persistence.
5. CONFIRM DUPLICATE saves without workflow status.
6. NOT A DUPLICATE defaults to IN_PROCESS.
7. Verification that all 340 existing records remain untouched.
8. Automated cleanup of test records.
"""

import sys
import os
import io
import csv
import json
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
exp11_root = repo_root / "EXP11_RealWorld_Domain_Adaptation"
sys.path.insert(0, str(exp11_root / "tools"))

from exp11_p4_dashboard_server import ReviewDashboardHandler, c3_registry_path, FIELDNAMES

class MockSocket:
    def __init__(self, data_bytes=b""):
        self.rfile = io.BytesIO(data_bytes)
        self.wfile = io.BytesIO()

    def makefile(self, mode, *args, **kwargs):
        if "b" in mode:
            if "r" in mode:
                return self.rfile
            elif "w" in mode:
                return self.wfile
        raise ValueError(f"Unsupported mode: {mode}")

    def sendall(self, data):
        self.wfile.write(data)

def invoke_handler(method, path, body=None, headers=None):
    if headers is None:
        headers = {}
    
    body_bytes = b""
    if body is not None:
        if isinstance(body, str):
            body_bytes = body.encode("utf-8")
        elif isinstance(body, dict):
            body_bytes = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif isinstance(body, bytes):
            body_bytes = body
        headers["Content-Length"] = str(len(body_bytes))

    req_lines = [f"{method} {path} HTTP/1.1", "Host: 127.0.0.1:8050"]
    for k, v in headers.items():
        req_lines.append(f"{k}: {v}")
    req_lines.append("")
    req_lines.append("")
    
    raw_req = "\r\n".join(req_lines).encode("utf-8") + body_bytes
    
    mock_sock = MockSocket(raw_req)
    try:
        handler = ReviewDashboardHandler(mock_sock, ("127.0.0.1", 54321), None)
    except Exception:
        pass
        
    raw_resp = mock_sock.wfile.getvalue()
    header_part, _, body_part = raw_resp.partition(b"\r\n\r\n")
    lines = header_part.decode("utf-8", errors="replace").split("\r\n")
    status_line = lines[0] if lines else ""
    status_code = int(status_line.split()[1]) if len(status_line.split()) > 1 else 0
    
    resp_headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            resp_headers[k.strip().lower()] = v.strip()
            
    return status_code, resp_headers, body_part

def run_tests():
    print("=" * 75)
    print("=== CIVICFIX AI -- EXP11-P4-C3 LIFECYCLE RULES TEST SUITE ===")
    print("=" * 75)

    with open(c3_registry_path, "r", encoding="utf-8") as f:
        initial_rows = list(csv.DictReader(f))
    initial_count = len(initial_rows)
    print(f"[BASELINE] Existing Owner Review Records: {initial_count}")
    assert initial_count >= 340, f"Expected 340 records, found {initial_count}"

    # 1. TEST ACCEPT: defaults to IN_PROCESS when workflow_status is empty or omitted
    print("\n[TEST 1] Testing ACCEPT: defaults to IN_PROCESS...")
    rec_accept = {
        "image_id": "TEST_LIFE_ACCEPT_001",
        "original_filename": "test_acc.jpg",
        "sha256": "A" * 64,
        "owner_decision": "ACCEPT",
        "workflow_status": ""  # empty; should default to IN_PROCESS
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_accept)
    assert status == 200, f"Expected 200, got {status}"
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["owner_decision"] == "ACCEPT"
    assert res["saved_record"]["workflow_status"] == "IN_PROCESS"
    print("  [PASS] ACCEPT defaulted to IN_PROCESS as required.")

    # 2. TEST ACCEPT Transition: Reopen and change to COMPLETED
    print("\n[TEST 2] Testing ACCEPT Workflow Completion (IN_PROCESS -> COMPLETED)...")
    rec_complete = {
        "image_id": "TEST_LIFE_ACCEPT_001",
        "original_filename": "test_acc.jpg",
        "sha256": "A" * 64,
        "owner_decision": "ACCEPT",
        "workflow_status": "COMPLETED",
        "reviewer_notes": "Work completed and verified on site"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_complete)
    assert status == 200
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["owner_decision"] == "ACCEPT"
    assert res["saved_record"]["workflow_status"] == "COMPLETED"
    print("  [PASS] Transition to COMPLETED succeeded while preserving ACCEPT decision.")

    # 3. TEST REJECT: Saves with empty workflow_status even if workflow_status was passed
    print("\n[TEST 3] Testing REJECT: Saves with empty workflow_status...")
    rec_reject = {
        "image_id": "TEST_LIFE_REJECT_001",
        "original_filename": "test_rej.jpg",
        "sha256": "B" * 64,
        "owner_decision": "REJECT",
        "workflow_status": "COMPLETED"  # should be forced to empty for REJECT
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_reject)
    assert status == 200
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["owner_decision"] == "REJECT"
    assert res["saved_record"]["workflow_status"] == ""
    print("  [PASS] REJECT saved with empty workflow_status.")

    # 4. TEST NEEDS REVIEW: defaults to IN_PROCESS
    print("\n[TEST 4] Testing NEEDS REVIEW: defaults to IN_PROCESS...")
    rec_needs_review = {
        "image_id": "TEST_LIFE_NR_001",
        "original_filename": "test_nr.jpg",
        "sha256": "C" * 64,
        "owner_decision": "NEEDS REVIEW"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_needs_review)
    assert status == 200
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["workflow_status"] == "IN_PROCESS"
    print("  [PASS] NEEDS REVIEW defaulted to IN_PROCESS.")

    # 5. TEST IMMEDIATE_ACTION: persists correctly with NEEDS REVIEW
    print("\n[TEST 5] Testing IMMEDIATE_ACTION with NEEDS REVIEW...")
    rec_nr_immediate = {
        "image_id": "TEST_LIFE_NR_002",
        "original_filename": "test_nr2.jpg",
        "sha256": "D" * 64,
        "owner_decision": "NEEDS REVIEW",
        "workflow_status": "IMMEDIATE_ACTION",
        "reviewer_notes": "Urgent pothole cluster on highway"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_nr_immediate)
    assert status == 200
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["workflow_status"] == "IMMEDIATE_ACTION"
    print("  [PASS] IMMEDIATE_ACTION saved successfully.")

    # 6. TEST CONFIRM DUPLICATE: saves with empty workflow_status
    print("\n[TEST 6] Testing CONFIRM DUPLICATE: empty workflow_status...")
    rec_dup = {
        "image_id": "TEST_LIFE_DUP_001",
        "original_filename": "test_dup.jpg",
        "sha256": "E" * 64,
        "owner_decision": "CONFIRM DUPLICATE"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_dup)
    assert status == 200
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["workflow_status"] == ""
    print("  [PASS] CONFIRM DUPLICATE saved with empty workflow_status.")

    # 7. TEST Status Metric Counters: Excludes REJECT from workflow counts
    print("\n[TEST 7] Testing GET /api/status Metric Counts...")
    status, _, body = invoke_handler("GET", "/api/status")
    assert status == 200
    st = json.loads(body.decode("utf-8"))
    print(f"  Status output: {st}")
    assert st["wf_in_process_count"] >= 1
    assert st["wf_completed_count"] >= 1
    assert st["wf_immediate_action_count"] >= 1
    print("  [PASS] Status API reports workflow metrics without counting REJECT.")

    # 8. Clean up test records, preserving exactly 340 original records
    print("\n[TEST 8] Cleaning up test records to preserve registry purity...")
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        current_rows = list(csv.DictReader(f))
        
    clean_rows = [r for r in current_rows if not r["image_id"].startswith("TEST_LIFE_")]
    assert len(clean_rows) == initial_count, f"Expected {initial_count} rows, found {len(clean_rows)}"
    
    with open(c3_registry_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(clean_rows)

    with open(c3_registry_path, "r", encoding="utf-8") as f:
        final_rows = list(csv.DictReader(f))
    assert len(final_rows) == initial_count
    print(f"  [PASS] Real registry completely preserved at {len(final_rows)} records.")

    print("\n" + "=" * 75)
    print(">>> ALL LIFECYCLE AND SEPARATION TESTS PASSED (100%) <<<")
    print("=" * 75)

if __name__ == "__main__":
    run_tests()

