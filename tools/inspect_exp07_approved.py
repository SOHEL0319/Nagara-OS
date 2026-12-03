"""
Inspect the 8 approved EXP07 candidates in detail.
"""

import json
from pathlib import Path
import hashlib
import cv2

root = Path("c:/CivicFix_AI").resolve()
audit_dir = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT"
json_p = audit_dir / "human_review_decisions (1).json"

with open(json_p, "r", encoding="utf-8") as f:
    dec_obj = json.load(f)

candidates = dec_obj.get("candidates", []) if isinstance(dec_obj, dict) else dec_obj
if isinstance(candidates, dict):
    candidates = list(candidates.values())

approved = [d for d in candidates if d.get("human_decision") == "HUMAN_APPROVED"]
print(f"Total approved candidates: {len(approved)}")

dossier_dir = root / "reports/EXP07_design_review/EXP07_Human_Review/category_A_review"

for a in approved:
    cid = a["candidate_id"]
    cat = a.get("category")
    sha = a.get("image_sha256")
    rat = a.get("review_rationale")
    fn = a.get("staged_filename")
    
    # Check dossiers
    dossier_file = dossier_dir / f"{cid}_review.md"
    dossier_exists = dossier_file.exists()
    
    # Find original image file
    # Look across staging directories
    img_candidates = list(root.glob(f"dataset/**/{fn}")) + list(root.glob(f"dataset/**/{cid}.jpg")) + list(root.glob(f"reports/**/{cid}.jpg"))
    img_found = None
    for ic in img_candidates:
        if ic.is_file():
            actual_sha = hashlib.sha256(ic.read_bytes()).hexdigest().upper()
            if actual_sha == sha:
                img_found = ic
                break
                
    img_dims = None
    if img_found:
        im = cv2.imread(str(img_found))
        if im is not None:
            img_dims = (im.shape[1], im.shape[0]) # (w, h)
            
    print("=" * 80)
    print(f"Candidate: {cid} | Category: {cat}")
    print(f"File: {fn} | Stored SHA-256: {sha}")
    print(f"Image Located: {img_found} (Dimensions: {img_dims})")
    print(f"Review Rationale: {rat}")
    print(f"Dossier: {dossier_file} (Exists: {dossier_exists})")
    
    # Check if any label file exists anywhere for this candidate
    label_files = list(root.glob(f"**/{cid}.txt"))
    print(f"Label files found for {cid}: {label_files}")
