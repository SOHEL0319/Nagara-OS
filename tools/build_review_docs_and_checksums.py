import hashlib
from datetime import datetime, timezone
from pathlib import Path

def compute_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()

root = Path("c:/CivicFix_AI")
review_dir = root / "reports/EXP07_design_review/EXP07_Human_Review"

# 1. reviewer_instructions.md
instructions_md = """# CIVICFIX AI — EXP07 HUMAN REVIEWER INSTRUCTIONS

**Protocol:** EXP07 Protocol V1.1 — Phase 2 Human Review  
**Project Root:** `C:\\CivicFix_AI`  
**Workspace:** `reports/EXP07_design_review/EXP07_Human_Review/`  
**Target Candidate Inventory:** 32 Candidates (26 Machine ACCEPT / 6 Machine HOLD)  

---

## 1. OBJECTIVE & ROLE

As the Human Reviewer / Project Owner, your role is to perform independent, manual visual verification of the 32 candidate challenge images. 

**NON-NEGOTIABLE PRINCIPLE:**  
Machine classifications (`ACCEPT` or `HOLD`) are preliminary screening statuses. No image may enter the official EXP07 Challenge Dataset or receive Phase 3 annotations without an explicit, recorded human decision.

---

## 2. HOW TO ACCESS AND CONDUCT THE REVIEW

You have two complementary review interfaces:

### Option A: Interactive Browser Dashboard (Recommended)
1. Open [`review_dashboard.html`](review_dashboard.html) in any standard modern web browser (Edge, Chrome, Firefox).
2. The dashboard loads all 32 candidates grouped by category with full-resolution images, metadata, and machine audit rationale.
3. For each candidate:
   - Select your decision: `HUMAN_APPROVED`, `HUMAN_REJECTED`, `REQUIRES_REPLACEMENT`, or `NEEDS_SECOND_REVIEW`.
   - Enter your reviewer initials / identifier.
   - Enter your observational notes and rationale.
   - Click **"Confirm & Save Decision"**.
4. Progress is automatically saved in your browser's local storage.
5. When finished, click **"Export CSV"** and **"Export JSON"** to save your signed review register directly into `human_review_register.csv` and `human_review_decisions.json`.

### Option B: Markdown Review Dossiers
1. Inspect the individual candidate dossiers located in:
   - `category_A_review/` (10 dossiers: `CAND_A_01` to `FINALA_03`)
   - `category_B_review/` (9 dossiers: `CAND_B_01` to `CORR_B_05`)
   - `category_C_review/` (13 dossiers: `CAND_C_03` to `CORR_C_05`)
2. Fill in the sign-off section at the bottom of each markdown dossier.

---

## 3. DECISION TAXONOMY

Each candidate must receive exactly one of the following four decisions:

1. **`HUMAN_APPROVED`**:
   The image meets 100% of the physical, semantic, visual, and contextual standards for its category. It is authorized for inclusion in the final EXP07 challenge set.
2. **`HUMAN_REJECTED`**:
   The image contains a fatal physical defect, poor framing, missing features, or semantic misclassification. It will be permanently excluded.
3. **`REQUIRES_REPLACEMENT`**:
   The image concept is valid, but the physical execution is unacceptable, requiring an alternative replacement candidate to be acquired in a future round.
4. **`NEEDS_SECOND_REVIEW`**:
   The candidate is borderline or ambiguous, requiring secondary human review before a final approval decision can be confirmed.

---

## 4. CATEGORY EVALUATION STANDARDS

### Category A — Water-Filled Asphalt Potholes (10 Candidates Presented)
- **Mandatory Criteria:**
  1. Paved asphalt road carriageway or car park surface.
  2. Distinct physical depression or excavated cavity in the road structure.
  3. Standing water clearly occupying the cavity depression.
  4. Sharp, delineated broken aggregate fracture perimeter.
  5. High contrast and framing suitable for bounding-box annotation.
- **Immediate Disqualifiers:**
  - Wet or damp surface sheen without a cavity.
  - Ordinary surface puddles on undamaged road.
  - Unpaved dirt, mud, sand, or gravel tracks without asphalt.
  - Flooded streets without visible cavity borders.
- **Attention Items:**
  - `CAND_A_01`: Broad water ruts on unpaved gravel/dirt verge (Machine HOLD).
  - `CAND_A_04`: Macadam forest track water depression (Machine HOLD).
  - `CAND_A_09`: Roadside shoulder transition puddle (Machine HOLD).
  - `FINALA_01`, `02`, `03`: Three independent verified asphalt pothole candidates.

### Category B — Vehicle Wheels (9 Candidates Presented — Deficit of 1)
- **Mandatory Criteria:**
  1. Real vehicle wheel and tire clearly visible in frame.
  2. Wheel is distinguishable from other circular vehicular elements (grilles, badges, lights).
  3. Natural road, street, or pavement context.
  4. Meaningful contribution to vehicle-type diversity.
- **Current Inventory Deficit:**
  - The inventory contains 9 candidates (8 ACCEPT + 1 HOLD).
  - The project target is 10 approved candidates.
  - **Rule:** Do NOT force-approve a weak candidate to reach 10. If all 9 or fewer qualify, record `CATEGORY_B_REPLACEMENT_REQUIRED` for the missing candidate.
- **Attention Items:**
  - `CAND_B_01`: Full AMC AMX in parking lot; wheel is small in frame (Machine HOLD).
  - `CORR_B_01` to `05`: Diverse non-car classes (bicycle, transit bus, construction roller, heavy crane truck, electric vehicle).

### Category C — Municipal Utility Distractors (13 Candidates Presented — Excess of 3)
- **Mandatory Criteria:**
  1. Genuine municipal utility structure (manhole cover, storm drain grate, valve box, linear trench).
  2. In-situ position within drivable or traversable road bed, gutter, or paved verge.
  3. Undamaged operational municipal infrastructure.
- **Current Inventory Selection:**
  - The inventory contains 13 candidates (11 ACCEPT + 2 HOLD).
  - The project target is 10 approved candidates.
  - **Rule:** The reviewer must select the **strongest 10 candidates** to form the final evaluation set, balancing circular manholes and rectangular/square/linear storm grates.
- **Attention Items:**
  - `CAND_C_03`: Manhole cover cropped at bottom-right edge (Machine HOLD).
  - `CAND_C_10`: Secondary Baku manhole cover; minor redundancy with `CAND_C_09` (Machine HOLD).

---

## 5. POST-REVIEW SIGN-OFF

Once all reviews are recorded:
1. Export the final `human_review_register.csv` and `human_review_decisions.json`.
2. Provide written authorization for the next phase (Phase 3 Annotation Preparation).
3. Do not proceed to Phase 3 until all category deficits are formally resolved.
"""
(review_dir / "reviewer_instructions.md").write_text(instructions_md, encoding='utf-8')

# 2. review_session_log.md
session_log_md = f"""# CIVICFIX AI — EXP07 HUMAN REVIEW SESSION LOG

- **Log Initialized:** {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}
- **Protocol:** EXP07 Protocol V1.1
- **Session Focus:** Formal Human Review Workflow Initialization
- **Target Inventory:** 32 Candidates (26 Machine ACCEPT / 6 Machine HOLD)
- **Reviewer Status:** AWAITING PROJECT OWNER REVIEW

---

## 1. PRE-FLIGHT ASSET INTEGRITY AUDIT

All six (6) protected baseline assets and prior staging manifests were verified before initializing the review workspace:

| Asset | Path | SHA-256 Checksum | Status |
|---|---|---|:---:|
| EXP04 Checkpoint | `models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt` | `3012732B1683AB87...` | **PASS** |
| EXP01 Checkpoint | `models/CivicFix_Enhanced_EXP01/weights/best.pt` | `8BD9FE4E18E61203...` | **PASS** |
| Holdout Image | `dataset/CivicFix_V2/test/images/real_pothole_001.jpg` | `E7C8EF98087A1F67...` | **PASS** |
| Holdout Label | `dataset/CivicFix_V2/test/labels/real_pothole_001.txt` | `149765044A3E0D1B...` | **PASS** |
| Citizen Upload | `storage/uploads/scan_c359accb3b52.png` | `C0F9FDE0133F9908...` | **PASS** |
| Production DB | `storage/civicfix.db` | `AF494CCD26A4A987...` | **PASS** |
| Phase 2 Manifest | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv` | `D620F91AE19820D9...` | **PASS** |
| Corrective Manifest | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv` | `CD1B63F1FC24BDC5...` | **PASS** |
| FinalA Manifest | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/metadata/finalA_candidate_manifest.csv` | `B332EF8216A07892...` | **PASS** |

---

## 2. WORKSPACE PROVISIONING RECORD

The human review workspace was initialized in strict read-only isolation:
`reports/EXP07_design_review/EXP07_Human_Review/`

1. `review_dashboard.html`: Fully self-contained local web application with image rendering, category navigation, progress tracking, decision forms, and local storage autosave.
2. `human_review_register.csv`: 32 candidate rows initialized in `PENDING_REVIEW` state.
3. `human_review_decisions.json`: Full metadata schema and audit history array initialized for 32 candidates.
4. `category_A_review/`: 10 individual candidate review dossiers + Category Overview README.
5. `category_B_review/`: 9 individual candidate review dossiers + Category Overview README.
6. `category_C_review/`: 13 individual candidate review dossiers + Category Overview README.
7. `reviewer_instructions.md`: Operational instructions and decision taxonomy documentation.

---

## 3. INVENTORY & DEFICIT AUDIT

| Category | Candidates Presented | ACCEPT | HOLD | Target | Inventory Status |
|:---|:---:|:---:|:---:|:---:|:---|
| **Category A** | 10 | 7 | 3 | 10 | Exact inventory of 10 available for review |
| **Category B** | 9 | 8 | 1 | 10 | Deficit of 1 candidate (`CATEGORY_B_REPLACEMENT_REQUIRED`) |
| **Category C** | 13 | 11 | 2 | 10 | Target exceeded; reviewer to select strongest 10 |

---

## 4. CURRENT SESSION STATE

- **Total Candidates Presented:** 32
- **Reviewed by Human:** 0
- **Pending Review:** 32
- **Workflow State:** `AWAITING_PROJECT_OWNER_REVIEW`
- **Next Step:** Project Owner to review candidates via `review_dashboard.html` or category dossiers.
"""
(review_dir / "review_session_log.md").write_text(session_log_md, encoding='utf-8')

# 3. EXP07_human_review_summary.md
summary_md = f"""# CIVICFIX AI — EXP07 HUMAN REVIEW SUMMARY REPORT

**Protocol:** EXP07 Protocol V1.1  
**Stage:** Phase 2 Human Review Workflow  
**Execution Date:** {datetime.now(timezone.utc).strftime("%Y-%m-%d")}  
**Workflow Directory:** [`reports/EXP07_design_review/EXP07_Human_Review/`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/)  
**Status:** **HUMAN REVIEW WORKFLOW READY — AWAITING PROJECT OWNER REVIEW**

---

## 1. WORKFLOW EXECUTIVE SUMMARY

The human review workflow for the CivicFix AI EXP07 Challenge Set has been successfully established in a completely separate, read-only workspace.

All 32 candidates passing previous machine screening (26 `ACCEPT` and 6 `HOLD`) are staged and presented for independent human evaluation across three semantic categories:
- **Category A (Water-Filled Asphalt Potholes):** 10 candidates presented (7 ACCEPT + 3 HOLD).
- **Category B (Vehicle-Wheel Hard Negatives):** 9 candidates presented (8 ACCEPT + 1 HOLD).
- **Category C (Municipal Utility Hard Negatives):** 13 candidates presented (11 ACCEPT + 2 HOLD).

**Crucial Governance Boundary:**  
No candidate has been automatically approved. All 32 candidates are initialized in `PENDING_REVIEW` state. Approval requires explicit human sign-off via the interactive review dashboard or markdown review dossiers.

---

## 2. CANDIDATE INVENTORY & DEFICIT ANALYSIS

### Category A — Water-Filled Asphalt Potholes (10 Candidates)
- **Target:** 10 approved candidates.
- **Inventory Presented:** 10 candidates (7 Machine ACCEPT + 3 Machine HOLD).
- **Candidates:**
  - Machine ACCEPT (7): `CAND_A_07`, `CAND_A_08`, `CORR_A_01`, `CORR_A_05`, `FINALA_01`, `FINALA_02`, `FINALA_03`
  - Machine HOLD (3): `CAND_A_01`, `CAND_A_04`, `CAND_A_09`
- **Reviewer Task:** Evaluate whether the 3 HOLD candidates meet quality standards or if any ACCEPT candidates exhibit disqualifying defects.

### Category B — Vehicle Wheels (9 Candidates — Deficit of 1)
- **Target:** 10 approved candidates.
- **Inventory Presented:** 9 candidates (8 Machine ACCEPT + 1 Machine HOLD).
- **Candidates:**
  - Machine ACCEPT (8): `CAND_B_04` (muscle car), `CAND_B_07` (rally car), `CAND_B_10` (sports car), `CORR_B_01` (bicycle), `CORR_B_02` (transit bus), `CORR_B_03` (road roller drum), `CORR_B_04` (crane truck), `CORR_B_05` (electric vehicle).
  - Machine HOLD (1): `CAND_B_01` (parking lot car; small wheel).
- **Deficit Finding:**  
  The inventory currently has a deficit of exactly one (1) candidate.  
  Under strict protocol rules, the reviewer must not force-approve a weak image to reach 10. If 9 or fewer qualify, the workflow formally records:  
  `CATEGORY_B_REPLACEMENT_REQUIRED`.

### Category C — Municipal Utilities (13 Candidates — Target Exceeded)
- **Target:** 10 approved candidates.
- **Inventory Presented:** 13 candidates (11 Machine ACCEPT + 2 Machine HOLD).
- **Candidates:**
  - Machine ACCEPT (11): `CAND_C_04` (Düsseldorf), `CAND_C_05` (Berlin), `CAND_C_06` (London, ON), `CAND_C_07` (Viborg), `CAND_C_08` (Waterford rectangular box), `CAND_C_09` (Baku 01), `CORR_C_01` (sanitary sewer), `CORR_C_02` (storm drain grate), `CORR_C_03` (telecommunications chamber), `CORR_C_04` (water valve box), `CORR_C_05` (linear trench grate).
  - Machine HOLD (2): `CAND_C_03` (cropped corner), `CAND_C_10` (secondary Baku).
- **Reviewer Task:**  
  Select the strongest 10 candidates based on semantic correctness, visibility, and geometric balance between circular covers and rectangular/square grates.

---

## 3. HUMAN REVIEW REGISTER SCHEMA & STATUS

The initial review register is populated in:  
[`human_review_register.csv`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/human_review_register.csv)  
and [`human_review_decisions.json`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/human_review_decisions.json)

### Initial Register Status:
- **Total Candidates Staged for Review:** 32
- **Human Approved:** 0
- **Human Rejected:** 0
- **Requires Replacement:** 0
- **Needs Second Review:** 0
- **Pending Review:** 32 (100%)

---

## 4. REVIEW WORKSPACE ARTIFACTS

All artifacts are isolated in:  
[`reports/EXP07_design_review/EXP07_Human_Review/`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/)

| Artifact | File Name | Description |
|---|---|---|
| **Interactive Dashboard** | [`review_dashboard.html`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/review_dashboard.html) | Local interactive dashboard with image view, criteria, and decision form |
| **Review Register** | [`human_review_register.csv`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/human_review_register.csv) | Machine-readable register tracking all human decisions |
| **Decisions Database** | [`human_review_decisions.json`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/human_review_decisions.json) | JSON database tracking candidate metadata and decision history |
| **Reviewer Instructions** | [`reviewer_instructions.md`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/reviewer_instructions.md) | Operational guidelines and criteria checklist for the reviewer |
| **Session Log** | [`review_session_log.md`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/review_session_log.md) | Pre-flight verification log and session audit trail |
| **Category A Dossiers** | [`category_A_review/`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/category_A_review/) | 10 individual candidate review dossiers + Category Overview |
| **Category B Dossiers** | [`category_B_review/`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/category_B_review/) | 9 individual candidate review dossiers + Category Overview |
| **Category C Dossiers** | [`category_C_review/`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/category_C_review/) | 13 individual candidate review dossiers + Category Overview |
| **Summary Report** | [`EXP07_human_review_summary.md`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/EXP07_human_review_summary.md) | This consolidated summary document |
| **Checksum Manifest** | [`review_checksums.sha256`](file:///C:/CivicFix_AI/reports/EXP07_design_review/EXP07_Human_Review/review_checksums.sha256) | Authoritative SHA-256 hashes of all review files |

---

## 5. FINAL STATUS & NEXT ACTION

```
================================================================================
FINAL STATUS:
HUMAN REVIEW WORKFLOW READY — AWAITING PROJECT OWNER REVIEW
================================================================================
```

**STOP CONDITION:**  
The workflow has been fully constructed and verified. No automatic approvals have been applied. Standing by for the Project Owner to access `review_dashboard.html`, complete the review, and provide authorization for Phase 3 annotation.
"""
(review_dir / "EXP07_human_review_summary.md").write_text(summary_md, encoding='utf-8')

# 4. Generate review_checksums.sha256
files_to_hash = [
    "review_dashboard.html",
    "human_review_register.csv",
    "human_review_decisions.json",
    "reviewer_instructions.md",
    "review_session_log.md",
    "EXP07_human_review_summary.md",
    "category_A_review/README.md",
    "category_B_review/README.md",
    "category_C_review/README.md"
]

# Add all dossier files
for p in sorted(review_dir.glob("category_*/*.md")):
    rel_p = p.relative_to(review_dir).as_posix()
    if rel_p not in files_to_hash:
        files_to_hash.append(rel_p)

chk_lines = []
for rel in files_to_hash:
    fp = review_dir / rel
    sha = compute_sha256(fp)
    chk_lines.append(f"{sha}  {rel}")

chk_path = review_dir / "review_checksums.sha256"
chk_path.write_text("\n".join(chk_lines) + "\n", encoding='utf-8')
print(f"Wrote checksums for {len(chk_lines)} files to {chk_path}.")

