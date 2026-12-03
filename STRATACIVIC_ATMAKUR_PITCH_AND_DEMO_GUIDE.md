# STRATACIVIC — ATMAKUR MUNICIPALITY & MANDAL PITCH AND DEMO GUIDE
**Commercial Identity:** StrataCivic (*Layered Civic Intelligence & Human-Verified Municipal Governance*)  
**Target Pilot Jurisdiction:** Atmakur Municipality & Mandal (`AP_KRN_ATM`), Kurnool District, Andhra Pradesh  
**Target Audience:** Municipal Commissioner, Municipal Executive Engineers, Mandal Parishad Development Officer (MPDO), and Ward Councilors  
**Document Classification:** Executive Presentation & Live Demonstration Runbook  
**Date:** November 14, 2026  

---

## 1. Executive Summary & Value Proposition

Traditional municipal grievance redressal systems suffer from high friction, low data quality, and lack of accountability:
- Citizens file vague text complaints without verified photos or precise GPS coordinates.
- Municipal engineers waste hours driving to unverified or duplicate report locations.
- Contractors report works as "completed" without verifiable photographic proof or before-and-after audit trails.
- Executive leadership lacks real-time visibility into repair velocity across urban wards and rural habitations.

**StrataCivic** solves these systemic bottlenecks through **Layered Civic Intelligence**: a seamless 5-layer platform combining computer vision AI with mandatory human-in-the-loop verification.

```
       ┌────────────────────────────────────────────────────────┐
       │   LAYER 5: Executive Oversight & Citizen CSAT Closure   │
       │   Real-time velocity telemetry • Draggable Before/After│
       └───────────────────────────▲────────────────────────────┘
                                   │
       ┌───────────────────────────┴────────────────────────────┐
       │   LAYER 4: Field Volunteer & Workforce Dispatch        │
       │   Claim tasks • Photographic on-site proof of repair   │
       └───────────────────────────▲────────────────────────────┘
                                   │
       ┌───────────────────────────┴────────────────────────────┐
       │   LAYER 3: Reviewer Triage & Administrative Command    │
       │   Split-pane workbench • Deduplication • Category audit│
       └───────────────────────────▲────────────────────────────┘
                                   │
       ┌───────────────────────────┴────────────────────────────┐
       │   LAYER 2: Advisory AI Edge Vision & Quality Gating    │
       │   Sub-second YOLO inference • Blur/glare/angle gates   │
       └───────────────────────────▲────────────────────────────┘
                                   │
       ┌───────────────────────────┴────────────────────────────┐
       │   LAYER 1: Citizen Mobile Experience & Guided Wizard   │
       │   6-step reporting • Geofencing • Zero app installation │
       └────────────────────────────────────────────────────────┘
```

### Core Municipal Benefits
1. **Eliminate Duplicate Complaints:** Spatio-temporal matching automatically flags reports within 50 meters of existing issues, preventing redundant municipal dispatch.
2. **Zero False Positives:** Automated image quality gates reject blurry, obstructed, or non-road photos before submission.
3. **Ironclad Public Trust:** Interactive before-and-after sliders give citizens transparent, visual confirmation of completed municipal repairs.
4. **Complete Mandal Coverage:** Unifies urban town wards (Wards 1–20) and all 12 rural revenue villages under a single administrative dashboard.

---

## 2. Five-Minute Live Demonstration Script

Follow this scripted workflow to present StrataCivic to municipal leadership in 5 minutes.

### Step 1: Resident Submits a Pothole Report (1 Minute)
1. **Open the Application:** Navigate to `http://127.0.0.1:8000` (or pilot URL).
2. **Highlight Top Safeguards:** Point out the persistent demonstration watermark and the active jurisdiction badge: `Atmakur Municipality (AP_KRN_ATM) [Active Pilot]`.
3. **Launch Wizard:** Click **"Report an Issue"** or navigate to **Report Wizard** (`#nav-wizard`).
4. **Step 1 (Category):** Select **Pothole** (`🕳️ Road Surface Cavity`).
5. **Step 2 (Upload Evidence):** Upload an image (e.g., sample pothole photo). Point out the instant visual preview.
6. **Step 3 (Location):** Click on a demonstration preset button:
   - Click **`📍 Ward 10 — Municipal Office`** (`15.88600, 78.58200`) or **`📍 Vempenta Village Road`** (`15.86800, 78.57100`).
   - Notice the green badge: **"Inside Atmakur Geofence"**.
7. **Step 4 (AI Edge Scan):** Click **"Run AI Assessment"**. Show the sub-second YOLO bounding box, severity estimation, and the statutory disclaimer:
   > *"AI assessment is advisory. Human verification is required."*
8. **Step 5 (Duplicate Check):** The system verifies that no conflicting duplicate exists within the 50m radius.
9. **Step 6 (Submit):** Click **"Submit Official Report"**. An atomic report ID is generated (e.g., `CF-DEMO-2026-0042`).

---

### Step 2: Reviewer Triages the Report (1 Minute)
1. **Switch Persona:** Click the User Session Pill in the top-right corner. Select **`Reviewer Anita`** (`REVIEWER`).
2. **Navigate to Triage:** Click **Reviewer Triage** (`#nav-reviewer`).
3. **Inspect the Workbench:**
   - Click on the newly submitted report row in the review queue.
   - Show the split-pane triage layout: citizen report photo on the left, advisory AI bounding box in the center, and metadata controls on the right.
4. **Confirm Action:** Review the AI severity estimation, adjust priority if desired, and click **"Approve & Dispatch"** (`UNDER_REVIEW` → `IN_PROGRESS`).

---

### Step 3: Field Volunteer Claims Task & Submits Proof (1 Minute)
1. **Switch Persona:** Click the User Session Pill and select **`Volunteer Ravi`** (`VOLUNTEER`).
2. **Navigate to Tasks:** Click **Volunteer Tasks** (`#nav-volunteer`).
3. **Claim Task:** In the open tasks queue, locate the report and click **"Claim Task"**. The task status updates to `CLAIMED`.
4. **Submit Verification:** Click **"Submit Field Verification"**:
   - Enter field notes: *"Patching compound applied and roller compacted. Road cleared for traffic."*
   - Upload resolution photo (repaired asphalt).
   - Click **"Submit Verification"**. The report transitions to `VERIFIED` / `RESOLVED`.

---

### Step 4: Citizen Interacts with Before/After Evidence & Rates CSAT (1 Minute)
1. **Switch Persona:** Switch back to **`Atmakur Resident`** (`RESIDENT`).
2. **Open Details Modal:** Click on **"My Reports"** in the Resident Dashboard and select the resolved report.
3. **Show Before-and-After Slider:**
   - Point out the interactive split-screen slider: dragging left reveals the **"Before — Reported"** defect, dragging right reveals the **"After — Field Verified"** repair.
   - Highlight the non-destructive demonstration watermark.
4. **Submit CSAT Rating:**
   - Click 5 stars (`★★★★★`).
   - Type feedback: *"Prompt repair within 24 hours. Excellent work by the municipal team."*
   - Click **"Submit CSAT Feedback"**. Show the instant confirmation banner.

---

### Step 5: Commissioner Inspects Executive Oversight Analytics (1 Minute)
1. **Switch Persona:** Switch to **`Commissioner Observer`** (`OBSERVER`).
2. **Navigate to Analytics:** Click **Analytics** (`#nav-analytics`) or **Observer Oversight** (`#nav-observer`).
3. **Review Telemetry:**
   - **Total Verified vs. Resolved:** Review overall pipeline health.
   - **Resolution Velocity:** Average turnaround hours across urban wards vs. rural villages.
   - **Sub-Area Breakdown:** Compare reports across **Town Wards** and **Mandal Villages**.
   - **Citizen CSAT Satisfaction:** Show the 4.8 / 5.0 citizen satisfaction index with real-time feedback tally.

---

## 3. Commercial SaaS Pricing & Deployment Tiers

StrataCivic is structured for scalable civic deployment with predictable, transparent public sector pricing.

```
┌─────────────────────────────────┬─────────────────────────────────┬─────────────────────────────────┐
│             TIER 1              │             TIER 2              │             TIER 3              │
│      60-Day Controlled Pilot    │    Annual Municipal License     │   District-Wide Corporation     │
├─────────────────────────────────┼─────────────────────────────────┼─────────────────────────────────┤
│ Target: Atmakur Pilot Zone      │ Target: Class-III Municipality  │ Target: Municipal Corporations  │
│ Coverage: Town + 12 Villages    │ Coverage: All 20 Wards + Mandal │ Coverage: Kurnool + Nandyal     │
│ Deployment: 14 Days             │ Deployment: 30 Days             │ Deployment: 60 Days             │
├─────────────────────────────────┼─────────────────────────────────┼─────────────────────────────────┤
│ • 5 Administrative Roles        │ • Everything in Tier 1          │ • Everything in Tier 2          │
│ • EXP04 Nano AI Engine          │ • Dedicated Municipal Subdomain │ • Multi-Tenant Corporation Hub  │
│ • 6-Step Citizen Wizard         │ • SMS OTP & WhatsApp Dispatch   │ • High-Throughput Edge API      │
│ • Draggable Before/After Slider │ • Custom Contractor SLA Rules   │ • Drone / Dashcam Video Survey  │
│ • 12-Village Directory          │ • Unlimited Staff User Seats    │ • State CM Dashboard Integration│
│ • Standard Cloud Hosting        │ • 99.9% Uptime Guarantee        │ • Dedicated Solution Architect  │
│ • Weekly Evaluation Telemetry   │ • Monthly On-Site Tech Audits   │ • 24/7 Priority Municipal SLA   │
├─────────────────────────────────┼─────────────────────────────────┼─────────────────────────────────┤
│ Subsidized Pilot Rate           │ ₹3,60,000 / Year                │ ₹12,00,000 / Year               │
│ (One-Time Setup & Support)      │ (Billed Annually)               │ (Multi-Municipality Bundle)     │
└─────────────────────────────────┴─────────────────────────────────┴─────────────────────────────────┘
```

---

## 4. Frequently Asked Questions by Municipal Officials

**Q1: Does this require citizens to download a bulky smartphone app?**  
*No.* StrataCivic is built as an ultra-light Progressive Web App (PWA). Citizens can open it instantly from any smartphone browser without installing software or creating passwords.

**Q2: How does the system handle poor network connectivity in remote villages like Vempenta or Karivena?**  
*The platform includes offline map caching and local storage.* If a citizen loses connection, coordinates and photos are captured locally and automatically synced once cellular coverage is restored.

**Q3: Can the AI mistakenly approve a fake or irrelevant photo?**  
*No.* The platform enforces a strict two-stage barrier:
1. **Automated Quality Gate:** Rejects non-road imagery, extreme darkness, high blur, or excessive camera glare.
2. **Human-in-the-Loop Mandate:** The AI is strictly advisory. No public funds are disbursed and no work orders are closed without human reviewer sign-off and on-site volunteer photographic proof.

**Q4: How does this integrate with the existing AP State Spandana Grievance Portal?**  
*StrataCivic provides standard REST APIs and Webhooks.* Reports can be automatically mirrored into municipal Spandana queues with bidirectional status synchronization.

---

## 5. Contact & Pilot Onboarding

For pilot activation, ward boundary shapefile integration, or customized council demonstrations, please contact:

**StrataCivic Municipal Solutions**  
**Technical Lead & Project Owner:** NS Sohel  
**Email:** `govtech@stratacivic.in` • `sohel.civictech@gmail.com`  
**Pilot Operations Hub:** Atmakur Municipality, Kurnool District, Andhra Pradesh  
**Code Repository:** `https://github.com/nssohel/CivicFix_AI`
