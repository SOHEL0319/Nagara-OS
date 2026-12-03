# CIVICFIX AI — EXP11 PHASE 9.2.1-C6
# INDEPENDENT QA SYSTEM LAUNCH & OPERATIONS GUIDE

---

## 1. Prerequisites

- Python 3.12 Virtual Environment: `C:\CivicFix_AI\.venv\Scripts\python.exe`
- Dedicated C6 Loopback Port: `127.0.0.1:8095`
- Label Studio Real Server (Optional for cross-referencing): `127.0.0.1:8090`

---

## 2. Launch Commands

### Standard Python Launch:
```powershell
& "C:\CivicFix_AI\.venv\Scripts\python.exe" "C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA\backend\app.py"
```

### Uvicorn CLI Launch:
```powershell
cd C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA
& "C:\CivicFix_AI\.venv\Scripts\python.exe" -m uvicorn backend.app:app --host 127.0.0.1 --port 8095 --reload
```

---

## 3. Web Access URLs

- **Primary QA Application:** `http://127.0.0.1:8095`
- **Interactive OpenAPI Documentation:** `http://127.0.0.1:8095/docs`
- **System Health Endpoint:** `http://127.0.0.1:8095/api/system/health`
- **Governance Audit Endpoint:** `http://127.0.0.1:8095/api/system/governance`
- **Direct Review Ledger Download (CSV):** `http://127.0.0.1:8095/api/reports/ledger/csv`
- **Full Review Ledger (JSON):** `http://127.0.0.1:8095/api/reports/ledger/json`

---

## 4. Automated Verification Test Suite

To run the complete automated test suite (21 unit and integration tests):
```powershell
& "C:\CivicFix_AI\.venv\Scripts\python.exe" "C:\CivicFix_AI\EXP11_RealWorld_Domain_Adaptation\C6_Independent_QA\tests\run_all_tests.py"
```
Expected output: `Ran 21 tests ... OK` with Status `SUCCESS`.

