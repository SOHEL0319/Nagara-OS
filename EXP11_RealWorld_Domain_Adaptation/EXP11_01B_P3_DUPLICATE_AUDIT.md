# CIVICFIX AI — EXP11-01B-P3
# BASELINE & INTRA-DATASET DUPLICATE FORENSIC AUDIT

**Project:** CivicFix AI  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Phase:** EXP11-01B-P3 Baseline & Intra-Dataset Duplicate Audit  
**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Auditor  
**Date:** 2026-11-04  
**Audit Verdict:** **ZERO BASELINE CONTAMINATION — 6 INTRA-DATASET BURST PAIRS IDENTIFIED**

---

## 1. BASELINE CROSS-DATASET DUPLICATE SCREENING

### 1.1 Baseline Image Indexing
To prevent dataset leakage and contamination, an exhaustive cryptographic and perceptual index was constructed across all historical and existing CivicFix repositories:

| Dataset Directory | Role | Indexed Image Count |
|---|---|---:|
| `dataset/CivicFix_V1/train/images` | Historical Train | 1,178 |
| `dataset/CivicFix_V1/val/images` | Historical Val | 295 |
| `dataset/CivicFix_V1/test/images` | Canonical Test | 294 |
| `dataset/CivicFix_V2/test/images` | Permanent Holdout | 294 |
| `dataset/CivicFix_EXP03_Clean/train/images` | Hard-Negative Clean Train | 480 |
| `dataset/CivicFix_EXP03_Clean/val/images` | Hard-Negative Clean Val | 120 |
| `dataset/CivicFix_EXP07_Challenge_Staging_Phase2*` | Human Review Staging | 179 |
| `dataset/real_world_val_5img/val/images` | Real-World Benchmark | 5 |
| `dataset/EXP03_RealWorld_Staging/val/images` | Real-World Suite | 20 |
| `dataset/RealWorld_Dev02/images` | Dev02 Suite | 124 |
| `EXP11.../acquisition/accepted/pothole_candidates` | EXP11-01 Accepted Candidates | 2 |
| **TOTAL INDEXED ASSETS** | — | **2,991 images (1,706 unique SHA-256 hashes)** |

*(Strict Note: The external 100-image holdout was NOT included, uninspected, and remains cryptographically sealed).*

### 1.2 Baseline Screening Results
All 600 extracted candidate images were compared against the baseline index:

| Screening Type | Comparison Metric | Matched Baseline Count | Status |
|---|---|:---:|:---:|
| **Exact Cryptographic Duplicates** | Exact 64-char SHA-256 hash match | **0** | **100% NOVEL** |
| **Exact Perceptual Duplicates** | dHash Hamming distance $d = 0$ | **0** | **100% NOVEL** |
| **Near-Duplicate / Resized Copies** | dHash Hamming distance $1 \le d \le 4$ | **0** | **100% NOVEL** |

**Conclusion:** Zero baseline overlap. The Road Anomaly Detection dataset represents 100% novel road imagery with zero leakage into canonical benchmarks or historical training sets.

---

## 2. INTRA-DATASET REDUNDANCY & BURST CAPTURES

All 600 extracted candidates were cross-compared against each other to identify redundant burst captures, rapid-fire smartphone shots, and near-identical angles.

### 2.1 Intra-Dataset Findings
- Exact SHA-256 duplicates: **0** (All 600 files are unique byte streams).
- Perceptual near-duplicates ($d \le 2$): **6 pairs identified** within the Pothole class:

| Candidate ID | Filename | Matched Prior Candidate | Distance | Probable Cause | Recommended Action |
|---|---|---|:---:|---|---|
| `EXP11_PUB_RAD_POT_0081` | `80.jpg` | `EXP11_PUB_RAD_POT_0011` (`10.jpg`) | $d=0$ | Duplicate capture of same pothole | Flag for review |
| `EXP11_PUB_RAD_POT_0128` | `127.jpg` | `EXP11_PUB_RAD_POT_0127` (`126.jpg`) | $d=0$ | Rapid burst capture from same angle | Flag for review |
| `EXP11_PUB_RAD_POT_0143` | `142.jpg` | `EXP11_PUB_RAD_POT_0142` (`141.jpg`) | $d=0$ | Rapid burst capture from same angle | Flag for review |
| `EXP11_PUB_RAD_POT_0163` | `162.jpg` | `EXP11_PUB_RAD_POT_0162` (`161.jpg`) | $d=0$ | Rapid burst capture from same angle | Flag for review |
| `EXP11_PUB_RAD_POT_0178` | `177.jpg` | `EXP11_PUB_RAD_POT_0176` (`175.jpg`) | $d=0$ | Rapid burst capture from same angle | Flag for review |
| `EXP11_PUB_RAD_POT_0180` | `179.jpg` | `EXP11_PUB_RAD_POT_0178` (`177.jpg`) | $d=1$ | Sequential frame of same pothole sequence | Flag for review |

### 2.2 Governance Recommendation
During downstream training dataset construction, only one representative image from each burst cluster should be admitted to prevent overfitting to specific pothole instances.
