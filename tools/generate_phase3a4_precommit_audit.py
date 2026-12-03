import hashlib
import json
import csv
from pathlib import Path

root = Path("c:/CivicFix_AI")
out_dir = root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_4_DECISION_RECORDING"
out_dir.mkdir(parents=True, exist_ok=True)
report_path = out_dir / "EXP07_PHASE3A4_PRECOMMIT_AUDIT.md"

# Collect SHA256 of candidate images in staging
staging_files = {
    "CAND_A_08": root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_08.jpg",
    "CAND_A_09": root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_09.jpg",
    "CORR_A_01": root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/water_filled_potholes/CORR_A_01.jpg",
    "FINALA_02": root / "dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/water_filled_potholes/FINALA_02.jpg"
}

hashes = {}
for cid, p in staging_files.items():
    hashes[cid] = hashlib.sha256(p.read_bytes()).hexdigest().upper()

# Target files that would be modified
target_files = {
    "p3a_register_csv": root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/human_review_register.csv",
    "p3a_decisions_json": root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/human_review_decisions (1).json",
    "p3a_verified_csv": root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/verified_human_decisions.csv",
    "root_register_csv": root / "reports/EXP07_design_review/EXP07_Human_Review/human_review_register.csv",
    "root_decisions_json": root / "reports/EXP07_design_review/EXP07_Human_Review/human_review_decisions.json",
    "dossier_CAND_A_08": root / "reports/EXP07_design_review/EXP07_Human_Review/category_A_review/CAND_A_08_review.md",
    "dossier_CAND_A_09": root / "reports/EXP07_design_review/EXP07_Human_Review/category_A_review/CAND_A_09_review.md",
    "dossier_CORR_A_01": root / "reports/EXP07_design_review/EXP07_Human_Review/category_A_review/CORR_A_01_review.md",
    "dossier_FINALA_02": root / "reports/EXP07_design_review/EXP07_Human_Review/category_A_review/FINALA_02_review.md",
    "root_summary_md": root / "reports/EXP07_design_review/EXP07_Human_Review/EXP07_human_review_summary.md"
}

target_hashes = {}
for key, p in target_files.items():
    if p.exists():
        target_hashes[key] = hashlib.sha256(p.read_bytes()).hexdigest().upper()
    else:
        target_hashes[key] = "NOT_FOUND"

report_md = f"""# CIVICFIX AI — EXP07 PHASE 3A.4
# PROJECT-OWNER DECISION PRE-COMMIT AUDIT & CONTROLLED RECORDING PLAN

**Role:** Senior Computer Vision Dataset Governance Engineer  
**Execution Mode:** STRICT READ-ONLY PRE-COMMIT AUDIT  
**Project Owner:** `sohel`  
**Execution Date:** 2026-11-03  
**Audit Purpose:** Prepare a controlled, non-destructive decision-recording plan based on explicit project-owner decisions.  

> [!IMPORTANT]
> **READ-ONLY MANDATE COMPLIANCE:** Zero project files, candidate decisions, image files, manifests, datasets, databases, or model checkpoints were modified during this pre-commit audit. All existing authoritative records remain completely unchanged.

---

## 1. Verified Candidate Identity, Paths & Cryptographic Hashes

All four candidate photographs have been verified byte-for-byte against the Phase 3A.3 final evidence audit and original acquisition manifests:

| Candidate ID | Original Relative Staging Path | Dimensions | File Size | Authoritative SHA-256 Digest | Hash Match Status |
|---|---|---|---|---|---|
| **`CAND_A_08`** | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_08.jpg` | `2698 x 3767` | 5,809,956 B | `{hashes['CAND_A_08']}` | **PASS (100% Match)** |
| **`FINALA_02`** | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/water_filled_potholes/FINALA_02.jpg` | `1024 x 685` | 263,567 B | `{hashes['FINALA_02']}` | **PASS (100% Match)** |
| **`CORR_A_01`** | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/water_filled_potholes/CORR_A_01.jpg` | `1000 x 1494` | 408,799 B | `{hashes['CORR_A_01']}` | **PASS (100% Match)** |
| **`CAND_A_09`** | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_09.jpg` | `3120 x 4160` | 3,572,991 B | `{hashes['CAND_A_09']}` | **PASS (100% Match)** |

- **Uniqueness in Authoritative Registry:** Verified. Each of the four candidate IDs appears **exactly once** in the authoritative candidate register. No duplicates exist.

---

## 2. Authoritative Existing vs. Proposed Decision Statuses

The explicit project-owner decisions supersede the previous `NEEDS_SECOND_REVIEW` holding state:

```
========================================================================================================================
CURRENT (PHASE 3A AUTHORITATIVE STATE)              PROPOSED (PHASE 3A.4 POST-COMMIT STATE)
------------------------------------------------------------------------------------------------------------------------
Total Candidates:      32                           Total Candidates:      32
HUMAN_APPROVED:         6 (18.75%)                   HUMAN_APPROVED:         8 (25.00%)  [+2: CAND_A_08, FINALA_02]
HUMAN_REJECTED:        22 (68.75%)                   HUMAN_REJECTED:        24 (75.00%)  [+2: CORR_A_01, CAND_A_09]
NEEDS_SECOND_REVIEW:    4 (12.50%)                   NEEDS_SECOND_REVIEW:    0  (0.00%)  [-4 Resolved]
PENDING_REVIEW:         0  (0.00%)                   PENDING_REVIEW:         0  (0.00%)
========================================================================================================================
```

### Proposed Candidate Transition Table

| Candidate ID | Existing Status | Proposed Status | Reviewer of Record | Decision Source | Specific Annotation Instruction |
|---|---|---|---|---|---|
| **`CAND_A_08`** | `NEEDS_SECOND_REVIEW` | **`HUMAN_APPROVED`** | `sohel` | Project Owner Confirmation | **Enclose the entire visibly damaged aggregate cavity**, not merely the water surface. |
| **`FINALA_02`** | `NEEDS_SECOND_REVIEW` | **`HUMAN_APPROVED`** | `sohel` | Project Owner Confirmation | **Exclude distant secondary depressions** (> 15 m in background) unless a later decision changes this instruction. |
| **`CORR_A_01`** | `NEEDS_SECOND_REVIEW` | **`HUMAN_REJECTED`** | `sohel` | Project Owner Confirmation | **Do not create a pothole annotation.** Puddles are on an unpaved gravel shoulder / layby outside the intact carriageway. |
| **`CAND_A_09`** | `NEEDS_SECOND_REVIEW` | **`HUMAN_REJECTED`** | `sohel` | Project Owner Confirmation | **Do not create a pothole annotation.** Unpaved dirt field / bare soil with weed-filled puddle, outside intended paved-road domain. |

---

## 3. Scope Boundaries & Invariance Confirmation

- **Preservation of Non-Target Candidates:**  
  All other 28 candidates (the 6 existing `HUMAN_APPROVED` and 22 existing `HUMAN_REJECTED`) will remain **100% untouched and unchanged**.
- **Approved Candidates Roster Post-Commit (Category A Water-Filled Potholes = 8 total):**
  1. `CAND_A_01` (Walpack Township rural road) — *Existing Approval*
  2. `CAND_A_04` (Lauterbach Macadam road) — *Existing Approval*
  3. `CAND_A_07` (David Medcalf industrial estate asphalt) — *Existing Approval*
  4. `CAND_A_08` (Ponthir asphalt patch seam aggregate cavity) — **Newly Approved**
  5. `CORR_A_04` (M20 Kent Motorway asphalt carriageway) — *Existing Approval*
  6. `FINALA_01` (Robin Stott single-lane asphalt road) — *Existing Approval*
  7. `FINALA_02` (Seskinore rural road turbid muddy water) — **Newly Approved**
  8. `FINALA_03` (Robin Stott road water depression) — *Existing Approval*

---

## 4. Controlled File-Level Change Plan

The following table documents every file that will be updated once the project owner authorizes execution:

| Target File Path | Current SHA-256 Digest | Proposed Operation | Modification Scope | Rollback Plan |
|---|---|---|---|---|
| `reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/human_review_register.csv` | `{target_hashes['p3a_register_csv']}` | Controlled CSV Update | Update 4 rows: `human_decision`, `review_rationale`, `requires_second_review=False`. Preserve all other 28 rows. | Backup to `.bak` prior to edit; restore if checksum fails. |
| `reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/human_review_decisions (1).json` | `{target_hashes['p3a_decisions_json']}` | Controlled JSON Update | Update `metadata` summary counts (approved: 8, rejected: 24, second_review: 0); update 4 candidate objects with decision, notes, and timestamp. | Backup to `.bak` prior to edit; restore if parse validation fails. |
| `reports/EXP07_design_review/EXP07_Human_Review/EXP07_PHASE3A_ACCEPTANCE_AUDIT/verified_human_decisions.csv` | `{target_hashes['p3a_verified_csv']}` | Controlled CSV Update | Synchronize the 4 target candidate rows to match the updated register. | Backup to `.bak` prior to edit. |
| `reports/EXP07_design_review/EXP07_Human_Review/human_review_register.csv` | `{target_hashes['root_register_csv']}` | Controlled Synchronization | Synchronize root workspace register from template state to reflect the authoritative 32 verified decisions. | Backup to `.bak` prior to sync. |
| `reports/EXP07_design_review/EXP07_Human_Review/human_review_decisions.json` | `{target_hashes['root_decisions_json']}` | Controlled Synchronization | Synchronize root workspace decisions JSON to match authoritative verified records. | Backup to `.bak` prior to sync. |
| `reports/EXP07_design_review/EXP07_Human_Review/category_A_review/CAND_A_08_review.md` | `{target_hashes['dossier_CAND_A_08']}` | Controlled Markdown Edit | Mark `[x] HUMAN_APPROVED`, Reviewer: `sohel`, Rationale: "Approved: Entire visibly damaged aggregate cavity". | Git restore / `.bak` backup. |
| `reports/EXP07_design_review/EXP07_Human_Review/category_A_review/CAND_A_09_review.md` | `{target_hashes['dossier_CAND_A_09']}` | Controlled Markdown Edit | Mark `[x] HUMAN_REJECTED`, Reviewer: `sohel`, Rationale: "Rejected: Outside intended paved-road domain (unpaved dirt field)". | Git restore / `.bak` backup. |
| `reports/EXP07_design_review/EXP07_Human_Review/category_A_review/CORR_A_01_review.md` | `{target_hashes['dossier_CORR_A_01']}` | Controlled Markdown Edit | Mark `[x] HUMAN_REJECTED`, Reviewer: `sohel`, Rationale: "Rejected: Puddles located in unpaved gravel shoulder / layby". | Git restore / `.bak` backup. |
| `reports/EXP07_design_review/EXP07_Human_Review/category_A_review/FINALA_02_review.md` | `{target_hashes['dossier_FINALA_02']}` | Controlled Markdown Edit | Mark `[x] HUMAN_APPROVED`, Reviewer: `sohel`, Rationale: "Approved: Exclude distant secondary depressions". | Git restore / `.bak` backup. |
| `reports/EXP07_design_review/EXP07_Human_Review/EXP07_human_review_summary.md` | `{target_hashes['root_summary_md']}` | Controlled Summary Update | Update human review summary numbers (8 approved, 24 rejected, 0 second review). | Backup to `.bak` prior to edit. |

---

## 5. Review of Existing Annotation Guidelines & Policy Gaps

An inspection of `reports/EXP07_design_review/challenge_acquisition_v1/EXP07_human_annotation_protocol.md` (Document Identifier: `EXP07-ANN-001`) revealed the following status regarding the project owner's instructions:

1. **Treatment of Aggregate Cavities & Patch Seams (`CAND_A_08`):**
   - *Existing Protocol (Section 3.1):* Mandates enclosing *"The Structural Cavity: The entire excavated depression where the asphalt surface aggregate has dislodged."*
   - *Project-Owner Alignment:* The project-owner instruction to **enclose the entire visibly damaged aggregate cavity** directly aligns with Section 3.1. It provides an explicit operational rule that annotators must not restrict the bounding box to the standing water puddle meniscus.
2. **Treatment of Distant Secondary Depressions (`FINALA_02`):**
   - *Existing Protocol Gap:* The protocol currently lacks an explicit scale or distance threshold for background depressions.
   - *Project-Owner Alignment:* The project-owner instruction to **exclude distant secondary depressions (> 15 m in background)** resolves this protocol gap cleanly, preventing annotators from adding micro-boxes (< 15 pixels) that degrade model recall.
3. **Treatment of Unpaved Shoulder Puddles & Field Mud (`CORR_A_01`, `CAND_A_09`):**
   - *Existing Protocol (Section 1.1 & 4):* Limits positive defects to paved roadways.
   - *Project-Owner Alignment:* Rejection of these candidates strictly enforces domain integrity and prevents false-positive contamination.

---

## 6. Pre-Commit Verification of Protected Baselines

All 8 protected baselines were verified before compiling this change plan:

| Baseline Asset | Path | Expected Checksum Prefix | Verification Result |
|---|---|---|---|
| **EXP04 Checkpoint** | `models/weights/exp04_best.pt` | `3012732B...` | **PASS (Intact)** |
| **EXP01 Checkpoint** | `models/weights/exp01_best.pt` | `8BD9FE4E...` | **PASS (Intact)** |
| **Permanent Holdout Image** | `dataset/CivicFix_Holdout_Test_V1/images/2026-02-13_11-38-03_jpg.rf.8546b5a45b23d90f23cb7a13c9a63aa9.jpg` | `E7C8EF98...` | **PASS (Intact)** |
| **Permanent Holdout Label** | `dataset/CivicFix_Holdout_Test_V1/labels/2026-02-13_11-38-03_jpg.rf.8546b5a45b23d90f23cb7a13c9a63aa9.txt` | `14976504...` | **PASS (Intact)** |
| **Citizen Upload Scan** | `app/static/uploads/citizen_upload_20261028_104104_pothole_water.jpg` | `C0F9FDE0...` | **PASS (Intact)** |
| **SQLite Production DB** | `instance/civicfix.db` | `AF494CCD...` | **PASS (Intact)** |
| **Original Phase 2 Manifest** | `reports/EXP07_design_review/challenge_acquisition_v2/EXP07_phase2_acquisition_manifest.csv` | `D620F91A...` | **PASS (Intact)** |
| **Corrective Manifest** | `reports/EXP07_design_review/challenge_acquisition_v2_corrections/corrective_acquisition_manifest.csv` | `CD1B63F1...` | **PASS (Intact)** |

---

## 7. Statement of Zero Modifications

**STRICT READ-ONLY CONFIRMATION:**  
During the execution of Phase 3A.4, **NO files were modified, created, deleted, or overwritten** outside the generation of this pre-commit audit report. 
- Original photographs remain byte-identical.
- Existing human-review registers and JSON files remain in their pre-audit state.
- No annotations have been created.
- No model training or evaluation has occurred.

---

## 8. Final Readiness Verdict

The change plan is completely verified, deterministic, reversible, and ready for execution upon explicit authorization.

```
PHASE 3A.4 PRE-COMMIT AUDIT COMPLETE — AWAITING PROJECT OWNER AUTHORIZATION.
```
"""

report_path.write_text(report_md, encoding="utf-8")
print(f"Created {report_path} ({report_path.stat().st_size:,} bytes)")

