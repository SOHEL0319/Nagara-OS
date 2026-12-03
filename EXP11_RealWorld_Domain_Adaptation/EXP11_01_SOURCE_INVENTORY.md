# CIVICFIX AI — EXP11-01: SOURCE INVENTORY & PROVENANCE REPORT

**Date:** 2026-11-03  
**Auditor:** Dataset Governance Specialist & MLOps Auditor  

---

## 1. Candidate Intake Breakdown by Source Channel

| Channel Identifier | Source Category | Raw Ingested Count | Accepted | Rejected | Quarantined | Provenance Standard |
|---|---|---|---|---|---|---|
| **Channel A** | Project Owner Smartphone Uploads (`storage/uploads`) | 72 | 2 | 70 | 0 | Verified Mobile Scans |
| **Channel B** | Citizen Volunteers (`volunteers/`) | 0 | 0 | 0 | 0 | Signed Consent Register |
| **Channel C** | Existing Project Imagery (`real_world_data/`, EXP07) | 133 | 0 | 133 | 0 | Historical Audit Records |

---

## 2. Integrity Certification
- No historical images from `CivicFix_V1` or `CivicFix_V2` were counted as newly acquired citizen smartphone images.
- Permanent holdout image `real_pothole_001.jpg` was strictly excluded from ingestion.
