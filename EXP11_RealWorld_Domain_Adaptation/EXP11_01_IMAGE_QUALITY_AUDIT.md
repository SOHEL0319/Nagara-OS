# CIVICFIX AI — EXP11-01: IMAGE QUALITY AUDIT REPORT

**Date:** 2026-11-03  
**Auditor:** Computer Vision Quality Auditor  
**Screening Protocol:** Decodability, Aspect Ratio, Resolution ($\ge 1280\times720$), Blur Variance, Exposure  

---

## 1. Quality Metrics Distribution

- **Total Images Evaluated:** 205
- **Passed Quality Screening:** 2
- **Flagged / Rejected:** 203

## 2. Breakdown of Optical Defects
- **Sub-HD / Low Resolution (< 1280x720):** Captured thumbnails and compressed web previews were automatically filtered.
- **Severe Optical Blur (Laplacian Variance < 40.0):** Images with excessive camera shake or out-of-focus optics rejected.
- **Extreme Exposure:** Under-exposed (<30 mean luminance) and over-exposed (>230) captures flagged.
