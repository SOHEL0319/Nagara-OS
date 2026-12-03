"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
INDEPENDENT QUALITY ASSURANCE (QA) SYSTEM CONFIGURATION
"""

import os
from pathlib import Path

# Base Paths
WORKSPACE_ROOT = Path(r"C:\CivicFix_AI").resolve()
EXP11_ROOT = WORKSPACE_ROOT / "EXP11_RealWorld_Domain_Adaptation"
C6_ROOT = EXP11_ROOT / "C6_Independent_QA"

# External Data & Storage Assets
C5_DATABASE_PATH = WORKSPACE_ROOT / "label_studio_data_real" / "label_studio.sqlite3"
# SQLite URI for strictly read-only connections
C5_DATABASE_READONLY_URI = f"file:{C5_DATABASE_PATH.as_posix()}?mode=ro"

IMAGES_DIR = EXP11_ROOT / "annotation" / "phase9" / "images"
PREVIEWS_DIR = EXP11_ROOT / "annotation" / "phase9" / "previews"
QUARANTINE_LABELS_DIR = EXP11_ROOT / "annotation" / "phase9" / "labels"
PRODUCTION_CHECKPOINT_PATH = WORKSPACE_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"

# C6 QA Storage (Supports isolated test database via environment variable)
DEFAULT_C6_DATABASE_PATH = C6_ROOT / "database" / "c6_qa.sqlite3"
C6_SCHEMA_PATH = C6_ROOT / "database" / "c6_qa_schema.sql"
TEST_DATABASE_PATH = C6_ROOT / "tests" / "test_c6_qa.sqlite3"

def get_c6_database_path() -> Path:
    """Returns active C6 database path, honoring test overrides."""
    env_override = os.environ.get("C6_DATABASE_PATH")
    if env_override:
        return Path(env_override).resolve()
    return DEFAULT_C6_DATABASE_PATH

C6_DATABASE_PATH = get_c6_database_path()

LEDGER_TEMPLATE_PATH = EXP11_ROOT / "reports" / "c6_independent_qa_preparation_20261111" / "C6_INDEPENDENT_QA_REVIEW_LEDGER_TEMPLATE.csv"
EXPORTS_DIR = C6_ROOT / "exports"
EVIDENCE_DIR = C6_ROOT / "evidence"
LOGS_DIR = C6_ROOT / "logs"
FRONTEND_DIR = C6_ROOT / "frontend"
REPORTS_DIR = C6_ROOT / "reports"

# Network & Server Settings
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8095
LABEL_STUDIO_URL = "http://127.0.0.1:8090"

# C5 Baseline Verification Values
BASELINE_TASK_COUNT = 85
BASELINE_BOX_COUNT = 163
BASELINE_QUEUE_A_COUNT = 23
BASELINE_QUEUE_B_COUNT = 62
PRIMARY_CLASS_LABEL = "pothole"
STANDARD_IMAGE_WIDTH = 3000
STANDARD_IMAGE_HEIGHT = 4000

# Reviewer Governance & Independence Rules
# User IDs 2 and 3 are the C5 first-pass human annotators and are strictly prohibited
DISALLOWED_REVIEWER_USER_IDS = [2, 3]
DISALLOWED_REVIEWER_USERNAMES = [
    "annotator_user_2",
    "annotator_user_3",
    "sohelns1786",
    "sohel1786"
]
DISALLOWED_REVIEWER_EMAILS = [
    "sohelns1786@gmail.com",
    "sohel1786@gmail.com"
]

# Namespace disambiguation: C6 Reviewer IDs start at 1000
C6_REVIEWER_ID_START = 1000

# Decision Taxonomy
VALID_BOX_DECISIONS = ["PASS", "FAIL", "NEEDS_REVIEW"]
VALID_TASK_DECISIONS = ["PASS", "FAIL", "NEEDS_REVIEW"]

VALID_NON_PASS_REASONS = [
    "FALSE_POSITIVE_NON_DEFECT",
    "IMPRECISE_GEOMETRY",
    "DUPLICATE_DETECTION",
    "OMITTED_DEFECT_DETECTED",
    "AMBIGUOUS_VISUAL_EVIDENCE",
    "INCORRECT_LABEL",
    "OTHER"
]
