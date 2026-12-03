# CivicFix AI — Deployment & Operations Guide
**Document ID:** `DEPLOY-CIVICFIX-2026-10-04`  
**Platform Version:** 2.0.0  
**Runtime:** Python 3.12+ (64-bit) | PyTorch 2.11 (CUDA 12.8 or CPU)  
**Server Gateway:** FastAPI + Uvicorn ASGI Server  

---

## 1. Prerequisites & Environment Setup

### 1.1 Hardware Specifications
- **GPU (Recommended for Real-Time Inference):** NVIDIA GeForce RTX 4050 / RTX 3060 / T4 / A10 with $\ge 4\text{ GB}$ VRAM.
- **CPU (Supported for Low-Volume / Testing):** 4+ Cores (x86_64).
- **RAM:** Minimum 8 GB (16 GB recommended for concurrent operations).
- **Disk:** $\ge 20\text{ GB}$ SSD storage for model weights, dataset partitions, and image storage.

### 1.2 Clean Installation Procedure
To set up a fresh developer or production environment from a clean clone:

```powershell
# 1. Clone repository and navigate to workspace root
cd /path/to/CivicFix_AI

# 2. Create clean Python 3.12 virtual environment
python -m venv .venv

# 3. Activate virtual environment
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

# 4. Install PyTorch with appropriate compute target
# For CUDA 12.8 GPU acceleration:
pip install torch==2.11.0 torchvision==0.26.0 --extra-index-url https://download.pytorch.org/whl/cu128
# Or for CPU-only deployment:
# pip install torch==2.11.0 torchvision==0.26.0 --extra-index-url https://download.pytorch.org/whl/cpu

# 5. Install all production dependencies
pip install -r requirements.txt
```

### 1.3 Model Weight Provisioning
Model weights (`best.pt`) are omitted from Git tracking due to size and governance constraints. Before launching the API server, provision model weights through one of the following methods:

1. **Default Local Location:**  
   Place the validated model checkpoint at:
   `models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt`
2. **Environment Variable Override:**  
   Point `CIVICFIX_MODEL_PATH` to any accessible location:
   ```powershell
   $env:CIVICFIX_MODEL_PATH = "C:\models\civicfix_best.pt"
   ```
3. **Training from Scratch / Transfer Pipeline:**  
   Train the canonical model using the zero-leakage pipeline:
   ```powershell
   python tools/train_exp04.py
   ```

*Note: If the server starts and the model file is not found, the service aborts with a clear, sanitized error message identifying the missing path and prompting for configuration.*

---

## 2. Configuration & Environment Variables

All path and security configurations support environment-variable overrides with safe local defaults:

| Variable | Description | Default |
| :--- | :--- | :--- |
| `CIVICFIX_MODEL_PATH` | Absolute or relative path to YOLO checkpoint | `<root>/models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt` |
| `CIVICFIX_STORAGE_DIR` | Root directory for SQLite DB, uploads, and annotated images | `<root>/storage` |
| `CIVICFIX_DB_PATH` | Path to primary SQLite database file | `<CIVICFIX_STORAGE_DIR>/civicfix.db` |
| `CIVICFIX_HARD_NEGATIVES_DIR` | Directory for mined false-positive samples and metadata | `<root>/hard_negatives` |
| `CIVICFIX_SECRET_KEY` | HMAC signing secret for authentication bearer tokens | Auto-generated 256-bit secret stored in `storage/.auth_secret` |
| `CIVICFIX_ADMIN_PASSWORD` | Initial password for `admin` role account | Auto-generated on first boot and hashed with PBKDF2 |
| `CIVICFIX_STAFF_PASSWORD` | Initial password for `inspector` role account | Auto-generated on first boot and hashed with PBKDF2 |
| `CORS_ALLOWED_ORIGINS` | Comma-separated list of permitted CORS origins | `http://127.0.0.1:8000, http://localhost:8000, http://127.0.0.1:7860, http://localhost:7860` |

---

## 3. Starting the CivicFix AI Production Gateway

### 3.1 Running the Server
Launch the production Uvicorn service from the workspace root:

```powershell
# Standard local production server on port 8000
python -m uvicorn civicfix_service.api:app --host 127.0.0.1 --port 8000 --workers 1
```

*(Note: Use `--workers 1` when utilizing in-memory GPU model singletons to avoid duplicating multi-gigabyte VRAM allocations across worker processes).*

### 3.2 Accessing the Web Portal
Once the service is active, navigate to:
- **Web User Interface:** `http://127.0.0.1:8000/`
- **Interactive OpenAPI Documentation:** `http://127.0.0.1:8000/docs`
- **ReDoc Technical Interface:** `http://127.0.0.1:8000/redoc`

---

## 4. Storage & Persistence Layout

All runtime state, uploads, and databases are organized under `<storage_dir>`:

```text
storage/
├── civicfix.db              # SQLite ACID database (reports, history, feedback)
├── .auth_secret             # Git-ignored 256-bit HMAC signing key
├── .credentials.json        # Git-ignored PBKDF2-hashed user accounts
├── uploads/                 # Sanitized uploaded citizen road imagery (staff access only)
└── annotated/               # Visual overlay images with bounding boxes & badges (public)
```

### Database Initialization & Verification
The database schema (`reports`, `status_history`, `user_feedback`) initializes automatically upon first startup if `civicfix.db` does not exist. Verify integrity and table counts:

```powershell
python verify_db.py
```

### Database Backup Protocol
To back up the live report database without stopping the server:

```powershell
sqlite3 storage/civicfix.db ".backup 'backups/civicfix_backup.db'"
```

---

## 5. Production Hardening & Security Best Practices

1. **Reverse Proxy (Nginx / Caddy / Cloudflare Tunnel):**
   - Place Uvicorn behind a reverse proxy to terminate TLS (HTTPS).
   - Configure proxy caching for `/storage/annotated/*` static media assets.
   - Enforce rate-limiting on `/api/scan` (e.g. 30 requests per minute per IP).

2. **Citizen Privacy Guarantees:**
   - Public calls to `/api/reports` and `/api/map/markers` automatically fuzz GPS coordinates to 2 decimal places (~1.1 km) and strip physical street addresses.
   - Raw citizen uploads in `/storage/uploads/` are restricted strictly to authenticated `staff` and `admin` roles.
   - EXIF metadata is stripped from uploaded images before disk persistence.

3. **File Ingestion Guards:**
   - Enforce the 25 MB payload ceiling (`MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024`).
   - Validate file extensions (`.jpg`, `.jpeg`, `.png`, `.webp`).
   - Files are stored with cryptographically random UUIDs (`scan_<uuid>.jpg`), preventing path traversal and name collisions.
   - Images failing quality validation are unlinked immediately.

4. **Monitoring & Health Checks:**
   - `/api/health` reports status for database connectivity, YOLO model singleton liveness, Groq LLM readiness, and RAG retrieval service availability.
   - Returns HTTP 200 when fully operational; returns HTTP 503 (`DEGRADED`) when database or model is unavailable.

---

## 6. Retrieval-Augmented Generation (RAG) Operational Architecture & Deployment

### 6.1 Storage Layout & Ingestion Manifest
The knowledge base and retrieval index operate outside the database to preserve ACID transactional integrity:

```text
knowledge/
├── sources.json             # Manifest with cryptographic SHA-256 hashes and approval statuses
└── docs/                    # Approved Markdown (.md) and text (.txt) policy documents
storage/
└── rag_index/               # Rebuildable vector store (Git-ignored)
    ├── index_metadata.json  # Model name, chunk count, source hashes, and build timestamp
    ├── chunks.json          # Deterministic document chunks with provenance
    └── embeddings.npy       # L2-normalized 384-dimensional ONNX float32 embeddings
```

### 6.2 Embedding Model & Cache Provisioning
- **Engine:** `fastembed` ONNX Runtime (`BAAI/bge-small-en-v1.5`, 384-d, ~35 MB).
- **Execution Target:** CPU-only (zero contention with YOLO GPU VRAM).
- **Model Cache:** Downloaded on first execution or pre-baked in container images via:
  ```powershell
  python tools/rag_admin.py build --dry-run
  ```

### 6.3 Ephemeral vs. Persistent Hosting Considerations
- **Single-Host / Persistent VM:** The index in `storage/rag_index/` persists across application restarts.
- **Container / Serverless (Docker, Cloud Run, ECS):**
  - Ephemeral filesystems wipe `storage/rag_index/` on redeployment.
  - **Best Practice:** Include index generation in the container build pipeline or startup entrypoint:
    ```dockerfile
    RUN python tools/rag_admin.py build --force
    ```
  - Alternatively, mount a persistent volume at `storage/` or point `CIVICFIX_STORAGE_DIR` to shared storage.
- **Multi-Worker Environments:** The index files are opened read-only via memory mapping (`mmap`), allowing multiple Uvicorn workers to safely share the same vector index without locks or concurrency conflicts.

### 6.4 Knowledge Base Administration CLI (`tools/rag_admin.py`)
Inspect, validate, and rebuild the vector store safely:

```powershell
# 1. Inspect health, model readiness, version, and source counts
python tools/rag_admin.py status

# 2. List all registered documents and approval statuses
python tools/rag_admin.py list

# 3. Validate path containment, file extensions, and SHA-256 hashes
python tools/rag_admin.py validate

# 4. Simulate ingestion without modifying disk files (Dry-Run)
python tools/rag_admin.py build --dry-run

# 5. Atomically rebuild the production index from approved sources
python tools/rag_admin.py build --force

# 6. Test semantic retrieval against the active index
python tools/rag_admin.py query "How far should I stand from a pothole?"
```

### 6.5 Safe Rollback and Feature Toggle Protocol
- **Default State:** `CIVICFIX_RAG_ENABLED=false` (RAG is inactive; standard non-RAG chatbot operates).
- **Enabling RAG:** Set `CIVICFIX_RAG_ENABLED=true` in environment variables or `.env`.
- **Immediate Rollback:** Set `CIVICFIX_RAG_ENABLED=false` (or unset the variable). The system immediately returns to standard conversational responses without restarting workers or modifying storage.
- **Calibration:** The production relevance threshold is calibrated to `0.70` (`CIVICFIX_RAG_THRESHOLD=0.70`), yielding 100% recall on answerable queries and 100% abstention on out-of-domain/adversarial probes.

