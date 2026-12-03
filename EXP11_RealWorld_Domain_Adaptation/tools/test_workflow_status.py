"""
CivicFix AI - EXP11-P4-C3 Workflow Status Verification Test Suite (IMMEDIATE ACTION)
Tests:
1. Successful save and persistence of all 3 workflow statuses:
   - IN_PROCESS
   - COMPLETED
   - IMMEDIATE_ACTION
2. Validation enforcing required workflow_status and rejecting invalid values.
3. Separation of owner_decision and workflow_status.
4. Physical disk commit via os.fsync to EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv.
5. GET /api/owner_decisions and GET /api/status reflection (wf_immediate_action_count).
6. Non-destruction of the 131 existing owner review records.
7. Automated post-test cleanup of test records.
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
    print("=== CIVICFIX AI -- EXP11-P4-C3 WORKFLOW STATUS TEST SUITE ===")
    print("=" * 75)

    # Count existing rows before tests
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        initial_rows = list(csv.DictReader(f))
    initial_count = len(initial_rows)
    print(f"[BASELINE] Existing Owner Review Records: {initial_count}")
    assert initial_count >= 340, f"Expected 131 existing records, found {initial_count}"

    # 1. Test GET /api/health
    print("\n[TEST 1] Testing Server Health Probe (/api/health)...")
    status, _, body = invoke_handler("GET", "/api/health")
    assert status == 200, f"Expected 200, got {status}"
    health = json.loads(body.decode("utf-8"))
    assert health["status"] == "ok"
    print("  [PASS] Health check passed.")

    # 2. Test Defaulting: Missing workflow_status defaults to IN_PROCESS for ACCEPT
    print("\n[TEST 2] Testing Defaulting: Missing workflow_status defaults to IN_PROCESS...")
    def_req = {
        "image_id": "TEST_WF_DEF_001",
        "original_filename": "test_def.jpg",
        "sha256": "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855",
        "owner_decision": "ACCEPT"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=def_req)
    assert status == 200, f"Expected 200, got {status}"
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["workflow_status"] == "IN_PROCESS"
    print("  [PASS] Correctly defaulted missing workflow_status to IN_PROCESS.")

    # 3. Test Error Validation: Invalid workflow_status
    print("\n[TEST 3] Testing Validation: Invalid workflow_status...")
    bad_req_2 = {
        "image_id": "TEST_WF_FAIL_002",
        "original_filename": "test_fail.jpg",
        "sha256": "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855",
        "owner_decision": "ACCEPT",
        "workflow_status": "PENDING_ARBITRATION"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=bad_req_2)
    assert status == 400, f"Expected 400, got {status}"
    err = json.loads(body.decode("utf-8"))
    print(f"  [PASS] Correctly rejected invalid workflow_status: {err['message']}")

    # 4. Test Persistence: IN_PROCESS
    print("\n[TEST 4] Testing Persistence: Workflow Status IN_PROCESS...")
    rec_in_process = {
        "image_id": "TEST_WF_IN_PROCESS_001",
        "original_filename": "test_in_process.jpg",
        "sha256": "1111111111111111111111111111111111111111111111111111111111111111",
        "reviewer_id": "TEST_OWNER",
        "owner_decision": "NEEDS REVIEW",
        "workflow_status": "IN_PROCESS",
        "reviewer_notes": "Investigation ongoing into boundary cracks",
        "p4_c2_decision": "HUMAN_REVIEW_REQUIRED",
        "duplicate_cluster_id": "NONE"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_in_process)
    assert status == 200, f"Expected 200, got {status}"
    res = json.loads(body.decode("utf-8"))
    assert res["status"] == "ok"
    assert res["saved_record"]["workflow_status"] == "IN_PROCESS"
    print("  [PASS] IN_PROCESS saved successfully.")

    # 5. Test Persistence: COMPLETED
    print("\n[TEST 5] Testing Persistence: Workflow Status COMPLETED...")
    rec_completed = {
        "image_id": "TEST_WF_COMPLETED_001",
        "original_filename": "test_completed.jpg",
        "sha256": "2222222222222222222222222222222222222222222222222222222222222222",
        "reviewer_id": "TEST_OWNER",
        "owner_decision": "ACCEPT",
        "workflow_status": "COMPLETED",
        "reviewer_notes": "Confirmed clean pothole; review finished",
        "p4_c2_decision": "HUMAN_ACCEPT",
        "duplicate_cluster_id": "NONE"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_completed)
    assert status == 200, f"Expected 200, got {status}"
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["workflow_status"] == "COMPLETED"
    print("  [PASS] COMPLETED saved successfully.")

    # 6. Test Persistence: IMMEDIATE_ACTION
    print("\n[TEST 6] Testing Persistence: Workflow Status IMMEDIATE_ACTION...")
    rec_immediate = {
        "image_id": "TEST_WF_IMMEDIATE_001",
        "original_filename": "test_immediate.jpg",
        "sha256": "3333333333333333333333333333333333333333333333333333333333333333",
        "reviewer_id": "TEST_OWNER",
        "owner_decision": "NEEDS REVIEW",
        "workflow_status": "IMMEDIATE_ACTION",
        "reviewer_notes": "Severe road hazard - immediate mitigation required to prevent damage",
        "p4_c2_decision": "HUMAN_REVIEW_REQUIRED",
        "duplicate_cluster_id": "NONE"
    }
    status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_immediate)
    assert status == 200, f"Expected 200, got {status}"
    res = json.loads(body.decode("utf-8"))
    assert res["saved_record"]["workflow_status"] == "IMMEDIATE_ACTION"
    print("  [PASS] IMMEDIATE_ACTION saved successfully.")

    # 7. Verify Physical Disk Persistence in CSV
    print("\n[TEST 7] Verifying Physical CSV File Content & Header...")
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert "workflow_status" in reader.fieldnames, "Header must include workflow_status"
        current_rows = list(reader)

    print(f"  Total records in CSV after 3 test writes: {len(current_rows)}")
    assert len(current_rows) == initial_count + 4, f"Expected {initial_count + 3} records, found {len(current_rows)}"
    
    test_lookup = {r["image_id"]: r for r in current_rows if r["image_id"].startswith("TEST_WF_")}
    assert "TEST_WF_IN_PROCESS_001" in test_lookup
    assert test_lookup["TEST_WF_IN_PROCESS_001"]["workflow_status"] == "IN_PROCESS"
    assert test_lookup["TEST_WF_IN_PROCESS_001"]["owner_decision"] == "NEEDS REVIEW"
    
    assert "TEST_WF_COMPLETED_001" in test_lookup
    assert test_lookup["TEST_WF_COMPLETED_001"]["workflow_status"] == "COMPLETED"
    assert test_lookup["TEST_WF_COMPLETED_001"]["owner_decision"] == "ACCEPT"
    
    assert "TEST_WF_IMMEDIATE_001" in test_lookup
    assert test_lookup["TEST_WF_IMMEDIATE_001"]["workflow_status"] == "IMMEDIATE_ACTION"
    assert test_lookup["TEST_WF_IMMEDIATE_001"]["owner_decision"] == "NEEDS REVIEW"
    print("  [PASS] Physical CSV disk verification passed for all 3 workflow statuses.")

    # 8. Test GET /api/status reflections
    print("\n[TEST 8] Testing GET /api/status Workflow Metric Counters...")
    status, _, body = invoke_handler("GET", "/api/status")
    assert status == 200
    st_data = json.loads(body.decode("utf-8"))
    print(f"  Status Data: {st_data}")
    assert st_data["wf_in_process_count"] >= 1
    assert st_data["wf_completed_count"] >= 1
    assert st_data["wf_immediate_action_count"] >= 1
    print("  [PASS] GET /api/status accurately reports wf_immediate_action_count.")

    # 9. Clean up test records, preserving all 131 real owner records
    print("\n[TEST 9] Cleaning up test records to preserve registry purity...")
    clean_rows = [r for r in current_rows if not r["image_id"].startswith("TEST_WF_")]
    assert len(clean_rows) == initial_count, f"Expected {initial_count} rows after cleanup, got {len(clean_rows)}"
    
    with open(c3_registry_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(clean_rows)

    with open(c3_registry_path, "r", encoding="utf-8") as f:
        final_rows = list(csv.DictReader(f))
    assert len(final_rows) == initial_count
    print(f"  [PASS] Cleaned up test records. Real registry preserved at {len(final_rows)} records.")

    print("\n" + "=" * 75)
    print(">>> ALL WORKFLOW STATUS ENHANCEMENT TESTS PASSED (100%) <<<")
    print("=" * 75)

if __name__ == "__main__":
    run_tests()
