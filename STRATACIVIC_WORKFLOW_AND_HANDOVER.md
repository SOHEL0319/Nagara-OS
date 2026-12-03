# StrataCivic — Municipal Governance Workflow & Handover Runbook

This runbook provides complete operational guidance for configuring, managing, and handing over the **StrataCivic AI Platform** (Layered Civic Intelligence & Human-Verified Resolution) to municipal authorities.

---

## 1. Environment Architecture & Deployment Modes

StrataCivic features strict fail-closed environment segregation between local controlled pilots and production municipal deployments.

### 1.1 Deployment Modes

| Environment Mode | `CIVICFIX_ENV` | Primary Database | OTP Email Dispatch | Demo Persona Switcher |
| :--- | :--- | :--- | :--- | :--- |
| **Atmakur Controlled Pilot** | `ATMAKUR_DEMO` | `storage/atmakur_demo.db` (read-only reference) | STARTTLS SMTP or Server stdout fallback | Enabled (`/api/auth/demo-login`) |
| **Production Municipal** | `PRODUCTION` | `storage/civicfix.db` | STARTTLS SMTP (Fails closed if unset) | Disabled (HTTP 403 Forbidden) |

### 1.2 Configuration Keys (`.env`)

Configure the following variables in your server root `.env` file (ensure permissions are set to `0600`):

```bash
# Environment Selection
CIVICFIX_ENV=PRODUCTION

# Cryptographic Token Signing Secret (At least 32 random characters)
CIVICFIX_SECRET_KEY=9f83a48e71b2c5d6e3f4a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abc

# CORS Allowed Origins (Comma-separated production domains)
CORS_ALLOWED_ORIGINS=https://civicfix.atmakur.gov.in,https://admin.atmakur.gov.in

# Zero-Cost STARTTLS SMTP Email Configuration (Gmail App Password or Brevo Relay)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=civicfix.operations@gmail.com
SMTP_PASS=abcd efgh ijkl mnop
SMTP_FROM=CivicFix Municipal Operations <no-reply@civicfix.gov.in>

# Optional Brevo Alternative:
# SMTP_HOST=smtp-relay.brevo.com
# SMTP_PORT=587
# SMTP_USER=7e8b9a001@smtp-brevo.com
# SMTP_PASS=your_brevo_smtp_key

# Model & Storage Paths (Defaults are production-ready)
CIVICFIX_MODEL_DIR=models/CivicFix_EXP11_Transfer_V4/weights/best.pt
CIVICFIX_CONFIDENCE_THRESHOLD=0.22
```

---

## 2. 5-Tier Municipal Role-Based Access Control (RBAC)

StrataCivic enforces a 5-tier cryptographic access model ensuring separation of duties and strict auditability.

```
       [ Level 5: Municipal Head & Commissioner ]
                           │
       [ Level 4: Municipal Administrator ]
                           │
       [ Level 3: Triage Reviewer Staff ]
                           │
       [ Level 2: Field Volunteers & Inspectors ]
                           │
       [ Level 1: Residents & Citizens ]
```

### 2.1 Role Responsibilities & Workspaces

1. **Municipal Head & Commissioner (`Role.MUNICIPAL_HEAD` &rarr; `#municipal-head-view`)**
   - **Authority:** Master operational oversight across town wards and mandal revenue villages.
   - **Workforce Management:** Exclusive authority to onboard new staff/volunteers, update assigned wards, change active status (`ACTIVE`, `INACTIVE`, `SUSPENDED`), and monitor staff deployment.
   - **Dispatch & KPIs:** Cross-ward hazard density analysis, volunteer dispatch coordination, and escalation triage.
2. **Municipal Administrator (`Role.ADMINISTRATOR` &rarr; `#admin-view`)**
   - **Authority:** System governance, infrastructure diagnostics, and audit trail oversight.
   - **Features:** Comprehensive security logs, raw citizen upload inspection, database synchronization, and model checkpoint telemetry.
3. **Triage Reviewer Staff (`Role.REVIEWER` &rarr; `#reviewer-view`)**
   - **Authority:** Advisory detection verification and lifecycle state machine transitions.
   - **Features:** Pothole / Waste overflow classification verification, severity adjustment, duplicate report linking, and priority override.
4. **Field Volunteer & Inspector (`Role.VOLUNTEER` &rarr; `#volunteer-view`)**
   - **Authority:** Ground verification and on-site task completion.
   - **Features:** Claiming assigned issues in target wards, logging field verification notes, and uploading before/after completion photos.
5. **Resident / Citizen (`Role.RESIDENT` / `Role.CITIZEN` &rarr; `#citizen-view`)**
   - **Authority:** Guided civic reporting and status tracking.
   - **Features:** Camera/photo upload, automated road hazard and refuse detection, GPS geolocation extraction, issue status tracker, and CSAT rating submission.

---

## 3. Municipal Handover Procedure

To transition StrataCivic from evaluation testing to official municipal custody, follow this 3-step procedure:

### Step 1: Update the Centralized Role Mapping

Edit the single source-of-truth dictionary `UNIVERSAL_ROLE_EMAIL_MAP` in `core/auth.py`:

```python
UNIVERSAL_ROLE_EMAIL_MAP: Dict[str, Dict[str, Any]] = {
    "commissioner@atmakur.gov.in": {
        "role": Role.MUNICIPAL_HEAD,
        "redirect_view": "municipal-head-view",
        "display_name": "Municipal Commissioner",
        "role_name": "MUNICIPAL_HEAD"
    },
    "itadmin@atmakur.gov.in": {
        "role": Role.ADMINISTRATOR,
        "redirect_view": "admin-view",
        "display_name": "Municipal IT Administrator",
        "role_name": "ADMIN"
    },
    "chiefreviewer@atmakur.gov.in": {
        "role": Role.REVIEWER,
        "redirect_view": "reviewer-view",
        "display_name": "Chief Triage Officer",
        "role_name": "REVIEWER"
    },
    "volunteerlead@atmakur.gov.in": {
        "role": Role.VOLUNTEER,
        "redirect_view": "volunteer-view",
        "display_name": "Volunteer Operations Lead",
        "role_name": "VOLUNTEER"
    }
}
```

### Step 2: Onboard Municipal Staff via Dashboard

The Municipal Head (logged in via the configured commissioner email) can onboard all inspectors, ward officers, and field volunteers directly from `#municipal-head-view`:
1. Navigate to the **Municipal Workforce Directory** card.
2. Click **+ Onboard Workforce / Volunteer**.
3. Fill in Full Name, Official Email, Phone, Role (`Admin Staff`, `Reviewer Staff`, or `Field Volunteer`), and Assigned Ward/Village.
4. Click **Onboard Personnel &rarr;**.
5. Once onboarded, the employee's email is instantly mapped on the Universal Login Gate.

### Step 3: Zero-Password Email OTP Access

No passwords are ever created or emailed to employees:
1. Staff members and citizens visit the StrataCivic portal.
2. Enter their email address on the Universal Sign-In modal.
3. A confidential, single-use 6-digit OTP code is dispatched via STARTTLS SMTP.
4. Upon entering the 6-digit code, StrataCivic resolves their assigned role and lands them directly into their authorized dashboard.
5. Any citizen with an unlisted email is automatically provisioned a verified Citizen session.

---

## 4. Pre-Deployment Verification Checklist

Before releasing any municipal deployment to production, run the verification checklist below to ensure zero regressions:

### 4.1 Automated Test Suite Verification

Run the full automated test suite (must report 0 failures and 0 errors across 290+ tests):

```powershell
$env:CIVICFIX_ENV="ATMAKUR_DEMO"
.venv\Scripts\python -m unittest discover -s tests -p "test_*.py"
```

### 4.2 Cryptographic Invariant Integrity Check

Verify all 6 reference baselines remain bit-for-bit invariant:

```powershell
Get-FileHash storage/civicfix.db, storage/atmakur_demo.db, models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt, models/CivicFix_EXP11_Transfer_V4/weights/best.pt, dataset/CivicFix_V2/test/images/real_pothole_001.jpg, dataset/CivicFix_V2/test/labels/real_pothole_001.txt -Algorithm SHA256 | Select-Object Path, Hash
```

Expected Hashes:
- `storage/civicfix.db`: `af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057`
- `storage/atmakur_demo.db`: `a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1`
- `models/.../EXP04.../best.pt`: `3012732b1683ab87146e6e742d565b49d7818ac992d72660b1ae9916ed6f33c0`
- `models/.../EXP11_V4.../best.pt`: `8541b53acff1d8df78fab1b605cf7d3f86d29fe2a27cedb20bbefeb51dbf0aa2`
- `dataset/.../real_pothole_001.jpg`: `e7c8ef98087a1f67f742933eb2238afff18b68643b36c9d2094142337f0fd196`
- `dataset/.../real_pothole_001.txt`: `149765044a3e0d1b18d485025e386de053e489f48b785a1351f39bc507ec8a62`

### 4.3 Security & Zero-Trust Checks

- [x] Security headers (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(self), geolocation=(self), microphone=()`) verified.
- [x] `Cache-Control: no-store` active on `/api/auth/*` and `/api/admin/*`.
- [x] Sliding-window rate limiting active on `/api/auth/request-otp` and `/api/auth/verify-otp`.
- [x] Audit logs redact email addresses (`s***@gmail.com`).
- [x] Production mode rejects demo shortcuts (`/api/auth/demo-login` returns 403).
