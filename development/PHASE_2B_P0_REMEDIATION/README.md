# Phase 2B: Controlled P0 Reliability Remediation Workspace

**Root:** `C:\CivicFix_AI\development\PHASE_2B_P0_REMEDIATION\`  
**Purpose:** Isolated development, security hardening, and synthetic validation of P0-DB-01 and P0-SEC-01.

## Workspace Layout
- `source/`: Isolated copies of target modules (`database.py`, `auth.py`, `firebase_auth.py`, `config.py`, `firestore_db.py`).
- `config/`: Safe test configuration (`test_config.py`, `.env.test`) enforcing offline mode and synthetic storage.
- `tests/`: Specialized unit, concurrency, security, and regression test suites.
- `synthetic_data/`: Temporary synthetic databases and fixtures (zero access to production `civicfix.db`).
- `logs/`: Test run output logs.
- `reports/`: Nine mandatory Phase 2B deliverables.
- `manifests/`: Cryptographic SHA-256 change tracking and copy verification manifests.
