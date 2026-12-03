"""
CivicFix AI — EXP11-03 Dataset Build Harness Configuration
Safety constraints, path guardrails, and validation thresholds.
"""

from pathlib import Path
from typing import Dict, Set

# Repository and Harness Roots
REPO_ROOT = Path("C:/CivicFix_AI").resolve()
HARNESS_ROOT = (REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "EXP11_03_Dataset_Build_Harness").resolve()

# Isolated working directories
FIXTURES_DIR = HARNESS_ROOT / "fixtures"
STAGING_DIR = HARNESS_ROOT / "staging"
OUTPUT_DIR = HARNESS_ROOT / "synthetic_dataset"
REPORTS_DIR = HARNESS_ROOT / "reports"
GLOBAL_REPORTS_DIR = REPO_ROOT / "reports" / "EXP11_03"

# Protected Paths (Strictly Read-Only / Never Write Targets)
PROTECTED_PATHS: Set[Path] = {
    # Production Model Weights
    (REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt").resolve(),
    (REPO_ROOT / "models" / "CivicFix_Enhanced_EXP01" / "weights" / "best.pt").resolve(),
    (REPO_ROOT / "models").resolve(),
    
    # Production and Campaign Databases
    (REPO_ROOT / "storage" / "civicfix.db").resolve(),
    (REPO_ROOT / "label_studio_data_real" / "label_studio.sqlite3").resolve(),
    (REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "C6_Independent_QA" / "database" / "c6_qa.sqlite3").resolve(),
    
    # Production Vector Indexes
    (REPO_ROOT / "storage" / "rag_index" / "embeddings.npy").resolve(),
    (REPO_ROOT / "storage" / "rag_index").resolve(),
    
    # Quarantined Phase 9 Labels
    (REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "annotation" / "phase9" / "labels").resolve(),
    
    # Production Dataset Directories
    (REPO_ROOT / "dataset" / "CivicFix_V1").resolve(),
    (REPO_ROOT / "dataset" / "CivicFix_V2").resolve(),
    (REPO_ROOT / "dataset" / "CivicFix_EXP03_Clean").resolve(),
    (REPO_ROOT / "dataset" / "CivicFix_V3_RealWorld").resolve(),
    (REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "dataset").resolve(),
    
    # Sealed Holdout Directories
    (REPO_ROOT / "dataset" / "CivicFix_V2" / "test").resolve(),
    (REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "sealed_holdout").resolve(),
}

# Protected Holdout Hashes (Must never enter training / validation splits)
PROTECTED_HOLDOUT_HASHES: Dict[str, str] = {
    "E7C8EF98087A1F67F742933EB2238AFFF18B68643B36C9D2094142337F0FD196": "Permanent Holdout real_pothole_001.jpg",
    "149765044A3E0D1B18D485025E386DE053E489F48B785A1351F39BC507EC8A62": "Permanent Holdout real_pothole_001.txt",
    "C0F9FDE0133F9908894BB2A6EDA48983D9CA6E2524D07E9D20282AB81ED70DB1": "Citizen Upload Scan scan_c359accb3b52.png",
    "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0": "Production EXP04 Model best.pt",
    "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057": "Production SQLite Database civicfix.db",
    "EA47F220E9A4F1B69658A6A96708B55668CA8D6C8B9816C0E800887CB295BA3E": "C5 Campaign Database label_studio.sqlite3",
    "E679976802C86F9747CA18743C9EEA7E9AA4B9DBF53DF0DFE70F91B5333ED243": "C6 QA Database c6_qa.sqlite3",
    "EEBF5EC213A0E9E7A109B5BCE518A2915314722461B5D4429E27F09339DC26A2": "Production RAG Index embeddings.npy"
}

# Image & Annotation Standards
ALLOWED_IMAGE_EXTENSIONS: Set[str] = {".jpg", ".jpeg", ".png"}
TARGET_CLASS_ID: int = 0
TARGET_CLASS_NAME: str = "pothole"

# Coordinate & Bounding Box Rules
MIN_BOX_DIMENSION: float = 0.005      # 0.5% minimum width and height
MIN_BOX_AREA: float = 0.00005         # 0.005% of frame
COORDINATE_PRECISION: int = 6

# Scale Buckets (COCO Normalized Standards)
SCALE_BUCKET_SMALL: float = 0.005     # Area < 0.005 (~32x32 at 640x640)
SCALE_BUCKET_MEDIUM: float = 0.05    # 0.005 <= Area < 0.05
# Large: Area >= 0.05

# Split Configuration (Project Owner Approved: 80% Train, 20% Val; Canonical Test Separate)
SPLIT_RATIOS: Dict[str, float] = {
    "train": 0.80,
    "val": 0.20
}

# Clean-Road Negative Sampling Targets (Project Owner Approved: 10%–15%)
MIN_NEGATIVE_RATIO: float = 0.10      # 10% minimum verified clean-road negatives
MAX_NEGATIVE_RATIO: float = 0.15      # 15% maximum verified clean-road negatives

