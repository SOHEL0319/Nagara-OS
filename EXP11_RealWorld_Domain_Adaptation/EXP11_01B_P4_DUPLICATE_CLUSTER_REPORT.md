# CIVICFIX AI — EXP11-01B-P4
# DUPLICATE CLUSTER FORENSIC REVIEW & REDUCTION REPORT

**Project:** CivicFix AI  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Phase:** EXP11-01B-P4 Duplicate Cluster Review  
**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Auditor  
**Date:** 2026-11-04  
**Audit Scope:** Verification and Resolution of All 6 P3 Duplicate Clusters  
**Status:** **100% RESOLVED — 6 REDUNDANT IMAGES MARKED DUPLICATE_EXCLUDED**

---

## 1. DUPLICATE CLUSTER RESOLUTION MATRIX

| Cluster ID | Candidate Pair / Group | Type | Visual / Cryptographic Evidence | Primary Representative Selected | Excluded Redundant Candidates | Status |
|---|---|---|---|---|---|:---:|
| **DUP_CLUSTER_01** | `10.jpg` & `80.jpg` | Exact SHA-256 | Identical SHA (`98985532C188...`), identical bytes (1,940,830 B) | **`10.jpg`** (`EXP11_PUB_RAD_POT_0011`) | **`80.jpg`** (`EXP11_PUB_RAD_POT_0081`) | **RESOLVED** |
| **DUP_CLUSTER_02** | `126.jpg` & `127.jpg` | Exact SHA-256 | Identical SHA (`D641F8DCDA06...`), identical bytes (2,143,815 B) | **`126.jpg`** (`EXP11_PUB_RAD_POT_0127`) | **`127.jpg`** (`EXP11_PUB_RAD_POT_0128`) | **RESOLVED** |
| **DUP_CLUSTER_03** | `141.jpg` & `142.jpg` | Exact SHA-256 | Identical SHA (`945EFE97A4C3...`), identical bytes (3,187,249 B) | **`141.jpg`** (`EXP11_PUB_RAD_POT_0142`) | **`142.jpg`** (`EXP11_PUB_RAD_POT_0143`) | **RESOLVED** |
| **DUP_CLUSTER_04** | `161.jpg` & `162.jpg` | Exact SHA-256 | Identical SHA (`D7497C3064BD...`), identical bytes (1,741,779 B) | **`161.jpg`** (`EXP11_PUB_RAD_POT_0162`) | **`162.jpg`** (`EXP11_PUB_RAD_POT_0163`) | **RESOLVED** |
| **DUP_CLUSTER_05_06** | `175.jpg`, `177.jpg`, `179.jpg` | Exact SHA & Burst Component | `177.jpg` has identical SHA to `175.jpg` (`2C7E938FD3F5...`); `179.jpg` is sequential frame of same pothole | **`175.jpg`** (`EXP11_PUB_RAD_POT_0176`) | **`177.jpg`** (`..._0178`)<br>**`179.jpg`** (`..._0180`) | **RESOLVED** |

---

## 2. CONNECTED COMPONENT FORENSIC ANALYSIS

In Phase P3, `177.jpg` and `175.jpg` were flagged as Cluster 5, while `179.jpg` and `177.jpg` were flagged as Cluster 6.
- **Forensic Graph:**
  `175.jpg` ==[100% SHA-256 Match]==> `177.jpg` --[Burst Frame (d=7)]--> `179.jpg`
- **Resolution:** By transitivity, `175.jpg`, `177.jpg`, and `179.jpg` form a single connected component representing the same physical defect instance.
- **Representative Selection:** `175.jpg` (`EXP11_PUB_RAD_POT_0176`) is retained as the authoritative canonical instance.
- **Exclusions:** Both `177.jpg` and `179.jpg` are designated **`DUPLICATE_EXCLUDED`**, completely eliminating duplicate overfitting while preserving all original image files intact in staging.

---

## 3. ADDITIONAL NEAR-DUPLICATE AUDIT FINDING

- **Candidate Pair:** `Pothole/277.jpg` (`EXP11_PUB_RAD_POT_0278`) and `Pothole/286.jpg` (`EXP11_PUB_RAD_POT_0287`).
- **Hashes:** Different SHA-256, but perceptual difference hash distance is **$d=0$** and aHash distance is **$d=0$**.
- **Review Decision:** `277.jpg` is retained; `286.jpg` is routed to **`REVIEW`** in `DUP_CLUSTER_07_NEAR` awaiting formal owner sign-off.
