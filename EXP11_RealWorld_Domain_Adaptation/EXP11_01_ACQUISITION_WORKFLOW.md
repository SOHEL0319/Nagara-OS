# CIVICFIX AI — EXP11-01: ACQUISITION WORKFLOW ARCHITECTURE

**Date:** 2026-11-03  
**Role:** Principal Computer Vision Engineer & Dataset Acquisition Specialist  
**Status:** **OPERATIONAL & AUDITED**  

---

## 1. Multi-Channel Ingestion Architecture

EXP11-01 deployed three strictly separated ingestion channels:
- **Channel A (Personal Collection / Owner):** Direct smartphone captures from project owner `sohel`.
- **Channel B (Volunteer Contributions):** Citizen volunteer submissions governed by `consent_register.csv` with pseudonymous contributor IDs (`VOL_001`, `VOL_002`).
- **Channel C (Existing Eligible Project Data):** Non-destructive ingestion from verified historical candidate folders (`real_world_data/incoming`, `CivicFix_EXP07_Challenge_Staging_Phase2_FinalA`).

```mermaid
flowchart TD
    A["Channel A: Owner Captures"] --> S["Multi-Tier Screening Engine"]
    B["Channel B: Volunteers (Consent-Verified)"] --> S
    C["Channel C: Existing Project Records"] --> S
    S --> T1["Tier 1: Decode & Integrity Check"]
    T1 --> T2["Tier 2: SHA-256 & Perceptual dHash Duplicate Filter"]
    T2 --> T3["Tier 3: Optical Quality & Blur Screening"]
    T3 --> T4["Tier 4: Human Governance & Privacy Sanitization"]
    T4 --> ACC["acquisition/accepted/"]
    T4 --> REJ["acquisition/rejected/"]
    T4 --> QUA["acquisition/quarantine/"]
```

---

## 2. Directory Isolation & Privacy Sanitization
- **EXIF Sanitization:** All accepted and quarantined images have location-bearing GPS EXIF tags stripped prior to storage in working copies.
- **Immutable Provenance:** Pristine source files remain untouched; original SHA-256 hashes are preserved in `acquisition_manifest.csv`.
- **Zero Destruction:** Ingestion operates exclusively via non-destructive copying.
