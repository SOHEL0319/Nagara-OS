import os
import shutil
import hashlib
from pathlib import Path

root = Path("c:/CivicFix_AI")
p3a2_dir = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_2_VISUAL_REVIEW"
orig_dir = p3a2_dir / "original_images"
manifest_path = p3a2_dir / "EXP07_PHASE3A2_SHA256SUMS.txt"
upload_dir = p3a2_dir / "CHATGPT_UPLOAD"

print("--- STEP 1: VERIFYING SOURCE FILES AGAINST SHA-256 MANIFEST ---")
assert manifest_path.exists(), f"Missing manifest: {manifest_path}"

manifest_lines = manifest_path.read_text(encoding="utf-8").strip().splitlines()
manifest_dict = {}
for line in manifest_lines:
    parts = line.strip().split("  ")
    if len(parts) == 2:
        manifest_dict[parts[1]] = parts[0]

target_files = [
    ("original_images/CAND_A_08.jpg", orig_dir / "CAND_A_08.jpg", "CAND_A_08.jpg"),
    ("original_images/CAND_A_09.jpg", orig_dir / "CAND_A_09.jpg", "CAND_A_09.jpg"),
    ("original_images/CORR_A_01.jpg", orig_dir / "CORR_A_01.jpg", "CORR_A_01.jpg"),
    ("original_images/FINALA_02.jpg", orig_dir / "FINALA_02.jpg", "FINALA_02.jpg"),
    ("EXP07_four_candidate_contact_sheet.jpg", p3a2_dir / "EXP07_four_candidate_contact_sheet.jpg", "EXP07_four_candidate_contact_sheet.jpg")
]

for rel_manifest, full_path, dest_name in target_files:
    if not full_path.exists():
        raise FileNotFoundError(f"Missing required file: {full_path}")
    expected_hash = manifest_dict.get(rel_manifest)
    actual_hash = hashlib.sha256(full_path.read_bytes()).hexdigest().upper()
    if expected_hash != actual_hash:
        raise ValueError(f"Hash mismatch for {full_path}: expected {expected_hash}, got {actual_hash}")
    print(f"[PASS] {dest_name}: {full_path.stat().st_size:,} bytes | SHA-256: {actual_hash[:16]}... Match verified.")

print("\n--- STEP 2: CREATING CHATGPT_UPLOAD DIRECTORY AND COPYING FILES ---")
upload_dir.mkdir(parents=True, exist_ok=True)

for rel_manifest, full_path, dest_name in target_files:
    dest_path = upload_dir / dest_name
    shutil.copy2(full_path, dest_path)
    # verify copy
    copy_hash = hashlib.sha256(dest_path.read_bytes()).hexdigest().upper()
    expected_hash = manifest_dict.get(rel_manifest)
    assert copy_hash == expected_hash, f"Copy hash mismatch for {dest_name}"
    print(f"[COPIED] {dest_name} -> {dest_path.name} (Byte-identical verified)")

print("\n--- STEP 3: WRITING CHATGPT_REVIEW_INSTRUCTIONS.MD ---")
instructions_content = """# CIVICFIX AI — EXP07 FOUR CANDIDATE VISUAL ASSESSMENT
## ChatGPT Independent Review Prompt & Instructions

> **To the Project Owner (Sohel):**  
> Copy and paste the prompt below directly into your ChatGPT conversation, and drag/attach all 5 images (`CAND_A_08.jpg`, `CAND_A_09.jpg`, `CORR_A_01.jpg`, `FINALA_02.jpg`, and `EXP07_four_candidate_contact_sheet.jpg`) into the chat.

---

### PROMPT TO COPY-PASTE INTO CHATGPT:

```markdown
# CIVICFIX AI — EXP07 CHALLENGE DATASET: INDEPENDENT VISUAL AUDIT

You are acting as an expert computer vision dataset auditor, YOLO annotation specialist, and road-infrastructure quality assurance inspector.

I have attached 5 image files:
1. `CAND_A_08.jpg`
2. `CAND_A_09.jpg`
3. `CORR_A_01.jpg`
4. `FINALA_02.jpg`
5. `EXP07_four_candidate_contact_sheet.jpg` (Overview 2x2 grid contact sheet)

## CONTEXT & GOVERNANCE
- These four candidate images belong to Category A (Water-Filled Asphalt Potholes) in the CivicFix AI EXP07 Challenge Dataset.
- The human reviewer of record (Project Owner: Sohel) has assigned an authoritative status of `NEEDS_SECOND_REVIEW` to all four candidates.
- You are providing an independent technical advisory assessment.
- You CANNOT automatically approve, reject, or modify any candidate's official decision. All final decisions are reserved exclusively for the project owner, Sohel.

## YOUR TASK
Inspect the four original photographs and the contact sheet carefully. For EACH candidate, evaluate:

1. **Physical Pothole Evidence:**
   - Is there clear visual evidence of a structural cavity/depression in the road wearing course, or is it an ordinary shallow puddle/surface wetness?
2. **Perimeter Definition & Boundary Clarity:**
   - Are the fracture edges clearly defined against the asphalt pavement, or are they diffuse/ambiguous?
3. **Water / Mud Obstruction:**
   - Does standing water or mud obscure the depth and boundaries of the cavity?
   - How does water reflection or turbidity impact visual detectability?
4. **Image Quality & Scene Context:**
   - Assess sharpness, lighting, exposure, resolution, and whether the context is a genuine vehicular roadway.
5. **Bounding-Box Feasibility & Annotation Uncertainty:**
   - Can a human or model draw a defensible, consistent rectangular bounding box?
   - For multi-focal damage, should it be a single aggregate bounding box or separate boxes?
6. **Benchmark Challenge Value:**
   - Does this candidate provide valuable stress-testing for a YOLO pothole detection model without introducing excessive label noise?

## CANDIDATE METADATA FOR YOUR REFERENCE
- **CAND_A_08**: Resolution: 2698x3767 | License: CC BY-SA 2.0 (Jaggery) | Location: Ponthir, UK | Description: Puddle in a pothole on a paved carriageway.
- **CAND_A_09**: Resolution: 3120x4160 | License: CC BY-SA 4.0 (Joshuamanboah) | Description: Pothole with standing water at asphalt/mud shoulder transition.
- **CORR_A_01**: Resolution: 1000x1494 | License: CC BY-SA 3.0 (kloflins) | Location: Riga, Latvia | Description: Severe multi-pocket spalling with water on an urban street.
- **FINALA_02**: Resolution: 1024x685 | License: CC BY-SA 2.0 (Kenneth Allen) | Location: Seskinore, UK | Description: Rural road pothole filled with opaque brown muddy silt.

## REQUIRED OUTPUT FORMAT
Provide your evaluation formatted as follows:

### 1. Technical Evaluation per Candidate
For each candidate (`CAND_A_08`, `CAND_A_09`, `CORR_A_01`, `FINALA_02`):
- **Visual Observations:** [Key physical features observed]
- **Strengths:** [Why it would be good for the challenge dataset]
- **Weaknesses / Risks:** [Potential label ambiguity, edge blur, or puddle risk]
- **Bounding Box Recommendation:** [Single box vs multiple boxes, tight vs loose]
- **Advisory Recommendation:** [ADVISE_APPROVE | ADVISE_REJECT | ADVISE_HOLD with clear technical justification]

### 2. Comparative Benchmark Ranking
- Rank the 4 candidates from highest dataset value / lowest annotation noise to lowest dataset value / highest noise risk.

### 3. Summary Recommendation for Project Owner (Sohel)
- Clear concluding advice to help Sohel make his final decision.
```

---

## Candidate File Quick-Reference Table

| Filename | Resolution | File Size | License & Creator | Key Feature Under Review |
|---|---|---|---|---|
| `CAND_A_08.jpg` | 2698 x 3767 | 5.81 MB | CC BY-SA 2.0 (Jaggery) | Sharp asphalt fracture rim; clear rainwater pool flush with road grade. |
| `CAND_A_09.jpg` | 3120 x 4160 | 3.57 MB | CC BY-SA 4.0 (Joshuamanboah) | Road-to-mud shoulder transition; diffuse water edge and lower contrast. |
| `CORR_A_01.jpg` | 1000 x 1494 | 408 KB | CC BY-SA 3.0 (kloflins) | Urban compound multi-focal cavity; broken asphalt chunks submerged. |
| `FINALA_02.jpg` | 1024 x 685 | 263 KB | CC BY-SA 2.0 (Kenneth Allen) | Deep vertical tarmac fracture; opaque brown turbid mud water challenge. |
| `EXP07_four_candidate_contact_sheet.jpg` | 2400 x 2400 | 1.41 MB | CivicFix AI | Side-by-side 2x2 comparison grid with aspect-ratio preserved. |
"""

instructions_path = upload_dir / "CHATGPT_REVIEW_INSTRUCTIONS.md"
instructions_path.write_text(instructions_content, encoding="utf-8")
print(f"[CREATED] CHATGPT_REVIEW_INSTRUCTIONS.md -> {instructions_path} ({instructions_path.stat().st_size:,} bytes)")

print("\n--- STEP 4: VERIFYING CHATGPT_UPLOAD FOLDER CONTENTS ---")
upload_files = sorted(list(upload_dir.iterdir()))
print(f"Total files in {upload_dir.name}: {len(upload_files)}")
for f in upload_files:
    print(f" - {f.name} ({f.stat().st_size:,} bytes)")

assert len(upload_files) == 6, f"Expected 6 files, found {len(upload_files)}"
print("\n[SUCCESS] ALL CHATGPT UPLOAD FILES VERIFIED AND READY.")

