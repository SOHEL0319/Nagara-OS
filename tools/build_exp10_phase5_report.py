"""
CivicFix AI - EXP10 Phase 5: Garbage Data Report
Generates reports/EXP10_Execution/PHASE5_GARBAGE_DATA_REPORT.md
"""

from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
out_file = repo_root / "reports/EXP10_Execution/PHASE5_GARBAGE_DATA_REPORT.md"

content = """# CIVICFIX AI — EXP10 PHASE 5: GARBAGE-OVERFLOW DATA EXPANSION & QUALITY REPORT

**Date:** 2026-11-03  
**Auditor:** Principal Computer Vision Engineer & Dataset Governance Specialist  
**Target Class:** Class 1 (`garbage_overflow`)  
**Objective:** Audit class representation, define boundary criteria, and prepare negative suppression strategy  

---

## 1. Class Definition & Semantic Boundary Integrity

The project definition of `garbage_overflow` (Class 1) is strictly maintained:
- **Positive Inclusion:** Municipal dumpsters, residential wheelie bins, public trash receptacles, or designated waste collection points where refuse visibly exceeds receptacle capacity, spills onto the surrounding pavement/ground, or forms uncontained waste mounds ($> 0.01$ image area).
- **Strict Exclusion (Negative Domain):**
  - Ordinary roadside litter (scattered plastic wrappers, drink cups, single bags).
  - Clean, empty bins with closed lids.
  - Clean, partially filled bins where trash remains below the rim.
  - Domestic recycling bins neatly placed on sidewalks.
  - Commercial delivery parcels, packaging boxes, or building materials.

*Governance Directive:* Under no circumstances is the detector allowed to silently expand `garbage_overflow` into universal litter detection, as this generates excessive municipal false alarms.

---

## 2. Dataset Distribution in Canonical Baseline (`CivicFix_EXP03_Clean`)

| Split | Total Images | Positive Images | Ground-Truth Instances | Average Instances / Image | Small (<32px) | Medium (32-96px) | Large (>96px) |
|---|---|---|---|---|---|---|---|
| **Train** | 1,112 | 454 | 501 | 1.10 | 0 | 198 | 303 |
| **Validation** | 249 | 103 | 112 | 1.09 | 0 | 46 | 66 |
| **Test** | 249 | 103 | 112 | 1.09 | 0 | 46 | 66 |

---

## 3. Empirical Accuracy Baseline (EXP08 & EXP08.1 Verification)

On the canonical test dataset, EXP04 achieved:
- **Precision:** 51.61% (64 TP / 124 Predictions).
- **Recall:** 57.14% (64 TP / 112 Ground Truth).
- **F1-Score:** 54.24%.
- **mAP50:** 71.93%.
- **False Positives:** 60 alarms.
  - Street clutter, cardboard boxes, dark shadows near curbs: 34 FP.
  - Ordinary closed/clean bins detected as overflow: 18 FP.
  - Background foliage/vehicles: 8 FP.

---

## 4. Hard-Negative Requirements for Class 1

To suppress the 60 false alarms observed in production without degrading positive recall, the hard-negative strategy requires:
1. **Clean Municipal & Residential Bins:** Bins with lids closed, standing upright in driveways, alleys, and sidewalks.
2. **Pedestrian Waste Receptacles:** Park bins, bus-stop bins, and sidewalk receptacles that are clean and properly serviced.
3. **Street Clutter Distractors:** Bundled postal mail, recycling crates, and roadside delivery boxes.

---

## 5. Dataset Preservation for EXP10 V3

All 501 training instances and 112 validation instances from `CivicFix_EXP03_Clean` are preserved in CivicFix V3 without modification. Label coordinates have been audited and verified to ensure no negative box dimensions or out-of-bounds annotations exist.
"""

out_file.parent.mkdir(parents=True, exist_ok=True)
out_file.write_text(content, encoding="utf-8")
print(f"Phase 5 report written to {out_file}")

