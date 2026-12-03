# CIVICFIX AI — EXP11-00: WORKSPACE STRUCTURE REPORT

**Date & Time:** 2026-11-03T20:58:10+05:30  
**Role:** MLOps Architect & Workspace Governance Specialist  
**Workspace Root:** `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation`  
**Status:** **INITIALIZED & VERIFIED (NON-DESTRUCTIVE)**  

---

## 1. Directory Tree Architecture

The isolated EXP11 workspace was constructed at `C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\` without modifying or overwriting any existing folders:

```text
C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\
│
├── governance\                  # Experiment policies, registries, protocols, and checklists
│   ├── experiment_registry.json
│   ├── dataset_version_registry.json
│   ├── model_checkpoint_registry.json
│   ├── evaluation_protocol.md
│   ├── failure_analysis_template.md
│   └── reproducibility_checklist.md
│
├── acquisition\                 # Citizen smartphone and negative image ingestion pipeline
│   ├── incoming\                # Raw unreviewed image uploads
│   ├── accepted\                # Verified genuine smartphone captures passing quality gates
│   ├── rejected\                # Excluded captures (blur, out-of-domain, unpaved surfaces)
│   └── metadata\                # Acquisition manifests, schemas, and privacy audit logs
│       ├── acquisition_manifest_schema.json
│       └── acquisition_manifest_template.csv
│
├── annotations\                 # YOLO format bounding-box annotation curation
│   ├── pending\                 # Raw bounding-box drafts awaiting review
│   ├── reviewed\                # Annotated candidates checked against owner cavity rules
│   └── verified\                # Authoritative, signed annotations ready for dataset build
│
├── dataset\                     # Partitioned training and validation sets for EXP11
│   ├── train\                   # Final EXP11 train images and labels
│   ├── val\                     # Final EXP11 val images and labels
│   └── manifests\               # Split registry, provenance map, and SHA-256 manifests
│
├── models\                      # Checkpoints trained exclusively within EXP11
├── experiments\                 # Hyperparameter logs and training run outputs
├── evaluations\                 # Raw prediction JSONs, greedy matching metrics, bootstrap CIs
├── reports\                     # Formal milestone reports (EXP11-00 through EXP11-06)
├── visualizations\              # Diagnostic overlays, bounding-box previews, and confusion plots
├── tools\                       # Verification utilities, screening scripts, and evaluators
│   └── verify_sha256.py
│
├── configs\                     # Ultralytics YAMLs, training hyperparameter definitions
│   └── training_config_registry.json
│
└── logs\                        # Console transcripts, GPU telemetry, and error traces
```

---

## 2. Directory Roles & Isolation Guarantees

| Directory | Functional Purpose | Isolation Constraint |
|---|---|---|
| **`governance/`** | Machine-readable registries for experiments, datasets, and models | Authoritative; immutable once signed |
| **`acquisition/`** | Multi-tier screening for genuine citizen smartphone captures | Only raw incoming/accepted images; no external holdout data |
| **`annotations/`** | Bounding box curation adhering to full aggregate cavity rules | Zero synthetic annotation derivation; strictly human-verified |
| **`dataset/`** | Formatted YOLO dataset with 10% background hard negatives | Isolated from `CivicFix_V1`, `V2`, and `V3` |
| **`models/`** | New candidate weights trained in EXP11 | Initialized from EXP04; never overwrites EXP04 |
| **`evaluations/`** | Benchmark evaluations across all 4 suites | IoU >= 0.50, Wilson CIs, Image-Clustered Bootstrap |
| **`reports/`** | Milestone documentation and audit trails | Standardized GitHub Flavored Markdown |
| **`tools/`** | Standalone Python scripts for EXP11 operations | Self-contained; uses `.venv` |
| **`configs/`** | Training configurations and YOLO dataset YAMLs | Version-controlled parameter registries |

---

## 3. External Holdout Exclusion Confirmation

In strict compliance with Section 3 of the EXP11-00 Directive:
> *"The external 100-image qualification holdout must NOT be copied into this workspace."*

**Audit Confirmation:**
- No holdout images have been imported, copied, or linked into `EXP11_RealWorld_Domain_Adaptation`.
- The external 100-image qualification suite remains separate and untouched, reserved exclusively for post-training production qualification.

