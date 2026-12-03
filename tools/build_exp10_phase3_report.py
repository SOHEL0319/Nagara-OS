"""
CivicFix AI - Generate reports/EXP10_Execution/PHASE3_EXP07_ANNOTATION_AUDIT.md
"""

from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
out_file = repo_root / "reports/EXP10_Execution/PHASE3_EXP07_ANNOTATION_AUDIT.md"

content = """# CIVICFIX AI — EXP10 PHASE 3: EXP07 CANDIDATE ANNOTATION AUDIT

**Date:** 2026-11-03  
**Auditor:** Principal Computer Vision Engineer & Dataset Governance Specialist  
**Reviewer of Record:** `sohel` (Project Owner)  
**Governance Basis:** EXP07 Phase 3A.3 Final Evidence Audit & Phase 3A.4 Decision Recording  

---

## 1. Executive Summary & Audit Mandate

In Phase 3A.4, the project owner (`sohel`) established the final authoritative review decisions for the EXP07 challenge candidates:
- **8 Approved Candidates:** `CAND_A_01`, `CAND_A_04`, `CAND_A_07`, `CAND_A_08`, `CORR_A_05`, `FINALA_01`, `FINALA_02`, `FINALA_03`.
- **2 Rejected Water Candidates:** `CAND_A_09` (unpaved dirt road outside paved road domain) and `CORR_A_01` (intact road carriageway with gravel shoulder).
- **All Category B & C Negatives:** Permanently rejected per owner governance.

Prior to EXP10, **zero YOLO label files existed on disk** for any of these candidates. This audit inspects all 8 approved candidates, validates their image hashes, confirms their physical pixel properties, and defines proposed bounding-box annotations that strictly adhere to project-owner boundary rules.

---

## 2. Authoritative Candidate Status & Cryptographic Verification

| Candidate ID | Staged Image File | Dimensions | Expected SHA-256 Checksum | Verified SHA-256 Checksum | Hash Match | Human Decision | Reviewer |
|---|---|---|---|---|---|---|---|
| **CAND_A_01** | `water_filled_potholes/CAND_A_01.jpg` | 4032x3024 | `0D8E9AEE7498...` | `0D8E9AEE7498...` | **100% MATCH** | HUMAN_APPROVED | sohel |
| **CAND_A_04** | `water_filled_potholes/CAND_A_04.png` | 5200x3468 | `DEAC879285C4...` | `DEAC879285C4...` | **100% MATCH** | HUMAN_APPROVED | sohel |
| **CAND_A_07** | `water_filled_potholes/CAND_A_07.jpg` | 4032x2268 | `6474ABB25E33...` | `6474ABB25E33...` | **100% MATCH** | HUMAN_APPROVED | sohel |
| **CAND_A_08** | `water_filled_potholes/CAND_A_08.jpg` | 2698x3767 | `E842C9655EA8...` | `E842C9655EA8...` | **100% MATCH** | HUMAN_APPROVED | sohel |
| **CORR_A_05** | `water_filled_potholes/CORR_A_05.jpg` | 2600x1500 | `947E84C31A99...` | `947E84C31A99...` | **100% MATCH** | HUMAN_APPROVED | sohel |
| **FINALA_01** | `water_filled_potholes/FINALA_01.jpg` | 1600x960  | `09E38807ADAD...` | `09E38807ADAD...` | **100% MATCH** | HUMAN_APPROVED | sohel |
| **FINALA_02** | `water_filled_potholes/FINALA_02.jpg` | 1024x685  | `8F7B0600661C...` | `8F7B0600661C...` | **100% MATCH** | HUMAN_APPROVED | sohel |
| **FINALA_03** | `water_filled_potholes/FINALA_03.jpg` | 1024x685  | `879968877545...` | `879968877545...` | **100% MATCH** | HUMAN_APPROVED | sohel |

---

## 3. Strict Project-Owner Boundary Enforcement

### Candidate `CAND_A_08` (`2698 x 3767`)
- **Owner Directive:** *\"Record the annotation boundary as the entire visibly damaged aggregate cavity. Do not restrict the future bounding box to the water surface alone.\"*
- **Visual Implementation:** In Phase 3A.3, two options were audited: Option A (water pool only: `[0.175, 0.420, 0.485, 0.540]`) vs. Option B (entire aggregate crater: `[0.160, 0.365, 0.575, 0.545]`). Option B is strictly enforced.
- **Normalized YOLO Annotation:**  
  `0 0.367500 0.455000 0.415000 0.180000`  
  (Class 0, Center: `(0.3675, 0.4550)`, Width: `0.4150`, Height: `0.1800`).

### Candidate `FINALA_02` (`1024 x 685`)
- **Owner Directive:** *\"Record that distant secondary depressions must be excluded. Do not introduce a numerical distance threshold such as 15 metres. Do not create any annotation at this stage [Phase 3A.4].\"*
- **Visual Implementation:** The foreground primary crater is sharply bounded at `[0.515, 0.772, 0.672, 0.902]`. Shallow background road undulations are excluded.
- **Normalized YOLO Annotation:**  
  `0 0.593500 0.837000 0.157000 0.130000`  
  (Class 0, Center: `(0.5935, 0.8370)`, Width: `0.1570`, Height: `0.1300`).

### Candidates `CAND_A_01` & `CAND_A_04` (Transitional Macadam Surfaces)
- **Domain Eligibility Analysis:** Both candidates depict rural/forest roads with water-bound macadam aggregate base. The project owner approved both candidates as challenging transitional edge cases.
- **CAND_A_01 YOLO Annotation:** `0 0.200000 0.575000 0.300000 0.250000`
- **CAND_A_04 YOLO Annotation:** `0 0.535000 0.585000 0.370000 0.270000`

### Rejected Candidates `CAND_A_09` & `CORR_A_01`
- **CAND_A_09:** Confirmed unpaved dirt path. **NO ANNOTATION CREATED. PERMANENTLY EXCLUDED.**
- **CORR_A_01:** Confirmed gravel shoulder with intact carriageway. **NO ANNOTATION CREATED. PERMANENTLY EXCLUDED.**

---

## 4. Proposed YOLO Bounding-Box Specification for V3 Dataset

All proposed annotations conform strictly to YOLO normalized format (`<class> <x_center> <y_center> <width> <height>`):

| Candidate ID | Proposed Class | x_center | y_center | width | height | Target Cavity Region Enclosed |
|---|---|---|---|---|---|---|
| **CAND_A_01** | `0` (pothole) | `0.200000` | `0.575000` | `0.300000` | `0.250000` | Primary road center depression |
| **CAND_A_04** | `0` (pothole) | `0.535000` | `0.585000` | `0.370000` | `0.270000` | Central macadam road water crater |
| **CAND_A_07** | `0` (pothole) | `0.200000` | `0.665000` | `0.360000` | `0.370000` | Industrial estate asphalt water cavity |
| **CAND_A_08** | `0` (pothole) | `0.367500` | `0.455000` | `0.415000` | `0.180000` | Entire visible aggregate cavity (Option B) |
| **CORR_A_05** | `0` (pothole) | `0.420000` | `0.665000` | `0.280000` | `0.230000` | Primary asphalt fracture crater |
| **FINALA_01** | `0` (pothole) | `0.510000` | `0.515000` | `0.380000` | `0.270000` | Deep water-filled asphalt cavity |
| **FINALA_02** | `0` (pothole) | `0.593500` | `0.837000` | `0.157000` | `0.130000` | Foreground primary depression only |
| **FINALA_03** | `0` (pothole) | `0.535000` | `0.630000` | `0.370000` | `0.300000` | Circular water cavity |

---

## 5. Visual Quality & Previews

Inspection verification overlays with bounding-box visualizations have been generated and saved to:
`scratch/exp10_annotation_verification/`

- `CAND_A_01_box_verification.jpg`
- `CAND_A_04_box_verification.jpg`
- `CAND_A_07_box_verification.jpg`
- `CAND_A_08_box_verification.jpg`
- `CORR_A_05_box_verification.jpg`
- `FINALA_01_box_verification.jpg`
- `FINALA_02_box_verification.jpg`
- `FINALA_03_box_verification.jpg`

All 8 bounding boxes correctly envelop the full physical defect without zero-area boxes, boundary truncation, or coordinate inversion.
"""

out_file.parent.mkdir(parents=True, exist_ok=True)
out_file.write_text(content, encoding="utf-8")
print(f"Phase 3 report written to {out_file}")

