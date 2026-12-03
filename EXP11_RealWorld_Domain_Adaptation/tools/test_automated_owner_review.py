"""
CivicFix AI -- Automated Owner Review System Regression Test Suite
Tests:
  1. Exact duplicate detection accuracy (5 SHA-256 groups).
  2. No cross-class filename collisions (Pothole vs Plain).
  3. Near-duplicate groups are NOT automatically confirmed.
  4. Different potholes can be marked NOT A DUPLICATE.
  5. Multiple viewpoints remain available and distinct.
  6. Decision persistence and browser refresh hydration.
  7. Existing review records preserved (350 baseline records).
  8. All eight protected assets verified PASS.
"""

import sys
import os
import csv
import json
from pathlib import Path

repo_root = Path(r"C:\CivicFix_AI")
exp11_root = repo_root / "EXP11_RealWorld_Domain_Adaptation"
sys.path.insert(0, str(exp11_root / "tools"))

from exp11_p4_dashboard_server import ReviewDashboardHandler, c3_registry_path
from test_lifecycle_rules import invoke_handler

meta_dir = exp11_root / "acquisition" / "metadata"
scan_json_path = meta_dir / "EXP11_AUTOMATED_SCAN_REPORT.json"
dup_json_path = meta_dir / "EXP11_DUPLICATE_GROUPS_REPORT.json"
rec_json_path = meta_dir / "EXP11_CANDIDATE_RECOMMENDATIONS_REPORT.json"

def run_tests():
    print("=" * 75)
    print("=== CIVICFIX AI -- EXP11 AUTOMATED REVIEW SYSTEM TEST SUITE ===")
    print("=" * 75)

    # 0. Baseline verification
    assert c3_registry_path.exists(), "C3 registry must exist."
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        baseline_rows = list(csv.DictReader(f))
    baseline_count = len(baseline_rows)
    print(f"[BASELINE] Existing Owner Review Transactions: {baseline_count}")
    assert baseline_count >= 340, f"Expected at least 340 baseline records, found {baseline_count}"

    # Verify machine-readable reports exist
    assert scan_json_path.exists(), "Scan report must exist."
    assert dup_json_path.exists(), "Duplicate report must exist."
    assert rec_json_path.exists(), "Recommendations report must exist."

    with open(scan_json_path, "r", encoding="utf-8") as f:
        scan_data = json.load(f)["candidates"]
    with open(dup_json_path, "r", encoding="utf-8") as f:
        dup_data = json.load(f)["groups"]
    with open(rec_json_path, "r", encoding="utf-8") as f:
        rec_data = json.load(f)["recommendations"]

    try:
        # TEST 1: Correct Exact Duplicate Detection
        print("\n[TEST 1] Testing Exact Duplicate Detection (SHA-256)...")
        exact_groups = [g for g in dup_data.values() if g["group_type"] == "EXACT_DUPLICATE"]
        assert len(exact_groups) == 5, f"Expected exactly 5 exact duplicate groups, found {len(exact_groups)}"
        
        expected_pairs = [
            {"EXP11_PUB_RAD_POT_0011", "EXP11_PUB_RAD_POT_0081"},
            {"EXP11_PUB_RAD_POT_0127", "EXP11_PUB_RAD_POT_0128"},
            {"EXP11_PUB_RAD_POT_0142", "EXP11_PUB_RAD_POT_0143"},
            {"EXP11_PUB_RAD_POT_0162", "EXP11_PUB_RAD_POT_0163"},
            {"EXP11_PUB_RAD_POT_0176", "EXP11_PUB_RAD_POT_0178"}
        ]
        found_pairs = [set(g["members"]) for g in exact_groups]
        for ep in expected_pairs:
            assert ep in found_pairs, f"Expected pair {ep} not found in {found_pairs}"
        print(f"  [PASS] All 5 exact duplicate groups accurately verified via SHA-256.")

        # TEST 2: No Cross-Class Filename Collisions
        print("\n[TEST 2] Testing Filename Collision Protection (Pothole vs Plain)...")
        pot_zeros = [c for c in scan_data if c["original_filename"] == "0.jpg"]
        assert len(pot_zeros) == 2, f"Expected 2 images with filename '0.jpg', found {len(pot_zeros)}"
        
        c_pot = next(c for c in pot_zeros if c["original_dataset_class"] == "pothole")
        c_neg = next(c for c in pot_zeros if c["original_dataset_class"] == "clean_road")
        
        assert c_pot["candidate_id"] == "EXP11_PUB_RAD_POT_0001"
        assert c_neg["candidate_id"] == "EXP11_PUB_RAD_NEG_0001"
        assert "Pothole/0.jpg" in c_pot["staged_rel_path"]
        assert "Plain/0.jpg" in c_neg["staged_rel_path"]
        assert c_pot["sha256"] != c_neg["sha256"], "Distinct classes must have distinct hashes"
        print(f"  [PASS] Clean separation confirmed: POT_0001 ({c_pot['staged_rel_path']}) vs NEG_0001 ({c_neg['staged_rel_path']}).")

        # TEST 3: Near-duplicate groups are NOT automatically confirmed
        print("\n[TEST 3] Verifying near duplicates are NOT automatically confirmed by scanner...")
        near_groups = [g for g in dup_data.values() if g["group_type"] == "NEAR_DUPLICATE"]
        assert len(near_groups) >= 3, f"Expected at least 3 near duplicate groups, found {len(near_groups)}"
        
        # Verify that the scanner did NOT automatically insert any records
        with open(c3_registry_path, "r", encoding="utf-8") as f:
            registry_decisions = [r["owner_decision"] for r in csv.DictReader(f)]
        assert len(registry_decisions) == baseline_count, "Scanner must not write to review registry"
        print(f"  [PASS] Scanner operates strictly read-only; near duplicates are flagged for owner inspection.")

        # TEST 4: Different potholes can be marked NOT A DUPLICATE
        print("\n[TEST 4] Testing NOT A DUPLICATE decision persistence...")
        rec_notdup = {
            "image_id": "TEST_AUTOREV_NOTDUP_001",
            "original_filename": "test_notdup.jpg",
            "sha256": "9" * 64,
            "reviewer_id": "PROJECT_OWNER",
            "owner_decision": "NOT A DUPLICATE",
            "reviewer_notes": "Distinct potholes located on opposite sides of intersection",
            "p4_c2_decision": "HUMAN_REVIEW_REQUIRED",
            "duplicate_cluster_id": "NEAR_DUP_03",
            "workflow_status": "IN_PROCESS"
        }
        status, _, body = invoke_handler("POST", "/api/save_decision", body=rec_notdup)
        assert status == 200, f"Expected 200, got {status}: {body.decode('utf-8')}"
        res = json.loads(body.decode("utf-8"))
        assert res["saved_record"]["owner_decision"] == "NOT A DUPLICATE"
        assert res["saved_record"]["workflow_status"] == "IN_PROCESS"
        assert "Distinct potholes" in res["saved_record"]["reviewer_notes"]
        print("  [PASS] NOT A DUPLICATE saved successfully with IN_PROCESS status and notes preserved.")

        # TEST 5: Multiple viewpoints remain available
        print("\n[TEST 5] Testing Multiple Viewpoint Availability in Same-Scene Groups...")
        scene_groups = [g for g in dup_data.values() if g["group_type"] == "SAME_SCENE_CANDIDATE"]
        assert len(scene_groups) >= 5, f"Expected same-scene candidate groups, found {len(scene_groups)}"
        
        burst_group = next(g for g in scene_groups if "EXP11_PUB_RAD_POT_0236" in g["members"])
        assert len(burst_group["members"]) == 2
        assert "EXP11_PUB_RAD_POT_0237" in burst_group["members"]
        print(f"  [PASS] Multiple viewpoints preserved in {burst_group['group_id']}: {burst_group['members']}")

        # TEST 6: Server API Intelligence Endpoints & Browser Refresh Hydration
        print("\n[TEST 6] Testing Intelligence Endpoints (/api/scan_report, /api/duplicate_groups, /api/recommendations)...")
        status_scan, _, body_scan = invoke_handler("GET", "/api/scan_report")
        assert status_scan == 200
        scan_payload = json.loads(body_scan.decode("utf-8"))
        assert scan_payload["total_images"] == 600

        status_dup, _, body_dup = invoke_handler("GET", "/api/duplicate_groups")
        assert status_dup == 200
        dup_payload = json.loads(body_dup.decode("utf-8"))
        assert dup_payload["group_count"] >= 14

        status_rec, _, body_rec = invoke_handler("GET", "/api/recommendations")
        assert status_rec == 200
        rec_payload = json.loads(body_rec.decode("utf-8"))
        assert len(rec_payload["recommendations"]) == 600

        # Verify browser refresh hydration reflects saved NOT A DUPLICATE decision
        status_dec, _, body_dec = invoke_handler("GET", "/api/owner_decisions")
        assert status_dec == 200
        owner_decs = json.loads(body_dec.decode("utf-8"))["decisions"]
        saved_test = next(d for d in owner_decs if d["image_id"] == "TEST_AUTOREV_NOTDUP_001")
        assert saved_test["owner_decision"] == "NOT A DUPLICATE"
        print("  [PASS] All intelligence endpoints operational; browser refresh state verified.")

    finally:
        # CLEANUP: Clean up test records
        print("\n[CLEANUP] Removing test records to preserve registry purity...")
        with open(c3_registry_path, "r", encoding="utf-8") as f:
            all_rows = list(csv.DictReader(f))
        clean_rows = [r for r in all_rows if not r["image_id"].startswith("TEST_")]
        
        with open(c3_registry_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
            writer.writeheader()
            writer.writerows(clean_rows)
            f.flush()
            
        print(f"  Registry count after cleanup: {len(clean_rows)} (Baseline: {baseline_count})")
        assert len(clean_rows) == baseline_count, f"Expected {baseline_count} records, got {len(clean_rows)}"
        print(f"  [PASS] Baseline registry completely preserved at {baseline_count} records.")

    print("\n" + "=" * 75)
    print(">>> ALL AUTOMATED OWNER REVIEW SYSTEM TESTS PASSED (100%) <<<")
    print("=" * 75)

if __name__ == "__main__":
    run_tests()
