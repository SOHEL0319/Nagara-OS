# CivicFix AI — REST API & Interface Documentation
**Document ID:** `API-CIVICFIX-2026-10-04`  
**Base URL:** `http://127.0.0.1:8000` (or configured host)  
**Authentication:** Standard Header / Local Session Token (Extensible Bearer)  
**Content-Type:** `application/json` (unless multipart form upload)  

---

## 1. Endpoints Overview

| Method | Endpoint | Required Role | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/login` | Public | Exchanges staff/admin credentials for an HMAC bearer token |
| `GET` | `/api/auth/me` | Authenticated | Verifies active session identity and assigned role |
| `GET` | `/api/health` | Public | System health, active model, and GPU hardware metrics |
| `GET` | `/api/model/info` | Public | Specs, classes, baseline benchmarks, and operational thresholds |
| `POST` | `/api/scan` | Public / Citizen | Multi-stage image analysis (Quality Gate + YOLO + Reliability) |
| `POST` | `/api/reports` | Public / Citizen | Registers a verified civic incident report (enforces status `NEW`) |
| `GET` | `/api/reports` | Public | Retrieves filtered, paginated municipal reports |
| `GET` | `/api/reports/{report_id}` | Public | Detailed report record with audit timeline |
| `PATCH`| `/api/reports/{report_id}/status` | Staff / Admin | Updates lifecycle status (`VERIFIED`, `RESOLVED`, `REJECTED`, etc.) |
| `POST` | `/api/feedback` | Public | Records user/inspector verification (`YES`/`NO`) |
| `POST` | `/api/feedback/detection` | Public / Staff | Granular candidate verification; tags inspector identity |
| `GET` | `/api/hard-negatives` | Staff / Admin | Retrieves mined false positives and hard-negative catalog |
| `GET` | `/api/analytics` | Public | Statistical analytics (resolution rate, issue distribution) |
| `GET` | `/api/map/markers` | Public | Verified geo-tagged incident coordinates |
| `GET` | `/diagnostics` | Admin | Redirects authenticated administrator to developer diagnostics |

---

## 2. Detailed Endpoint Specifications

### 2.1 GET `/api/health`
Returns live system health and GPU VRAM allocation.

#### Response: `200 OK`
```json
{
  "status": "HEALTHY",
  "service": "CivicFix AI Backend Gateway",
  "timestamp": "2026-10-04T18:30:00Z",
  "active_model": "CivicFix_Enhanced_EXP04_Transfer (YOLO26n)",
  "hardware": {
    "gpu_available": true,
    "device": "NVIDIA GeForce RTX 4050 Laptop GPU",
    "vram_allocated_mb": 1224.5
  }
}
```

---

### 2.2 POST `/api/scan`
Uploads a road scene photo and executes the complete 4-stage pipeline.

#### Request: `multipart/form-data`
- `file`: Binary image file (`image/jpeg`, `image/png`, `image/webp`). Max 25 MB.
- `threshold` *(optional, float, default=0.18)*: Minimum cutoff for low-confidence candidate triage.
- `latitude` *(optional, float)*: GPS latitude coordinate if captured by device.
- `longitude` *(optional, float)*: GPS longitude coordinate.
- `address` *(optional, string)*: Street or municipal sector name.

#### Response: `200 OK` (Quality Passed)
```json
{
  "status": "SUCCESS",
  "latency_ms": 14.8,
  "image_url": "/storage/uploads/scan_e92ab0f91a03.jpg",
  "annotated_image_url": "/storage/annotated/ann_scan_e92ab0f91a03_1791138800.jpg",
  "latitude": 18.5204,
  "longitude": 73.8567,
  "address": "FC Road, Shivajinagar",
  "analysis": {
    "overall_status": "ISSUES_DETECTED",
    "primary_issue": "pothole",
    "max_confidence": 0.912,
    "overall_reliability": "HIGH_CONFIDENCE",
    "overall_severity": "High",
    "detections": [
      {
        "detection_id": "DET-01",
        "class_id": 0,
        "class_name": "pothole",
        "confidence": 0.912,
        "bbox_xyxy": [140.5, 260.0, 480.2, 420.8],
        "bbox_normalized": [0.485, 0.532, 0.531, 0.251],
        "norm_area": 0.1333,
        "aspect_ratio": 2.11,
        "reliability": "HIGH_CONFIDENCE",
        "estimated_severity": "High",
        "severity_basis": "Estimated Severity based on large surface area footprint / wide structural road breach.",
        "recommended_action": "Urgent road inspection and asphalt patching recommended. High risk to vehicles.",
        "is_border_partial": false,
        "status": "CONFIRMED"
      }
    ],
    "summary_text": "Confirmed civic issue: 1 pothole(s) detected.",
    "recommended_action": "Urgent road inspection and asphalt patching recommended. High risk to vehicles.",
    "quality_metrics": {
      "width": 640,
      "height": 640,
      "laplacian_variance": 142.5,
      "mean_luminance": 118.2,
      "std_luminance": 48.6
    }
  }
}
```

#### Response: `200 OK` (Quality Gate Rejection)
```json
{
  "status": "SUCCESS",
  "latency_ms": 3.2,
  "image_url": "/storage/uploads/scan_dark_bad.jpg",
  "annotated_image_url": null,
  "analysis": {
    "overall_status": "IMAGE_QUALITY_INSUFFICIENT",
    "primary_issue": null,
    "max_confidence": 0.0,
    "overall_reliability": "IMAGE_QUALITY_INSUFFICIENT",
    "overall_severity": "None",
    "detections": [],
    "summary_text": "Image is too dark for reliable detection. Please capture the road under adequate daylight or vehicle illumination.",
    "recommended_action": "Please capture and upload a sharper, properly illuminated road image.",
    "quality_metrics": {
      "width": 640,
      "height": 480,
      "laplacian_variance": 45.1,
      "mean_luminance": 21.4,
      "std_luminance": 12.3
    }
  }
}
```

---

### 2.3 POST `/api/reports`
Registers an issue as a formal municipal incident.

#### Request: `application/json`
```json
{
  "issue_type": "pothole",
  "confidence": 0.912,
  "reliability": "HIGH_CONFIDENCE",
  "estimated_severity": "High",
  "image_path": "/storage/uploads/scan_e92ab0f91a03.jpg",
  "annotated_image_path": "/storage/annotated/ann_scan_e92ab0f91a03.jpg",
  "recommended_action": "Urgent asphalt patching",
  "latitude": 18.5204,
  "longitude": 73.8567,
  "address": "FC Road, Shivajinagar",
  "notes": "Report generated by field inspector"
}
```

#### Response: `200 OK`
```json
{
  "status": "CREATED",
  "report": {
    "id": 1,
    "report_id": "CF-2026-0001",
    "issue_type": "pothole",
    "confidence": 0.912,
    "reliability": "HIGH_CONFIDENCE",
    "estimated_severity": "High",
    "created_at": "2026-10-04T18:31:00Z",
    "updated_at": "2026-10-04T18:31:00Z",
    "latitude": 18.5204,
    "longitude": 73.8567,
    "address": "FC Road, Shivajinagar",
    "status": "NEW"
  }
}
```

---

### 2.4 PATCH `/api/reports/{report_id}/status`
Transitions the lifecycle status of a report.

#### Request: `application/json`
```json
{
  "new_status": "VERIFIED",
  "changed_by": "supervisor_03",
  "notes": "Verified by ward road maintenance inspector."
}
```

#### Response: `200 OK`
```json
{
  "status": "UPDATED",
  "report": {
    "report_id": "CF-2026-0001",
    "status": "VERIFIED",
    "updated_at": "2026-10-04T18:35:00Z",
    "status_history": [
      {
        "old_status": null,
        "new_status": "NEW",
        "changed_by": "system",
        "timestamp": "2026-10-04T18:31:00Z"
      },
      {
        "old_status": "NEW",
        "new_status": "VERIFIED",
        "changed_by": "supervisor_03",
        "timestamp": "2026-10-04T18:35:00Z"
      }
    ]
  }
}
```

---

### 2.5 POST `/api/feedback`
Records human verification to feed the future curated dataset pipeline.

#### Request: `application/json`
```json
{
  "prediction_class": "pothole",
  "confidence": 0.912,
  "user_feedback": "YES",
  "image_reference": "/storage/uploads/scan_e92ab0f91a03.jpg",
  "report_id": "CF-2026-0001"
}
```

#### Response: `200 OK`
```json
{
  "feedback_id": 1,
  "status": "RECORDED",
  "message": "User verification logged for future dataset curation pipeline."
}
```
