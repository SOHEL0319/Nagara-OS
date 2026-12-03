# CIVICFIX AI — EXP11 DATA GOVERNANCE POLICY
## REAL-WORLD ACQUISITION, PRIVACY & ANNOTATION STANDARDS

**Date:** 2026-11-03  
**Auditor Roles:** Dataset Governance Specialist, ML Research Engineer & Data Protection Officer  
**Project Root:** `C:\CivicFix_AI`  
**Workspace:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  

---

## 1. Principles of Data Integrity & Zero Fabrication

1. **Empirical Authenticity Mandate:**
   - Every candidate image must be a genuine, unaltered optical photograph captured by a digital camera or smartphone.
   - **Strict Prohibition:** Zero synthetic image generation (e.g. Stable Diffusion, GANs, generative infilling), zero 2D artificial perspective homographies, and zero automated data hallucination.
2. **Planning Target vs. Acquired Data Separation:**
   - Targets specified in this policy (150–200 smartphone defects, 80 clean road negatives) are **prospective engineering quotas**, not acquired inventory.
   - No image shall be logged as acquired until it has passed physical capture, SHA-256 registration, and human review.

---

## 2. Acquisition Quotas & Physical Capture Parameters

### A. Class 0: Genuine Smartphone Pothole Targets (150–200 Images)
- **Camera Elevation:** **1.2 to 1.6 metres** above ground (standing/walking citizen height).
- **Camera Depression Angle:** **30 to 60 degrees** relative to the horizontal pavement plane.
- **Surface Category:** Paved roadways (smooth asphalt, coarse aggregate asphalt, concrete).
  - *Domain Exclusion:* Dirt tracks, unpaved gravel paths, and off-road fields are strictly excluded per owner ruling on `CAND_A_09`.
- **Environmental Diversity:**
  - Direct midday sunlight, overcast diffuse lighting, dusk/dawn golden hour.
  - Dry weathered pavement and wet rain-soaked pavement with standing puddle reflections.
  - Shallow surface depressions and deep structural aggregate failures.

### B. Clean-Road Hard Negatives (80 Additional Images)
- **Target Quota:** Exactly 80 additional verified clean-road negatives to achieve the required 10% background ratio for the training split.
- **Target Strata:**
  - 25 asphalt repair seams and fresh tar patches.
  - 20 circular manhole and rectangular utility trench covers.
  - 15 stormwater catchment grates and curbside gutters.
  - 20 deep tree-canopy shadows and complex aggregate pavement textures.

---

## 3. Privacy, Anonymization & Ethical Compliance

In accordance with global data protection standards (GDPR, CCPA) and CivicFix AI ethics guidelines:
1. **Personally Identifiable Information (PII) Scrubbing:**
   - Any visible vehicle registration plate must be cropped, blurred, or excluded prior to acceptance.
   - Any recognizable human face (pedestrians, cyclists, drivers) must be excluded.
2. **Geolocation Privacy:**
   - Raw EXIF GPS metadata containing precise residential street addresses must be stripped.
   - General regional metadata (city, municipality, climate zone) may be retained in the manifest.
3. **Source Licensing & Citizen Consent:**
   - Images must originate from open-access civic databases (e.g. Geograph CC-BY-SA, Wikimedia Commons) or direct volunteer citizen contributions under signed open research licenses.

---

## 4. Multi-Tier Ingestion & Quality Screening Pipeline

```text
[Raw Capture Upload]
         │
         ▼
[Tier 1: Cryptographic Deduplication (SHA-256)]  ---> Matches Existing Baseline? -> REJECT
         │
         ▼
[Tier 2: Perceptual Deduplication (dHash >= 12)] ---> Near-Duplicate Crop?       -> REJECT
         │
         ▼
[Tier 3: Domain & Resolution Quality Gate]       ---> <720p / Blur / Dirt Road?  -> REJECT
         │
         ▼
[Tier 4: Privacy & PII Audit]                    ---> Face / Plate Visible?      -> SCRUB/REJECT
         │
         ▼
[Accepted into acquisition/accepted/]
```

1. **Tier 1 (SHA-256 Match):** Candidate bytes are hashed. Any collision with `CivicFix_V1`, `V2`, `EXP03`, `EXP05`, or `EXP07` is flagged and rejected.
2. **Tier 2 (Perceptual Hash):** dHash Hamming distance must be $\ge 12$ bits against all existing images to eliminate re-compressed duplicate captures.
3. **Tier 3 (Optical Quality Gate):** Minimum resolution $1280 \times 720$. Zero severe motion blur or out-of-focus sensor capture. Road surface must be paved.
4. **Tier 4 (Privacy Audit):** Mandatory inspection for faces, license plates, and private property markers.

---

## 5. Authoritative Annotation Governance

All bounding-box annotations must strictly adhere to the project-owner directives established in EXP07 Phase 3A.4:

1. **Full Aggregate Cavity Boundary (`CAND_A_08` Precedent):**
   - The bounding box must encompass the entire visibly damaged aggregate cavity and eroded perimeter.
   - For water-filled potholes, the bounding box must NOT be restricted to the water surface alone; the visible asphalt lip and depression boundary must be enclosed.
2. **Foreground Isolation (`FINALA_02` Precedent):**
   - Annotate only distinct foreground defects. Distant, indistinct background depressions where features are ambiguous must be excluded.
3. **Garbage Overflow Class Integrity:**
   - Bounding boxes must enclose waste that has physically escaped or spilled beyond the container boundary. Closed, clean municipal receptacles must never be annotated as defects.
4. **Hard-Negative Labelling:**
   - Verified negative images must have corresponding empty 0-byte `.txt` label files.

---

## 6. Audit Trail & Manifest Compliance

Every ingested image must have a corresponding entry in `acquisition/metadata/acquisition_manifest.csv` adhering to `acquisition_manifest_schema.json`:
- `image_id`: Standardized identifier (`EXP11_IMG_XXXX`).
- `sha256`: Cryptographic checksum of raw bytes.
- `capture_height_m`: Estimated height (1.2–1.6m).
- `camera_angle_deg`: Estimated depression angle (30°–60°).
- `lighting_condition` & `weather_condition`: Environmental tags.
- `review_decision`: `ACCEPTED` or `REJECTED` with explicit rationale.
- `privacy_audit_passed`: Boolean confirmation.

No unmanifested or unverified image may enter `EXP11_RealWorld_Domain_Adaptation/dataset/`.

