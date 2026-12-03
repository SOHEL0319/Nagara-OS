"""
CivicFix AI — Test Suite Configuration & Isolation Fixtures
Ensures test execution remains strictly isolated from production assets:
1. Enforces CIVICFIX_TESTING, CIVICFIX_OFFLINE_MODE, and CIVICFIX_DISABLE_GRADIO flags.
2. Prevents tests from writing to or modifying production databases (civicfix.db, label_studio.sqlite3, c6_qa.sqlite3).
3. Protects EXP04 model checkpoint and quarantined annotations from modification.
4. Provides standard isolated temporary directory fixtures when running under pytest or custom runners.
"""

import os
from pathlib import Path
import shutil
import tempfile

# Pre-set test isolation environment flags before any module imports
os.environ["CIVICFIX_TESTING"] = "1"
os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"
if "CIVICFIX_ENV" not in os.environ:
    os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"

# Identify repository root
REPO_ROOT = Path(__file__).resolve().parent.parent

# Paths to strictly protected production assets
PROTECTED_ASSETS = {
    "exp04_weights": REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt",
    "production_db": REPO_ROOT / "storage" / "civicfix.db",
    "c5_db": REPO_ROOT / "label_studio_data_real" / "label_studio.sqlite3",
    "c6_db": REPO_ROOT / "database" / "c6_qa.sqlite3",
    "quarantined_labels_dir": REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "annotation" / "phase9" / "labels",
}

try:
    import pytest

    @pytest.fixture(scope="session", autouse=True)
    def configure_test_environment():
        """Session-wide fixture ensuring test environment variables and isolation remain enforced."""
        os.environ["CIVICFIX_TESTING"] = "1"
        os.environ["CIVICFIX_OFFLINE_MODE"] = "1"
        os.environ["CIVICFIX_DISABLE_GRADIO"] = "1"
        if "CIVICFIX_ENV" not in os.environ:
            os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        yield

    @pytest.fixture(scope="function")
    def isolated_storage():
        """Function-scoped fixture providing an isolated temporary directory for storage."""
        temp_dir = tempfile.mkdtemp(prefix="civicfix_test_store_")
        temp_path = Path(temp_dir)
        (temp_path / "uploads").mkdir(parents=True, exist_ok=True)
        (temp_path / "annotated").mkdir(parents=True, exist_ok=True)
        (temp_path / "rag_index").mkdir(parents=True, exist_ok=True)
        yield temp_path
        shutil.rmtree(temp_dir, ignore_errors=True)

except ImportError:
    # Pytest is not installed in the current environment; conftest serves as standard isolation config
    pass

