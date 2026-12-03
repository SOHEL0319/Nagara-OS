"""
CivicFix AI - EXP11-P4-C3 Persistence Verification Test (Workflow Status Updated)
Tests the backend HTTP handler and CSV persistence mechanism with a temporary test candidate,
verifies data integrity, error conditions, and cleans up test records without contaminating or wiping the real registry.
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
    print("=" * 70)
    print("=== CIVICFIX AI -- EXP11-P4-C3 PERSISTENCE TEST SUITE ===")
    print("=" * 70)

    with open(c3_registry_path, "r", encoding="utf-8") as f:
        initial_rows = list(csv.DictReader(f))
    initial_count = len(initial_rows)
    print(f"[STEP 1] Initial state verified. Existing records: {initial_count}")

    # 2. Test GET /api/health
    print("\n[STEP 2] Testing GET /api/health...")
    status, headers, body = invoke_handler("GET", "/api/health")
    assert status == 200, f"Expected 200, got {status}"
    health_data = json.loads(body.decode("utf-8"))
    assert health_data.get("status") == "ok", "Expected status 'ok'"
    print("  [PASS] Server health probe verified.")

    # 3. Test POST /api/save_decision with temporary test candidate
    print("\n[STEP 3] Testing POST /api/save_decision with TEST_INVESTIGATION_001...")
    test_record = {
        "image_id": "TEST_INVESTIGATION_001",
        "original_filename": "test_image_999.jpg",
        "sha256": "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855",
        "reviewer_id": "TEST_AUDITOR",
        "owner_decision": "ACCEPT",
        "workflow_status": "COMPLETED",
        "reviewer_notes": "Temporary verification test record for persistence audit",
        "p4_c2_decision": "HUMAN_ACCEPT",
        "duplicate_cluster_id": "NONE"
    }
    
    status, headers, body = invoke_handler("POST", "/api/save_decision", body=test_record)
    assert status == 200, f"Expected 200, got {status}"
    resp_data = json.loads(body.decode("utf-8"))
    assert resp_data.get("status") == "ok", "Expected status 'ok'"
    print("  [PASS] Record accepted by server.")

    # 4. Verify physical CSV file persistence
    print("\n[STEP 4] Verifying physical CSV file persistence...")
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == initial_count + 1, f"Expected {initial_count + 1} records, found {len(rows)}"
    saved_row = [r for r in rows if r["image_id"] == "TEST_INVESTIGATION_001"][0]
    assert saved_row["image_id"] == "TEST_INVESTIGATION_001"
    assert saved_row["owner_decision"] == "ACCEPT"
    assert saved_row["workflow_status"] == "COMPLETED"
    print("  [PASS] Physical CSV row verified on disk.")

    # 5. Test GET /api/owner_decisions reflects saved record
    print("\n[STEP 5] Testing GET /api/owner_decisions API...")
    status, headers, body = invoke_handler("GET", "/api/owner_decisions")
    assert status == 200
    decisions_data = json.loads(body.decode("utf-8"))
    assert any(d["image_id"] == "TEST_INVESTIGATION_001" for d in decisions_data["decisions"])
    print("  [PASS] Decision query API reflects test candidate.")

    # 6. Test Error Handling: Invalid decision
    print("\n[STEP 6] Testing validation: invalid decision rejection...")
    bad_record = {
        "image_id": "TEST_INVESTIGATION_002",
        "owner_decision": "SUPER_ACCEPT",
        "workflow_status": "COMPLETED"
    }
    status, headers, body = invoke_handler("POST", "/api/save_decision", body=bad_record)
    assert status == 400
    print("  [PASS] Invalid decision rejected.")

    # 7. Test Error Handling: Invalid workflow_status
    print("\n[STEP 7] Testing validation: invalid workflow_status rejection...")
    bad_wf_record = {
        "image_id": "TEST_INVESTIGATION_003",
        "owner_decision": "ACCEPT",
        "workflow_status": "INVALID_STATUS"
    }
    status, headers, body = invoke_handler("POST", "/api/save_decision", body=bad_wf_record)
    assert status == 400
    print("  [PASS] Invalid workflow_status rejected.")

    # 8. Clean up: Remove test candidate so real registry is completely uncontaminated
    print("\n[STEP 8] Cleaning up test records to ensure zero registry contamination...")
    clean_rows = [r for r in rows if not r["image_id"].startswith("TEST_INVESTIGATION_")]
    with open(c3_registry_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(clean_rows)
        
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        final_rows = list(csv.DictReader(f))
    assert len(final_rows) == initial_count, f"Expected {initial_count} records after cleanup, found {len(final_rows)}"
    print(f"  [PASS] Cleaned up test records. Registry preserved at {len(final_rows)} records.")

    print("\n" + "=" * 70)
    print(">>> ALL PERSISTENCE AND VALIDATION TESTS PASSED (100%) <<<")
    print("=" * 70)

if __name__ == "__main__":
    run_tests()
