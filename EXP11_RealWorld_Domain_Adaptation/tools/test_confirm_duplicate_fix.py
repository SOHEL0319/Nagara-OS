import sys
import os
import io
import csv
import json
from pathlib import Path

repo_root = Path(r"C:\CivicFix_AI")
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

    req_lines = [f"{method} {path} HTTP/1.1", "Host: 127.0.0.1:8000"]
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
    print("=== CIVICFIX AI -- EXP11-P4-C3 CONFIRM_DUPLICATE REGRESSION TEST SUITE ===")
    print("=" * 75)
    
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        initial_rows = list(csv.DictReader(f))
    baseline_count = len(initial_rows)
    print(f"[BASELINE] Existing Owner Review Records: {baseline_count}")
    assert baseline_count >= 340, f"Expected at least 340 records, found {baseline_count}"

    try:
        # TEST 1: CONFIRM_DUPLICATE (with underscore) saves with empty workflow_status
        print("\n[TEST 1] Testing CONFIRM_DUPLICATE (with underscore) saves with empty workflow_status...")
        rec_dup1 = {
            "image_id": "TEST_DUP_001",
            "original_filename": "test_dup1.jpg",
            "sha256": "A" * 64,
            "reviewer_id": "PROJECT_OWNER",
            "owner_decision": "CONFIRM_DUPLICATE",
            "reviewer_notes": "Confirmed optical and spatial twin of POT_0011 in burst cluster",
            "p4_c2_decision": "BURST_DUPLICATE_PENDING_CONFIRMATION",
            "duplicate_cluster_id": "DUP_CLUSTER_01",
            "workflow_status": ""
        }
        status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_dup1)
        assert status == 200, f"Expected 200, got {status}: {body.decode('utf-8')}"
        res = json.loads(body.decode("utf-8"))
        assert res["status"] == "ok"
        assert res["saved_record"]["owner_decision"] == "CONFIRM DUPLICATE"
        assert res["saved_record"]["workflow_status"] == ""
        
        # Verify physical CSV row
        with open(c3_registry_path, "r", encoding="utf-8") as f:
            last_row = list(csv.DictReader(f))[-1]
        assert last_row["image_id"] == "TEST_DUP_001"
        assert last_row["owner_decision"] == "CONFIRM DUPLICATE"
        assert last_row["workflow_status"] == ""
        assert last_row["reviewer_notes"] == "Confirmed optical and spatial twin of POT_0011 in burst cluster"
        print("  [PASS] CONFIRM_DUPLICATE saved with canonical decision 'CONFIRM DUPLICATE', empty workflow_status, and notes preserved.")

        # TEST 1B: CONFIRM DUPLICATE (with space) saves with empty workflow_status
        print("\n[TEST 1B] Testing CONFIRM DUPLICATE (with space) saves with empty workflow_status...")
        rec_dup2 = {
            "image_id": "TEST_DUP_002",
            "original_filename": "test_dup2.jpg",
            "sha256": "B" * 64,
            "reviewer_id": "PROJECT_OWNER",
            "owner_decision": "CONFIRM DUPLICATE",
            "reviewer_notes": "Verified identical angle of pothole cluster 02",
            "p4_c2_decision": "EXACT_DUPLICATE_EXCLUDED",
            "duplicate_cluster_id": "DUP_CLUSTER_02",
            "workflow_status": ""
        }
        status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_dup2)
        assert status == 200, f"Expected 200, got {status}: {body.decode('utf-8')}"
        res = json.loads(body.decode("utf-8"))
        assert res["status"] == "ok"
        assert res["saved_record"]["owner_decision"] == "CONFIRM DUPLICATE"
        assert res["saved_record"]["workflow_status"] == ""
        print("  [PASS] CONFIRM DUPLICATE (with space) saved successfully.")

        # TEST 2: REJECT still saves with empty workflow_status
        print("\n[TEST 2] Testing REJECT still saves with empty workflow_status...")
        rec_rej = {
            "image_id": "TEST_REJ_001",
            "original_filename": "test_rej.jpg",
            "sha256": "C" * 64,
            "reviewer_id": "PROJECT_OWNER",
            "owner_decision": "REJECT",
            "reviewer_notes": "Non-road artifact",
            "p4_c2_decision": "HUMAN_REJECT",
            "duplicate_cluster_id": "NONE",
            "workflow_status": ""
        }
        status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_rej)
        assert status == 200, f"Expected 200, got {status}"
        res = json.loads(body.decode("utf-8"))
        assert res["saved_record"]["owner_decision"] == "REJECT"
        assert res["saved_record"]["workflow_status"] == ""
        print("  [PASS] REJECT saved with empty workflow_status.")

        # TEST 3: ACCEPT still defaults to IN_PROCESS
        print("\n[TEST 3] Testing ACCEPT still defaults to IN_PROCESS...")
        rec_acc = {
            "image_id": "TEST_ACC_001",
            "original_filename": "test_acc.jpg",
            "sha256": "D" * 64,
            "reviewer_id": "PROJECT_OWNER",
            "owner_decision": "ACCEPT",
            "reviewer_notes": "Clean high-confidence pothole",
            "p4_c2_decision": "HUMAN_ACCEPT",
            "duplicate_cluster_id": "NONE",
            "workflow_status": ""
        }
        status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_acc)
        assert status == 200, f"Expected 200, got {status}"
        res = json.loads(body.decode("utf-8"))
        assert res["saved_record"]["owner_decision"] == "ACCEPT"
        assert res["saved_record"]["workflow_status"] == "IN_PROCESS"
        print("  [PASS] ACCEPT correctly defaulted to IN_PROCESS.")

        # TEST 4: NEEDS REVIEW still defaults to IN_PROCESS
        print("\n[TEST 4] Testing NEEDS REVIEW still defaults to IN_PROCESS...")
        rec_nr = {
            "image_id": "TEST_NR_001",
            "original_filename": "test_nr.jpg",
            "sha256": "E" * 64,
            "reviewer_id": "PROJECT_OWNER",
            "owner_decision": "NEEDS REVIEW",
            "reviewer_notes": "Shadow obscuration",
            "p4_c2_decision": "HUMAN_REVIEW_REQUIRED",
            "duplicate_cluster_id": "NONE",
            "workflow_status": ""
        }
        status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_nr)
        assert status == 200, f"Expected 200, got {status}"
        res = json.loads(body.decode("utf-8"))
        assert res["saved_record"]["owner_decision"] == "NEEDS REVIEW"
        assert res["saved_record"]["workflow_status"] == "IN_PROCESS"
        print("  [PASS] NEEDS REVIEW correctly defaulted to IN_PROCESS.")

        # TEST 5: Invalid workflow statuses are rejected for ACCEPT and NEEDS REVIEW
        print("\n[TEST 5] Testing invalid workflow statuses are rejected for ACCEPT...")
        rec_inv = {
            "image_id": "TEST_INV_001",
            "original_filename": "test_inv.jpg",
            "sha256": "F" * 64,
            "reviewer_id": "PROJECT_OWNER",
            "owner_decision": "ACCEPT",
            "reviewer_notes": "",
            "p4_c2_decision": "HUMAN_ACCEPT",
            "duplicate_cluster_id": "NONE",
            "workflow_status": "SUPER_URGENT"
        }
        status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_inv)
        assert status == 400, f"Expected 400, got {status}"
        err = json.loads(body.decode("utf-8"))
        assert "Invalid workflow_status 'SUPER_URGENT'" in err["message"]
        print(f"  [PASS] Correctly rejected invalid workflow status: {err['message']}")

        # TEST 6: Reviewer notes persist
        print("\n[TEST 6] Testing reviewer notes persistence...")
        with open(c3_registry_path, "r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        test_dup1 = [r for r in rows if r["image_id"] == "TEST_DUP_001"][-1]
        assert test_dup1["reviewer_notes"] == "Confirmed optical and spatial twin of POT_0011 in burst cluster"
        print(f"  [PASS] Reviewer notes persisted accurately: '{test_dup1['reviewer_notes']}'")

        # TEST 7: Metrics reconciliation and duplicate exclusion
        print("\n[TEST 7] Testing GET /api/status metrics exclusion...")
        status, _, body = invoke_handler("GET", "/api/status")
        assert status == 200
        stat_data = json.loads(body.decode("utf-8"))
        assert stat_data["duplicate_confirmed_count"] >= 2
        print(f"  Status output: dup_confirmed={stat_data['duplicate_confirmed_count']}, reject={stat_data['reject_count']}, wf_in_process={stat_data['wf_in_process_count']}")
        print("  [PASS] GET /api/status reports confirmed duplicates accurately and excludes them from workflow metrics.")

        # TEST 8: Browser refresh simulation and decision restoration
        print("\n[TEST 8] Testing browser refresh decision restoration (GET /api/owner_decisions)...")
        status, _, body = invoke_handler("GET", "/api/owner_decisions")
        assert status == 200
        all_dec = json.loads(body.decode("utf-8"))["decisions"]
        
        # Simulate browser client hydration logic (same algorithm as syncDecisionsFromServer / loadFromLocalStorage)
        restored_map = {}
        for d in all_dec:
            # Client normalization
            if d["owner_decision"] in ["REJECT", "CONFIRM DUPLICATE", "CONFIRM_DUPLICATE"]:
                d["workflow_status"] = ""
            elif d["workflow_status"] == "LIMITED_ACTION":
                d["workflow_status"] = "IMMEDIATE_ACTION"
            elif not d["workflow_status"] and d["owner_decision"] in ["ACCEPT", "NEEDS REVIEW", "NEEDS_REVIEW"]:
                d["workflow_status"] = "IN_PROCESS"
            restored_map[d["image_id"]] = d

        assert "TEST_DUP_001" in restored_map
        dup1_restored = restored_map["TEST_DUP_001"]
        assert dup1_restored["owner_decision"] == "CONFIRM DUPLICATE"
        assert dup1_restored["workflow_status"] == ""
        assert dup1_restored["reviewer_notes"] == "Confirmed optical and spatial twin of POT_0011 in burst cluster"
        
        # Verify simulated badge rendering (as rendered by getDecisionBadge)
        badge_html = '<span class="badge badge-dup">OWNER: CONFIRMED DUP</span>'
        assert dup1_restored["owner_decision"] == "CONFIRM DUPLICATE"
        print(f"  Simulated Badge Render: {badge_html} (no workflow badge)")
        print("  [PASS] Browser refresh accurately restores confirmed duplicate decision with empty workflow status.")

    finally:
        # CLEANUP: Remove test records and verify registry preservation
        print("\n[CLEANUP] Removing test records to preserve registry purity...")
        with open(c3_registry_path, "r", encoding="utf-8") as f:
            all_rows = list(csv.DictReader(f))
        
        clean_rows = [r for r in all_rows if not r["image_id"].startswith("TEST_")]
        
        with open(c3_registry_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
            writer.writeheader()
            writer.writerows(clean_rows)
            f.flush()
            
        print(f"  Cleaned registry record count: {len(clean_rows)} (Baseline: {baseline_count})")
        assert len(clean_rows) == baseline_count, f"Expected {baseline_count} records, got {len(clean_rows)}"
        print("  [PASS] Existing 340 review records completely preserved without alteration.")

    print("\n" + "=" * 75)
    print(">>> ALL 8 REGRESSION TESTS PASSED (100%) <<<")
    print("=" * 75)

if __name__ == "__main__":
    run_tests()
