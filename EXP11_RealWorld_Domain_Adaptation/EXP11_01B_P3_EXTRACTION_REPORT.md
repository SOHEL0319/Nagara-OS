# CIVICFIX AI — EXP11-01B-P3
# CONTROLLED ARCHIVE EXTRACTION AUDIT REPORT

**Project:** CivicFix AI  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Phase:** EXP11-01B-P3 Controlled Extraction & Automated Image Screening  
**Auditor:** Senior Computer Vision Dataset Engineer & MLOps Auditor  
**Date:** 2026-11-04  
**Extraction Status:** **PASS — 600 IMAGES SAFELY EXTRACTED TO STAGING**

---

## 1. PRE-EXTRACTION CRYPTOGRAPHIC VERIFICATION

Before extracting any payload, both the outer container and inner dataset archives were verified against their authoritative checksums:

| Archive Level | Relative Path / Container | Expected SHA-256 | Measured SHA-256 | Verification Result |
|---|---|---|---|:---:|
| **Outer Archive** | `acquisition/public_research/raw/Road_Anomaly_Detection/Road Anomaly Detection System Dataset.zip` | `66F4A1EADD94EC9D78964F55FE6CE830F83BB8FE231B58F7050D8A527675CCD5` | `66F4A1EADD94EC9D78964F55FE6CE830F83BB8FE231B58F7050D8A527675CCD5` | **PASS (100% MATCH)** |
| **Inner Archive** | `Road Anomaly Detection System Dataset/Road Images.zip` | `B3D3363840115897C6D037A99F3B1E68232675772C43FC77DC17331CDC4F9E25` | `B3D3363840115897C6D037A99F3B1E68232675772C43FC77DC17331CDC4F9E25` | **PASS (100% MATCH)** |

---

## 2. CONTROLLED EXTRACTION WORKFLOW

Extraction was executed using Python `zipfile` streaming directly into the designated staging area without touching production assets or modifying the original raw archives:

- **Destination Staging Directory:**
  `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\acquisition\public_research\staged\Road_Anomaly_Detection\`
- **Subdirectories Created:**
  - `staged/Road_Anomaly_Detection/Pothole/`
  - `staged/Road_Anomaly_Detection/Plain/`
- **Total Member Entries Inspected:** 606 (3 directory entries + 603 file entries).
- **Images Extracted:** **Exactly 600 image files** (300 in `Pothole/`, 300 in `Plain/`).
- **Excluded Non-Image Artifacts:** 3 Windows Explorer `desktop.ini` system files filtered and excluded.
- **Overwrites:** 0 existing files overwritten.
- **Raw Archive Preservation:** The original `Road Anomaly Detection System Dataset.zip` in `raw/` remains byte-for-byte unchanged.

---

## 3. EXTRACTION INTEGRITY AUDIT

Every extracted image on disk was tested for physical readability and decoding integrity:

| Test Parameter | Target Standard | Measured Result | Status |
|---|---|---|:---:|
| **Physical File Presence** | 600 files on disk | 600 files confirmed present | **PASS** |
| **PIL Image Decoding** | `PIL.Image.open().verify()` | 600 of 600 successfully opened | **PASS** |
| **OpenCV Image Decoding** | `cv2.imread()` matrix load | 600 of 600 valid RGB matrices | **PASS** |
| **Corrupted Files** | 0 allowable | **0 detected (100% intact)** | **PASS** |
| **Truncated Streams** | 0 allowable | **0 detected** | **PASS** |

---

## 4. EXTRACTION SUMMARY TABLE

| Staged Folder | Original Class | File Count | File Format Breakdown | Total Uncompressed Size |
|---|---|---:|---|---:|
| `staged/.../Pothole/` | Pothole (Defect) | **300** | 300 JPG | 449,668,367 bytes (428.84 MB) |
| `staged/.../Plain/` | Clean Road (Negative) | **300** | 293 JPG, 5 PNG, 2 JPEG | 376,758,923 bytes (359.31 MB) |
| **TOTAL** | — | **600** | **593 JPG, 5 PNG, 2 JPEG** | **826,427,290 bytes (788.14 MB)** |
