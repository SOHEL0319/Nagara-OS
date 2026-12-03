# CIVICFIX AI — EXP11-01: DUPLICATE & PERCEPTUAL AUDIT REPORT

**Date:** 2026-11-03  
**Auditor:** Dataset Deduplication Specialist  

---

## 1. Exact Duplicate Collisions (SHA-256)

- **Total Duplicate Collisions Identified:** 113
- **Collision Types:**
  - Baseline Dataset Collisions: 83
  - Intra-Batch Duplicates: 30

## 2. Collision Sample Log

| Image ID | Original Filename | SHA-256 Checksum | Collision Type | Matched Target |
|---|---|---|---|---|
| `EXP11_IMG_0025` | `CAND_A_01.jpg` | `0D8E9AEE74982891...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_01.jpg` |
| `EXP11_IMG_0026` | `CAND_A_02.jpg` | `9F11219E6DF0D952...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_02.jpg` |
| `EXP11_IMG_0027` | `CAND_A_03.jpg` | `479C649ACF3A465C...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_03.jpg` |
| `EXP11_IMG_0028` | `CAND_A_04.png` | `DEAC879285C4F4C9...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_04.png` |
| `EXP11_IMG_0029` | `CAND_A_05.png` | `8801435BAA3D817C...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_05.png` |
| `EXP11_IMG_0030` | `CAND_A_06.png` | `42EAEB9AC10AA08A...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_06.png` |
| `EXP11_IMG_0031` | `CAND_A_07.jpg` | `6474ABB25E332F16...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_07.jpg` |
| `EXP11_IMG_0032` | `CAND_A_08.jpg` | `E842C9655EA87128...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_08.jpg` |
| `EXP11_IMG_0034` | `CAND_A_10.jpg` | `35E7A7CFE72DE38E...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/water_filled_potholes/CAND_A_10.jpg` |
| `EXP11_IMG_0056` | `CORR_A_02.jpg` | `726490A6856176D7...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/water_filled_potholes/CORR_A_02.jpg` |
| `EXP11_IMG_0057` | `CORR_A_03.jpg` | `CBC3D4E20A0E3E6F...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/water_filled_potholes/CORR_A_03.jpg` |
| `EXP11_IMG_0058` | `CORR_A_04.jpg` | `48269B1C96911D1E...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/water_filled_potholes/CORR_A_04.jpg` |
| `EXP11_IMG_0059` | `CORR_A_05.jpg` | `947E84C31A9907B0...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/water_filled_potholes/CORR_A_05.jpg` |
| `EXP11_IMG_0085` | `FINALA_01.jpg` | `09E38807ADADBB27...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/water_filled_potholes/FINALA_01.jpg` |
| `EXP11_IMG_0086` | `FINALA_02.jpg` | `8F7B0600661C1438...` | BASELINE_COLLISION | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_FinalA/water_filled_potholes/FINALA_02.jpg` |

---

## 3. Deduplication Policy
All exact SHA-256 duplicates are rejected from the candidate pool and quarantined in `acquisition/rejected/duplicates/` to prevent data leakage and benchmark inflation.
