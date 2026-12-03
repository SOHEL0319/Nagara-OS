# StrataCivic Workspace Execution Rules

## 1. Environment & Test Execution (Zero-Hang Policy)
- **Mandatory Environment Variable:** Always set `$env:CIVICFIX_ENV="ATMAKUR_DEMO"` (or `"PRODUCTION"` when explicitly requested) before importing `civicfix_service.api` or running tests. Never use `"DEVELOPMENT"` or `"test"`.
- **No Foreground Servers:** Never start `uvicorn`, `fastapi dev`, or Gradio servers inside agent terminal tasks. Always test HTTP endpoints in-process using `fastapi.testclient.TestClient`.
- **Single-Pass Test Runs:** Run targeted test modules first (`.venv\Scripts\python -m unittest tests.<module>`), then run the full regression suite once at the end:
  `powershell -Command '$env:CIVICFIX_ENV="ATMAKUR_DEMO"; .venv\Scripts\python -m unittest discover -s tests -p "test_*.py"'`
- **No Orphan Temp Files:** Never create temporary smoke scripts (`test_*_smoke.py`) in the project root. If a temporary script is ever needed, delete it before finishing.

## 2. File Reading & Editing Efficiency
- **Read Full Context Blocks:** Read complete target functions or 150–250 line blocks in a single tool call instead of slicing files into 25–40 line chunks.
- **Exclude Virtual Environments & Caches:** Always exclude `.venv`, `.venv-labelstudio`, `__pycache__`, and `storage` when grepping or searching files.
- **Batch Edits Before Verification:** Complete all planned edits across `civicfix_service/api.py`, `static/app.js`, and `index.html` before running syntax (`node -c static/app.js`) and `unittest` checks.

## 3. StrataCivic Security & Asset Invariance Guardrails
- **Protected Assets (Read-Only):** Never modify or overwrite `storage/civicfix.db`, `storage/atmakur_demo.db`, `models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt`, or sealed holdout fixtures (`real_pothole_001.*`).
- **Path & RBAC Contracts:**
  - Preserve `@require_permission(Permission.RAW_UPLOADS_VIEW)` on `GET /storage/uploads/{filename}` (SEC-03) and keep `"insufficient"` in HTTP 403 `detail` messages.
  - Validate Windows NTFS junctions/reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`) before resolving targets in `core/fs_security.py`.
  - Normalize all stored media paths to forward slashes (`/`).

## 4. Fast Sandbox Execution & Zero-Hang Policy
- **Default to Standard Sandbox Mode:** Run all read, edit, syntax check, and test commands with `BypassSandbox: false` to eliminate manual UI approval dialogs.
- **Bypass PowerShell Profile Check:** Always invoke PowerShell with `-NoProfile` (`powershell -NoProfile -Command ...`) or use `cmd /c` to prevent OneDrive profile stalls (`Microsoft.PowerShell_profile.ps1`).
- **Targeted Unit Tests Only:** Run single targeted test modules (e.g. `tests.test_r05_resident_reporting_workflow`) instead of full `unittest discover` across all tests.
- **Zero Background Tasks & Servers:** Never spawn background tasks or long-running servers (`uvicorn`, Gradio) inside agent terminal commands. Every command must finish synchronously in under 15 seconds.

