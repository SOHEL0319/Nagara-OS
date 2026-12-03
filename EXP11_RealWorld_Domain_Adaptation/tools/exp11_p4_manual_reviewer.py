"""
CivicFix AI - Interactive Manual Review & Semantic Validation Tool (EXP11-P4-C3)
Senior CV Dataset Engineering & Owner Review Interface

Usage:
  python tools/exp11_p4_manual_reviewer.py --status
  python tools/exp11_p4_manual_reviewer.py --inspect <image_id>
  python tools/exp11_p4_manual_reviewer.py --review-owner
  python tools/exp11_p4_manual_reviewer.py --server
"""

import sys
import os
import csv
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

repo_root = Path("C:/CivicFix_AI")
exp11_root = repo_root / "EXP11_RealWorld_Domain_Adaptation"
meta_dir = exp11_root / "acquisition" / "metadata"
staged_dir = exp11_root / "acquisition" / "public_research" / "staged" / "Road_Anomaly_Detection"
c2_registry_path = meta_dir / "EXP11_P4_C2_HUMAN_REVIEW_REGISTRY.csv"
c3_registry_path = meta_dir / "EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv"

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
    "review_status",
    "workflow_status"
]

def load_c2_registry():
    if not c2_registry_path.exists():
        print(f"Error: C2 registry not found at {c2_registry_path}")
        sys.exit(1)
    with open(c2_registry_path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def load_c3_registry():
    if not c3_registry_path.exists():
        return []
    with open(c3_registry_path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def get_latest_owner_decisions():
    c3_rows = load_c3_registry()
    latest = {}
    for r in c3_rows:
        latest[r["image_id"]] = r
    return latest

def print_status():
    c2_rows = load_c2_registry()
    owner_decisions = get_latest_owner_decisions()
    
    total = len(c2_rows)
    reviewed_cnt = len(owner_decisions)
    unreviewed_cnt = total - reviewed_cnt
    
    from collections import Counter
    counts = Counter(r["owner_decision"] for r in owner_decisions.values())
    
    print("\n=======================================================")
    print("=== CIVICFIX AI -- EXP11-P4-C3 OWNER REVIEW PROGRESS ===")
    print("=======================================================")
    print(f"Total Images:                   {total}")
    print(f"Reviewed by Owner:              {reviewed_cnt} ({reviewed_cnt/total*100:.1f}%)")
    print(f"Not Yet Reviewed:               {unreviewed_cnt} ({unreviewed_cnt/total*100:.1f}%)")
    print("-------------------------------------------------------")
    print(f"  Owner Accepted:               {counts.get('ACCEPT', 0)}")
    print(f"  Owner Rejected:               {counts.get('REJECT', 0)}")
    print(f"  Needs Review:                 {counts.get('NEEDS REVIEW', 0)}")
    print(f"  Duplicate Confirmed:          {counts.get('CONFIRM DUPLICATE', 0) + counts.get('CONFIRM_DUPLICATE', 0)}")
    print(f"  Not A Duplicate:              {counts.get('NOT A DUPLICATE', 0)}")
    wf_counts = Counter(r.get('workflow_status') for r in owner_decisions.values() if r.get('workflow_status') and r.get('owner_decision') not in ['REJECT', 'CONFIRM DUPLICATE', 'CONFIRM_DUPLICATE'])
    print("-------------------------------------------------------")
    print(f"  Workflow - Completed:         {wf_counts.get('COMPLETED', 0)}")
    print(f"  Workflow - In Process:        {wf_counts.get('IN_PROCESS', 0)}")
    print(f"  Workflow - Immediate Action:  {wf_counts.get('IMMEDIATE_ACTION', 0)}")
    print("=======================================================\n")

def inspect_image(target_id):
    c2_rows = load_c2_registry()
    owner_decisions = get_latest_owner_decisions()
    
    rec = None
    for r in c2_rows:
        if r["image_id"] == target_id or r["original_filename"] == target_id:
            rec = r
            break
            
    if not rec:
        print(f"Error: Candidate '{target_id}' not found in registry.")
        return
        
    owner_rec = owner_decisions.get(rec["image_id"])
    
    print(f"\n--- Candidate Details: {rec['image_id']} ({rec['original_filename']}) ---")
    print(f"  Class:                        {rec['original_dataset_class']}")
    print(f"  SHA-256:                      {rec['sha256']}")
    print(f"  P4-C2 Baseline Decision:      {rec['p4_c2_human_decision']}")
    print(f"  Duplicate Cluster:            {rec['duplicate_cluster_id']}")
    print(f"  P3 Screening Verdict:         {rec['p3_screening_verdict']}")
    print(f"  Preliminary Evidence Notes:   {rec['review_evidence_notes']}")
    print("-------------------------------------------------------")
    if owner_rec:
        print(f"  CURRENT OWNER DECISION:       {owner_rec['owner_decision']}")
        print(f"  WORKFLOW STATUS:              {owner_rec.get('workflow_status', 'N/A')}")
        print(f"  Owner Review Timestamp:       {owner_rec['decision_timestamp_utc']}")
        print(f"  Owner Reviewer Notes:         {owner_rec['reviewer_notes']}")
    else:
        print(f"  CURRENT OWNER DECISION:       NOT YET REVIEWED")
    print("-------------------------------------------------------")
    
    folder = "Pothole" if rec["original_dataset_class"] == "pothole" else "Plain"
    img_path = staged_dir / folder / rec["original_filename"]
    if img_path.exists():
        print(f"Image location: {img_path}")
        try:
            os.startfile(img_path)
            print("Opened in default system viewer (read-only).")
        except Exception as e:
            print(f"(System viewer notification: {e})")

def review_owner_cli():
    c2_rows = load_c2_registry()
    owner_decisions = get_latest_owner_decisions()
    
    unreviewed = [r for r in c2_rows if r["image_id"] not in owner_decisions]
    if not unreviewed:
        print("All 600 candidate images have been reviewed by the owner!")
        return
        
    print(f"\nStarting Owner Review Session ({len(unreviewed)} candidates pending).")
    decision_map = {
        "1": "ACCEPT",
        "2": "REJECT",
        "3": "NEEDS REVIEW",
        "4": "CONFIRM DUPLICATE",
        "5": "NOT A DUPLICATE"
    }
    
    for idx, r in enumerate(unreviewed):
        print(f"\n[{idx+1}/{len(unreviewed)}] Reviewing: {r['image_id']} ({r['original_filename']} - {r['original_dataset_class']})")
        print(f"  P4-C2 Baseline: {r['p4_c2_human_decision']} | Cluster: {r['duplicate_cluster_id']}")
        print(f"  Notes: {r['review_evidence_notes']}")
        
        folder = "Pothole" if r["original_dataset_class"] == "pothole" else "Plain"
        img_path = staged_dir / folder / r["original_filename"]
        if img_path.exists():
            try:
                os.startfile(img_path)
            except Exception:
                pass
                
        print("\nDecision Options:")
        print("  [1] ACCEPT")
        print("  [2] REJECT")
        print("  [3] NEEDS REVIEW")
        print("  [4] CONFIRM DUPLICATE")
        print("  [5] NOT A DUPLICATE")
        print("  [s] Skip candidate")
        print("  [q] Quit session")
        
        choice = input("Enter decision (1-5, s, q): ").strip().lower()
        if choice == 'q':
            print("Review session paused. Progress preserved.")
            break
        elif choice == 's':
            continue
        elif choice in decision_map:
            decision = decision_map[choice]
            notes = input("Enter reviewer notes (optional): ").strip()
            
            # Confirmation requirement
            confirm = input(f"Confirm decision '{decision}' for {r['image_id']}? [y/N]: ").strip().lower()
            if confirm == 'y':
                record = {
                    "image_id": r["image_id"],
                    "original_filename": r["original_filename"],
                    "sha256": r["sha256"],
                    "reviewer_id": "PROJECT_OWNER",
                    "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "owner_decision": decision,
                    "reviewer_notes": notes,
                    "p4_c2_decision": r["p4_c2_human_decision"],
                    "duplicate_cluster_id": r["duplicate_cluster_id"],
                    "review_status": f"OWNER_{decision.replace(' ', '_')}"
                }
                
                with open(c3_registry_path, "a", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=FIELDNAMES_C3)
                    if c3_registry_path.stat().st_size == 0:
                        writer.writeheader()
                    writer.writerow(record)
                    f.flush()
                print(f"SAVED: {r['image_id']} -> {decision}")
            else:
                print("Cancelled. Decision was not saved.")
        else:
            print("Invalid selection. Skipped.")

def main():
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg == "--status":
            print_status()
        elif arg == "--inspect" and len(sys.argv) > 2:
            inspect_image(sys.argv[2])
        elif arg == "--review-owner":
            review_owner_cli()
        elif arg == "--server":
            from exp11_p4_dashboard_server import run_server
            run_server(port=8080, open_browser=True)
        else:
            print(f"Unknown argument: {arg}")
            print("Usage: python exp11_p4_manual_reviewer.py [--status | --inspect <id> | --review-owner | --server]")
    else:
        print_status()

if __name__ == "__main__":
    main()
