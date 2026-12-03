# CIVICFIX AI — EXP11-01B-P4-C2
## DUPLICATE DETECTION CONFLICT RESOLUTION & HASH AUDIT

**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Governance Auditor  
**Date:** 2026-11-04  
**Scope:** Forensic Resolution of Hash Metric Inconsistencies for `175.jpg`, `177.jpg`, `179.jpg`, `277.jpg`, and `286.jpg`  

---

### 1. CONFLICT BACKGROUND

In prior reports, conflicting duplicate statements emerged:
1. `EXP11_01B_P3_DUPLICATE_AUDIT.md` reported `175.jpg`, `177.jpg`, and `179.jpg` as a cluster with dHash distance d=1.
2. The screening manifest (`road_anomaly_screening_manifest.csv`) logged `179.jpg` as `intra_dup=NONE`.
3. P4-C1 classified `179.jpg` as duplicate excluded alongside `177.jpg`.

This audit re-computed all metrics from the raw pixel data using deterministic Python implementations.

---

### 2. FORENSIC MEASUREMENTS TABLE

| Image | Byte Size | SHA-256 Hash | dHash (Hex) | aHash (Hex) | pHash (Hex) |
| :--- | :---: | :--- | :--- | :--- | :--- |
| `175.jpg` | 1,407,201 B | `2C7E938FD3F5AEA76EB28E4AD3BB1757BB1AA8262B19105DA84814CC779F7CAC` | `E096090B1B03273F` | `7EFFFFE088C081DF` | `C080800000000000` |
| `177.jpg` | 1,407,201 B | `2C7E938FD3F5AEA76EB28E4AD3BB1757BB1AA8262B19105DA84814CC779F7CAC` | `E096090B1B03273F` | `7EFFFFE088C081DF` | `C080800000000000` |
| `179.jpg` | 2,159,380 B | `B43ABF3B4D50F3649B38A4F2D18056A73EDDC792FE6B5954B42420162DB08D11` | `183CF637AFC3D398` | `FEFF0303010008EC` | `8090D0C080000000` |
| `277.jpg` | 710,586 B | `FA710A460C796AE624DAB81E61A4DA3E1DC463A1B0D9F7051886F7E650EDCF8B` | `2C3883C180B0191A` | `001CFFF0F81C8DFF` | `D000301040228080` |
| `286.jpg` | 705,738 B | `6A7BE23ED3A66025761F2E2030A2C314D86F6EB8BD48485677D228FC2D5F7F4A` | `2C3883C180B0191A` | `001CFFF0F81C8DFF` | `D008321440228080` |

---

### 3. PAIRWISE METRIC COMPARISONS

| Candidate Pair | Byte Size Match | SHA-256 Match | dHash Distance | aHash Distance | pHash Distance | Definitive Classification |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `175.jpg` vs `177.jpg` | **TRUE** | **TRUE** | **0 bits** | **0 bits** | **0 bits** | `EXACT_DUPLICATE_EXCLUDED` |
| `175.jpg` vs `179.jpg` | **FALSE** | **FALSE** | **37 bits** | **24 bits** | **7 bits** | `BURST_DUPLICATE_PENDING_CONFIRMATION` |
| `277.jpg` vs `286.jpg` | **FALSE** | **FALSE** | **0 bits** | **0 bits** | **3 bits** | `DUP_CLUSTER_07_NEAR` (Review Required) |

---

### 4. ROOT CAUSE & FINDINGS

#### Analysis of `175.jpg` vs `177.jpg`:
- Exact byte identity (1,407,201 bytes). SHA-256 matches identically. All perceptual hashes produce zero bit difference.
- **Verdict:** `177.jpg` is an exact duplicate of `175.jpg` and must remain excluded (`EXACT_DUPLICATE_EXCLUDED`).

#### Analysis of `175.jpg` vs `179.jpg`:
- `179.jpg` is 2,159,380 bytes (over 752 KB larger than `175.jpg`).
- SHA-256 hashes are entirely distinct.
- Perceptual dHash distance is **37 bits** (Hamming distance out of 64 bits), far exceeding the duplicate threshold of <= 5 bits.
- DCT pHash distance is 7 bits, indicating scene similarity (same physical road segment).
- Optical metrics differ significantly: `175.jpg` has mean luminance 154.8, blur 222.8; `179.jpg` has mean luminance 124.4, blur 389.6.
- **Root Cause:** The claim in the P3 report text that dHash distance was 1 bit was an errant clerical documentation typo.
- **Verdict:** `179.jpg` is a sequential burst capture from a distinct camera angle, not an exact duplicate. Reclassified from `DUPLICATE_EXCLUDED` to `BURST_DUPLICATE_PENDING_CONFIRMATION`.

#### Analysis of `277.jpg` vs `286.jpg`:
- Files differ by 4,848 bytes (710,586 vs 705,738 B).
- Both dHash and aHash have zero Hamming distance (d=0).
- Visual inspection confirms they are identical frames saved with slightly different JPEG quantization parameters.
- **Verdict:** `277.jpg` retained as primary representative; `286.jpg` marked `DUP_CLUSTER_07_NEAR` and retained in `HUMAN_REVIEW_REQUIRED`.

---

### 5. MASTER DUPLICATE CLUSTER REGISTRY

| Cluster ID | Cluster Type | Representative Image | Excluded / Pending Image | Hash Match | Action |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `DUP_CLUSTER_01` | Exact Duplicate | `10.jpg` (`POT_0011`) | `80.jpg` (`POT_0081`) | SHA-256 Match, d=0 | `EXACT_DUPLICATE_EXCLUDED` |
| `DUP_CLUSTER_02` | Exact Duplicate | `100.jpg` (`POT_0101`) | `127.jpg` (`POT_0128`) | SHA-256 Match, d=0 | `EXACT_DUPLICATE_EXCLUDED` |
| `DUP_CLUSTER_03` | Exact Duplicate | `129.jpg` (`POT_0130`) | `142.jpg` (`POT_0143`) | SHA-256 Match, d=0 | `EXACT_DUPLICATE_EXCLUDED` |
| `DUP_CLUSTER_04` | Exact Duplicate | `132.jpg` (`POT_0133`) | `162.jpg` (`POT_0163`) | SHA-256 Match, d=0 | `EXACT_DUPLICATE_EXCLUDED` |
| `DUP_CLUSTER_05_06`| Exact Duplicate | `175.jpg` (`POT_0176`) | `177.jpg` (`POT_0178`) | SHA-256 Match, d=0 | `EXACT_DUPLICATE_EXCLUDED` |
| `DUP_CLUSTER_06_BURST`| Burst Frame | `175.jpg` (`POT_0176`) | `179.jpg` (`POT_0180`) | d=37 dHash, d=7 pHash | `BURST_DUPLICATE_PENDING_CONFIRMATION` |
| `DUP_CLUSTER_07_NEAR` | Near-Duplicate | `277.jpg` (`POT_0278`) | `286.jpg` (`POT_0287`) | d=0 dHash, recompressed | `HUMAN_REVIEW_REQUIRED` |
