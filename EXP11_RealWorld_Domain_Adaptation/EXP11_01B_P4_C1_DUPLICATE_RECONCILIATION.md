# CIVICFIX AI — EXP11-01B-P4-C1
# DUPLICATE CLUSTER RECONCILIATION & CONNECTED COMPONENT AUDIT

**Project:** CivicFix AI  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Phase:** EXP11-01B-P4-C1 Duplicate Reconciliation  
**Auditor:** Senior Dataset Auditor & MLOps Governance Engineer  
**Date:** 2026-11-04  
**Audit Finding:** **ALL DUPLICATE CLUSTERS RE-VERIFIED; SCOPE STRICTLY CONFINED TO POTHOLE DEFECTS**

---

## 1. DUPLICATE CLUSTER VERIFICATION SUMMARY

Every duplicate cluster has been re-examined using cryptographic SHA-256 hashing and perceptual 64-bit dHash Hamming distance:

| Cluster ID | Class | Image Pair / Group | SHA-256 Status | dHash Distance | Authoritative Action | Selected Representative | Excluded Frame |
|---|---|---|---|:---:|---|---|---|
| **DUP_CLUSTER_01** | Pothole | `10.jpg` & `80.jpg` | 100% Match (`98985532...`) | $d=0$ | Exclude Redundant | `10.jpg` (`...POT_0011`) | `80.jpg` (`...POT_0081`) |
| **DUP_CLUSTER_02** | Pothole | `126.jpg` & `127.jpg` | 100% Match (`D641F8DC...`) | $d=0$ | Exclude Redundant | `126.jpg` (`...POT_0127`) | `127.jpg` (`...POT_0128`) |
| **DUP_CLUSTER_03** | Pothole | `141.jpg` & `142.jpg` | 100% Match (`945EFE97...`) | $d=0$ | Exclude Redundant | `141.jpg` (`...POT_0142`) | `142.jpg` (`...POT_0143`) |
| **DUP_CLUSTER_04** | Pothole | `161.jpg` & `162.jpg` | 100% Match (`D7497C30...`) | $d=0$ | Exclude Redundant | `161.jpg` (`...POT_0162`) | `162.jpg` (`...POT_0163`) |
| **DUP_CLUSTER_05_06** | Pothole | `175.jpg`, `177.jpg`, `179.jpg` | `175` == `177` (`2C7E938F...`); `179` distinct SHA (`B43ABF3B...`) | $d=0$ (175/177)<br>$d=37$ (175/179) | Connected Burst Component | `175.jpg` (`...POT_0176`) | `177.jpg` (`...POT_0178`)<br>`179.jpg` (`...POT_0180`) |
| **DUP_CLUSTER_07_NEAR** | Pothole | `277.jpg` & `286.jpg` | Distinct SHA (`FA710A...` vs `6A7BE2...`) | $d=0$ (dHash match) | Flagged for Owner Decision | `277.jpg` (`...POT_0278`) | None (`286.jpg` is `REVIEW`) |

---

## 2. ACCOUNTING EXPLANATION FOR `286.jpg`

- **Candidate:** `Pothole/286.jpg` (`EXP11_PUB_RAD_POT_0287`).
- **Forensic Status:** It shares a dHash of `2C3883C180B0191A` with `Pothole/277.jpg` ($d=0$), but has distinct cryptographic SHA-256 and byte sizes (705,738 B vs 710,586 B).
- **Accounting Allocation:** In the corrected registry, `286.jpg` is **NOT excluded automatically as a duplicate**. Instead, it is placed in **`POTHOLE_PENDING_OWNER_REVIEW`** with cluster tag `DUP_CLUSTER_07_NEAR`. This ensures that near-duplicates requiring visual judgment are decided by the project owner rather than an automated script.

---

## 3. CONNECTED COMPONENT GRAPH INTEGRITY

```
+---------------------------------------------------------------------------------------------------------+
| CONNECTED COMPONENT DUP_CLUSTER_05_06 RECONCILIATION                                                    |
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|       [ Pothole/175.jpg ]  <==== Exact SHA-256 (100% Match) ====>  [ Pothole/177.jpg ]                  |
|        (REPRESENTATIVE)                                             (EXACT DUPLICATE EXCLUDED)          |
|               |                                                                                         |
|               |                                                                                         |
|       Sequential Burst Shot                                                                             |
|       (Same Pothole Cavity, d_pHash = 7)                                                                |
|               |                                                                                         |
|               v                                                                                         |
|       [ Pothole/179.jpg ]                                                                               |
|        (BURST REDUNDANCY EXCLUDED)                                                                      |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
```

Every duplicate-excluded image has exactly one retained canonical representative (`10.jpg`, `126.jpg`, `141.jpg`, `161.jpg`, `175.jpg`). All 5 representatives remain in `POTHOLE_PROPOSED_ACCEPT`.
