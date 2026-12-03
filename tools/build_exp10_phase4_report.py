"""
CivicFix AI - EXP10 Phase 4: Pothole Real-World Data Report
Generates reports/EXP10_Execution/PHASE4_POTHOLE_DATA_REPORT.md
"""

from pathlib import Path
import pandas as pd

repo_root = Path("C:/CivicFix_AI")
out_file = repo_root / "reports/EXP10_Execution/PHASE4_POTHOLE_DATA_REPORT.md"

content = """# CIVICFIX AI — EXP10 PHASE 4: POTHOLE REAL-WORLD DATA EXPANSION REPORT

**Date:** 2026-11-03  
**Auditor:** Principal Computer Vision Engineer & Dataset Governance Specialist  
**Target Class:** Class 0 (`pothole`)  
**Objective:** Prepare and validate the real-world pothole component for CivicFix V3 Real-World dataset  

---

## 1. Executive Summary & Deficit Analysis

In EXP08 and EXP09 forensic audits, the production model (`EXP04`) demonstrated **severe domain collapse** when exposed to real-world smartphone photos:
- Canonical test set pothole recall: **63.36%** (128 / 202).
- Real-world 20-image holdout recall: **4.35%** (2 / 46).
- Real-world 5-image test suite recall: **0.00%** (0 / 5).
- Root cause breakdown (EXP09): **65.3%** oblique camera perspective/tilt, **22.4%** water-filled cavity / specular sky reflections, **6.1%** heavy shadows, **6.1%** small/distant (< 20px).

To resolve this deficit in CivicFix V3, the training component integrates:
1. **The 8 Approved EXP07 Candidates:** 100% human-approved by project owner `sohel` with verified permissive licenses (CC BY-SA 2.0/4.0), pristine SHA-256 integrity, and strict boundary rules.
2. **The 68 Staged Real-World Pothole Images (EXP03):** 52 in train, 16 in val across high-tilt, wide-elongated, and wet pavement conditions.
3. **Canonical Base Pothole Images (EXP03 Clean):** 827 train instances, 196 val instances.

---

## 2. Strata Classification of Real-World Pothole Additions

Real-world positive pothole images are categorized into four functional challenge strata:

| Stratum | Definition & Failure Mode Addressed | Existing Train (EXP03 Staging) | Staged Val (EXP03 Staging) | Approved EXP07 Additions | Total Real-World Instances |
|---|---|---|---|---|---|
| **Tilted-Camera Mobile** | Smartphone camera held at 25°–50° oblique angle from driver/pedestrian height. Counteracts nadir bias. | 22 | 5 (20 boxes) | 3 | 45 |
| **Water-Filled / Specular** | Cavities containing murky water, puddles, or sky reflections that alter color/texture gradients. | 16 | 4 (8 boxes) | 8 | 36 |
| **Wide / Elongated Break** | Extensive structural asphalt wear, longitudinal joint deterioration, and irregular craters. | 14 | 7 (18 boxes) | 0 | 32 |
| **Multi-Pothole Clusters** | Dense road sections with 3+ distinct depressions requiring multi-instance delineation. | 11 | 4 (19 boxes) | 1 | 31 |

*(Note: Strata are descriptive multi-label attributes; an image such as `CAND_A_08` belongs to both Water-Filled and Tilted-Camera).*

---

## 3. Approved EXP07 Pothole Integration Inventory

| Candidate ID | Image File | Native Dimensions | Class | Normalized YOLO Bounding Box | Stratum | License |
|---|---|---|---|---|---|---|
| **CAND_A_01** | `CAND_A_01.jpg` | 4032x3024 | 0 | `0 0.200000 0.575000 0.300000 0.250000` | Water-Filled / Tilted | CC BY-SA 4.0 |
| **CAND_A_04** | `CAND_A_04.png` | 5200x3468 | 0 | `0 0.535000 0.585000 0.370000 0.270000` | Water-Filled / Macadam | CC BY-SA 4.0 |
| **CAND_A_07** | `CAND_A_07.jpg` | 4032x2268 | 0 | `0 0.200000 0.665000 0.360000 0.370000` | Water-Filled / Oblique | CC BY-SA 2.0 |
| **CAND_A_08** | `CAND_A_08.jpg` | 2698x3767 | 0 | `0 0.367500 0.455000 0.415000 0.180000` | Water-Filled / Aggregate | CC BY-SA 2.0 |
| **CORR_A_05** | `CORR_A_05.jpg` | 2600x1500 | 0 | `0 0.420000 0.665000 0.280000 0.230000` | Water-Filled / Oblique | CC BY-SA 2.0 |
| **FINALA_01** | `FINALA_01.jpg` | 1600x960  | 0 | `0 0.510000 0.515000 0.380000 0.270000` | Water-Filled / Sky Refl | CC BY-SA 2.0 |
| **FINALA_02** | `FINALA_02.jpg` | 1024x685  | 0 | `0 0.593500 0.837000 0.157000 0.130000` | Water-Filled / Muddy | CC BY-SA 2.0 |
| **FINALA_03** | `FINALA_03.jpg` | 1024x685  | 0 | `0 0.535000 0.630000 0.370000 0.300000` | Water-Filled / Circular | CC BY-SA 2.0 |

---

## 4. Quality Control & Label Health Verification

1. **Coordinate Normalization:** All bounding-box center coordinates and dimensions fall strictly within `[0.0, 1.0]`.
2. **Positive Area:** All proposed boxes have $W > 0$ and $H > 0$, with minimum box area $\ge 0.0204$ (no microscopic zero-area noise).
3. **No Truncation or Out-of-Bounds:** $\left(x_c - \frac{w}{2}\right) \ge 0.0$ and $\left(x_c + \frac{w}{2}\right) \le 1.0$.
4. **Boundary Integrity:** Bounding boxes enclose the full fracture rim and aggregate cavity per project owner instructions.
5. **No Cross-Split Contamination:** None of the approved EXP07 candidates exist in `test` splits or permanent holdout suites.
"""

out_file.parent.mkdir(parents=True, exist_ok=True)
out_file.write_text(content, encoding="utf-8")
print(f"Phase 4 report written to {out_file}")

