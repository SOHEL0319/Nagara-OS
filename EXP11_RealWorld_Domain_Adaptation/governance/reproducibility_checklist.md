# CIVICFIX AI — EXP11 REPRODUCIBILITY & MLOPS CHECKLIST

**Standard:** IEEE / ACM Artifact Reproducibility & Governance  

---

- [ ] **Cryptographic Verification:**
  - Production checkpoint `EXP04` verified (`3012732B1683AB87...`).
  - All 8 protected baselines verified before and after each phase.
- [ ] **Deterministic Random Seeds:**
  - PyTorch, CUDA, NumPy, and Python standard random seeds fixed (`seed = 42`).
- [ ] **Environment Pinning:**
  - Python: 3.12.10
  - PyTorch: 2.11.0+cu128
  - CUDA: 12.8
  - Ultralytics: 8.4.171
  - Device: NVIDIA GeForce RTX 4050 Laptop GPU (6,140 MiB VRAM)
- [ ] **Data Lineage:**
  - Complete SHA-256 manifest for every candidate image.
  - Zero synthetic image generation or arbitrary 2D homography distortion.
  - Strict human review logs signed by reviewer of record.
- [ ] **Hardware Headroom Audit:**
  - VRAM consumption tracked; peak allocated and reserved VRAM recorded.
  - AMP enabled to eliminate gradient underflow.
- [ ] **Production Freeze:**
  - Deployment gate remains strictly blocked. EXP04 retained in production until independent qualification passes.

