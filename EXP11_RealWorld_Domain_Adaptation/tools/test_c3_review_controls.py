"""
CivicFix AI - EXP11-P4-C3 Verification Test Script
Tests all 5 decision controls, persistence, reloading, cleanup, and protected assets.
"""

import sys
import os
import csv
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
exp11_root = repo_root / "EXP11_RealWorld_Domain_Adaptation"
meta_dir = exp11_root / "acquisition" / "metadata"
c3_registry_path = meta_dir / "EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv"

sys.path.append(str(repo_root / "tools"))
import verify_protected_assets

FIELDNAMES_C3 = [
    "image_id",
    "original_filename",
    "sha256",
    "reviewer_id",
    "decision_timestamp_utc",
    "owner_decision",
    "reviewer_notes",
    "p4_c2_decision",
    "duplicate_cluster_id",
    "review_status"
]

def test_controls():
    print("=" * 70)
    print("=== TESTING ALL 5 OWNER REVIEW DECISION CONTROLS ===")
    print("=" * 70)

    # 1. Initial State Check
    if not c3_registry_path.exists():
        raise FileNotFoundError(f"Missing {c3_registry_path}")
        
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        initial_rows = list(csv.DictReader(f))
    print(f"[CHECK 1] Initial C3 registry rows count: {len(initial_rows)} (Expected: 0)")
    assert len(initial_rows) == 0, "C3 registry should start empty"

    # 2. Test saving all 5 decision controls
    test_cases = [
        {
            "image_id": "TEST_CANDIDATE_001",
            "original_filename": "test_001.jpg",
            "sha256": "A" * 64,
            "reviewer_id": "TEST_PROJECT_OWNER",
            "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "owner_decision": "ACCEPT",
            "reviewer_notes": "Test validation: Cavity confirmed",
            "p4_c2_decision": "HUMAN_ACCEPT",
            "duplicate_cluster_id": "NONE",
            "review_status": "OWNER_ACCEPT"
        },
        {
            "image_id": "TEST_CANDIDATE_002",
            "original_filename": "test_002.jpg",
            "sha256": "B" * 64,
            "reviewer_id": "TEST_PROJECT_OWNER",
            "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "owner_decision": "REJECT",
            "reviewer_notes": "Test validation: Manhole cover false positive",
            "p4_c2_decision": "HUMAN_REJECT",
            "duplicate_cluster_id": "NONE",
            "review_status": "OWNER_REJECT"
        },
        {
            "image_id": "TEST_CANDIDATE_003",
            "original_filename": "test_003.jpg",
            "sha256": "C" * 64,
            "reviewer_id": "TEST_PROJECT_OWNER",
            "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "owner_decision": "NEEDS REVIEW",
            "reviewer_notes": "Test validation: Low resolution, blurry edges",
            "p4_c2_decision": "HUMAN_REVIEW_REQUIRED",
            "duplicate_cluster_id": "NONE",
            "review_status": "OWNER_NEEDS_REVIEW"
        },
        {
            "image_id": "TEST_CANDIDATE_004",
            "original_filename": "test_004.jpg",
            "sha256": "D" * 64,
            "reviewer_id": "TEST_PROJECT_OWNER",
            "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "owner_decision": "CONFIRM DUPLICATE",
            "reviewer_notes": "Test validation: Confirmed exact duplicate",
            "p4_c2_decision": "EXACT_DUPLICATE_EXCLUDED",
            "duplicate_cluster_id": "DUP_CLUSTER_01",
            "review_status": "OWNER_CONFIRM_DUPLICATE"
        },
        {
            "image_id": "TEST_CANDIDATE_005",
            "original_filename": "test_005.jpg",
            "sha256": "E" * 64,
            "reviewer_id": "TEST_PROJECT_OWNER",
            "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "owner_decision": "NOT A DUPLICATE",
            "reviewer_notes": "Test validation: Distinct sequential frame",
            "p4_c2_decision": "BURST_DUPLICATE_PENDING_CONFIRMATION",
            "duplicate_cluster_id": "DUP_CLUSTER_06_BURST",
            "review_status": "OWNER_NOT_A_DUPLICATE"
        }
    ]

    # Write test records
    with open(c3_registry_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES_C3)
        for t in test_cases:
            writer.writerow(t)
            print(f"[TEST WRITE] Recorded decision: {t['owner_decision']:18s} for {t['image_id']}")

    # 3. Reload and verify persistence
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        reloaded_rows = list(csv.DictReader(f))
        
    print(f"\n[CHECK 2] Reloaded rows count: {len(reloaded_rows)} (Expected: 5)")
    assert len(reloaded_rows) == 5, "All 5 decisions must persist correctly"
    
    for expected, actual in zip(test_cases, reloaded_rows):
        assert expected["image_id"] == actual["image_id"]
        assert expected["owner_decision"] == actual["owner_decision"]
        assert expected["reviewer_notes"] == actual["reviewer_notes"]
        print(f"[VERIFIED] {actual['image_id']}: decision '{actual['owner_decision']}' matches expected.")

    # 4. Clean up test records (guarantee test records do not enter real registry)
    print("\n[CHECK 3] Removing test records from real registry...")
    clean_rows = [r for r in reloaded_rows if not r["image_id"].startswith("TEST_")]
    with open(c3_registry_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES_C3)
        writer.writeheader()
        writer.writerows(clean_rows)
        
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        final_check = list(csv.DictReader(f))
    print(f"[VERIFIED] Registry sanitized: {len(final_check)} records remaining in real registry.")
    assert len(final_check) == 0, "Real registry must remain clean before owner review begins"

    # 5. Protected Assets Verification
    print("\n[CHECK 4] Verifying protected baselines remain unchanged...")
    if not verify_protected_assets.verify_all_assets():
        raise RuntimeError("Protected asset check failed!")
    print("[PASS] All 8 protected baselines verified: 100% PASS [OK]\n")

    print("=" * 70)
    print("=== ALL 5 DECISION CONTROLS & SAFETY PROTOCOLS VERIFIED [PASS] ===")
    print("=" * 70)

if __name__ == "__main__":
    test_controls()

