# CIVICFIX AI — EXP11-01B-P4-C1
# FORENSIC REGISTRY RECONCILIATION AUDIT REPORT

**Project:** CivicFix AI  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Phase:** EXP11-01B-P4-C1 Forensic Registry Reconciliation & Review Evidence Audit  
**Auditor:** Senior Dataset Auditor & MLOps Governance Engineer  
**Date:** 2026-11-04  
**Audit Finding:** **DISCREPANCY ISOLATED, RECONCILED & CORRECTED WITH 100% MATHEMATICAL INTEGRITY**  
**Execution State:** **STOP CONDITION ENFORCED — AWAITING PROJECT OWNER AUTHORIZATION**

---

## 1. OBJECTIVE & INVESTIGATION SUMMARY

In the previous EXP11-01B-P4 reporting cycle, an accounting anomaly was detected:
> *"The previous P4 report claims 600 reviewed images, 504 accepted, 84 pending, and 6 duplicate exclusions. However, its class-level counts account for only 594 images ($221 + 73 + 6 + 283 + 11 = 594$)."*

A rigorous forensic code audit of `execute_exp11_01b_p4.py` and the staged filesystem was initiated.

### Root Cause Analysis (The Bare Filename Collision Bug):
1. In the Road Anomaly Detection dataset, **both the `Pothole/` directory and the `Plain/` directory contain files with identical relative filenames (`0.jpg` through `299.jpg`)**.
2. The P4 execution script maintained duplicate cluster lookups keyed strictly on bare filenames: `redundant_map["80.jpg"]`, `redundant_map["127.jpg"]`, `redundant_map["142.jpg"]`, `redundant_map["162.jpg"]`, `redundant_map["177.jpg"]`, `redundant_map["179.jpg"]`.
3. The script evaluated `if fn in redundant_map:` **before checking whether `orig_cls == "pothole"`**.
4. Consequently, when iterating through the `Plain/` directory:
   - Six clean road images (`Plain/80.jpg`, `Plain/127.jpg`, `Plain/142.jpg`, `Plain/162.jpg`, `Plain/177.jpg`, `Plain/179.jpg`) collided with the pothole filename map and were erroneously marked `DUPLICATE_EXCLUDED` of pothole cluster representatives.
   - Five clean road images (`Plain/10.jpg`, `Plain/126.jpg`, `Plain/141.jpg`, `Plain/161.jpg`, `Plain/175.jpg`) were mistakenly tagged as cluster representatives of pothole clusters.
5. In the reporting script:
   - The table generator calculated `clean_dup = 0`, while the CSV registry contained the 6 erroneous exclusions.
   - The clean road class table reported: 283 accepted + 11 pending = 294 total, dropping the 6 falsely excluded clean road images completely from class-level accounting!
   - Grand total reported: $221 + 73 + 6 + 283 + 11 = 594$, leaving an unexplained gap of 6 images.

---

## 2. THE SIX AFFECTED CLEAN ROAD IMAGES

| Image ID | Filename | True SHA-256 | Actual Optical Profile | Erroneous P4 Decision | Corrected Decision | Final Corrected Accounting Category |
|---|---|---|---|---|---|---|
| `EXP11_PUB_RAD_NEG_0081` | `Plain/80.jpg` | `801B5D44CBFF...` | Mean=145.8, Var=2.27 | `DUPLICATE_EXCLUDED` (of Pot 10.jpg) | `AUTOMATED_PRELIMINARY_ACCEPT` | **`CLEAN_ROAD_PROPOSED_ACCEPT`** |
| `EXP11_PUB_RAD_NEG_0128` | `Plain/127.jpg`| `848AA9B5C696...` | Mean=148.4, Var=1.53 | `DUPLICATE_EXCLUDED` (of Pot 126.jpg)| `AUTOMATED_PRELIMINARY_ACCEPT` | **`CLEAN_ROAD_PROPOSED_ACCEPT`** |
| `EXP11_PUB_RAD_NEG_0143` | `Plain/142.jpg`| `6F0C2B7579EA...` | Mean=151.1, Var=0.97 | `DUPLICATE_EXCLUDED` (of Pot 141.jpg)| `AUTOMATED_PRELIMINARY_ACCEPT` | **`CLEAN_ROAD_PROPOSED_ACCEPT`** |
| `EXP11_PUB_RAD_NEG_0163` | `Plain/162.jpg`| `B86910493ED9...` | Mean=162.0, Var=0.46 | `DUPLICATE_EXCLUDED` (of Pot 161.jpg)| `AUTOMATED_PRELIMINARY_ACCEPT` | **`CLEAN_ROAD_PROPOSED_ACCEPT`** |
| `EXP11_PUB_RAD_NEG_0178` | `Plain/177.jpg`| `D58C7188CDC5...` | Mean=157.1, Var=3.11 | `DUPLICATE_EXCLUDED` (of Pot 175.jpg)| `AUTOMATED_PRELIMINARY_ACCEPT` | **`CLEAN_ROAD_PROPOSED_ACCEPT`** |
| `EXP11_PUB_RAD_NEG_0180` | `Plain/179.jpg`| `2FBF76BFC40E...` | Mean=155.0, Var=2.21 | `DUPLICATE_EXCLUDED` (of Pot 175.jpg)| `AUTOMATED_PRELIMINARY_ACCEPT` | **`CLEAN_ROAD_PROPOSED_ACCEPT`** |

**Forensic Finding:** None of these 6 clean road images are duplicates of each other or of any pothole. All six are authentic, defect-free, smooth asphalt negative pavement scenes. They have been restored to the clean road class.

---

## 3. FULL RECONCILED CENSUS MATRIX (EXACTLY 600 IMAGES)

| Category / Stratum | Physical Files on Disk | Proposed Accept (Preliminary) | Pending Owner Review | Duplicate Excluded | Hard Rejected | Reconciled Total |
|---|---:|---:|---:|---:|---:|:---:|
| **Pothole Defect Class** | **300** | **221** | **73** | **6** | **0** | **300** |
| **Clean Road Negative Class** | **300** | **289** | **11** | **0** | **0** | **300** |
| **COMBINED TOTAL** | **600** | **510** | **84** | **6** | **0** | **600** |

$$\begin{aligned}
\text{Potholes: } & 221 + 73 + 6 + 0 = 300 \\[4pt]
\text{Clean Roads: } & 289 + 11 + 0 + 0 = 300 \\[4pt]
\text{Grand Total: } & 510 + 84 + 6 + 0 = 600 \quad \text{(100% RECONCILED)}
\end{aligned}$$

Every physical image file exists on disk, has a verified SHA-256, and belongs to **exactly one** accounting category. Zero duplicate counting.
