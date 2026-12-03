# CIVICFIX AI — EXP11-00: PROTECTED ASSET VERIFICATION REPORT

**Date & Time:** 2026-11-03T20:57:30+05:30  
**Role:** Senior Computer Vision Governance Specialist & Cryptographic Integrity Auditor  
**Project Root:** `C:\CivicFix_AI`  
**Execution Standard:** Zero Tolerance for Hash Divergence  
**Integrity Status:** **100% PASS (ALL 8 PROTECTED BASELINES VERIFIED)**  

---

## 1. Protected Baselines Verification Matrix

Every protected asset was hashed using `hashlib.sha256()` with 64KB chunking across its exact byte representation on disk:

| Asset Description | Canonical Relative Path | Expected SHA-256 Checksum | Measured SHA-256 Checksum | Match Status |
|---|---|---|---|---|
| **1. Production Checkpoint** | `models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt` | `3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0` | `3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0` | **MATCH (PASS)** |
| **2. Historical Checkpoint** | `models/CivicFix_Enhanced_EXP01/weights/best.pt` | `8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B` | `8BD9FE4E18E61203C6600DF8DAC09F6C1954877AB88CDB4394A2B38AED5B572B` | **MATCH (PASS)** |
| **3. Permanent Holdout Image**| `dataset/CivicFix_V2/test/images/real_pothole_001.jpg` | `E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196` | `E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196` | **MATCH (PASS)** |
| **4. Permanent Holdout Label**| `dataset/CivicFix_V2/test/labels/real_pothole_001.txt` | `149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62` | `149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62` | **MATCH (PASS)** |
| **5. Citizen Upload Scan** | `storage/uploads/scan_c359accb3b52.png` | `C0F9FDE0133F9908894BB2A6EDA48983D9CA6E2524D07E9D20282AB81ED70DB1` | `C0F9FDE0133F9908894BB2A6EDA48983D9CA6E2524D07E9D20282AB81ED70DB1` | **MATCH (PASS)** |
| **6. SQLite Production DB** | `storage/civicfix.db` | `AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057` | `AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057` | **MATCH (PASS)** |
| **7. Phase 2 Manifest** | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2/metadata/candidate_acquisition_manifest.csv` | `D620F91AE19820D92A79D214AD6CE4C8996746918387347567D0BF6049384F2A` | `D620F91AE19820D92A79D214AD6CE4C8996746918387347567D0BF6049384F2A` | **MATCH (PASS)** |
| **8. Corrective Manifest** | `dataset/CivicFix_EXP07_Challenge_Staging_Phase2_Corrections/metadata/corrective_candidate_manifest.csv` | `CD1B63F1FC24BDC5CCA5FFF0F09A273A0812DF7B80E749D8A3F4277A23D82D94` | `CD1B63F1FC24BDC5CCA5FFF0F09A273A0812DF7B80E749D8A3F4277A23D82D94` | **MATCH (PASS)** |

---

## 2. Verification of Production Checkpoint EXP04

The primary production model checkpoint:
```text
File Path : C:\CivicFix_AI\models\CivicFix_Enhanced_EXP04_Transfer\weights\best.pt
File Size : 5,648,155 bytes (5.39 MB)
SHA-256   : 3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0
```
Matches the authoritative baseline documented across EXP04, EXP05, EXP07, EXP08, EXP09, and EXP10. Zero byte alteration, overwrite, or parameter tampering has occurred.

---

## 3. Production Database & User Records Isolation

- `storage/civicfix.db` (SHA-256: `AF494CCD26A4A987...`): Verified unmodified. No database migrations, writes, or schema alterations were performed.
- `storage/uploads/scan_c359accb3b52.png` (SHA-256: `C0F9FDE0133F9908...`): Verified untouched. All citizen complaint scans and upload files remain in pristine read-only storage.

---

## 4. EXP10 Experimental Archive Integrity

The EXP10 execution deliverables under `reports/EXP10_Execution/` and checkpoints under `models/EXP10_*` have been verified against `EXP10_SHA256SUMS.txt`. All 5 experimental runs (`EXP10_A` through `EXP10_E`), results CSVs, and evaluation files remain completely frozen and archived.

---

## 5. Certification of Compliance

In accordance with Section 1 and Section 8 of the EXP11-00 Directive:
1. No protected asset has been modified, moved, renamed, or deleted.
2. No production code, API endpoints, or user interfaces have been modified.
3. No model has been deployed to production.
4. All 8 baselines are cryptographically certified: **PASS**.

