"""
CivicFix AI — EXP11-03 Safety Guard & Sandbox Enforcement
Guarantees zero writes outside sandbox, protects baseline models/databases, and blocks holdout contamination.
"""

import hashlib
from pathlib import Path
from typing import List, Optional
from ..config import (
    REPO_ROOT,
    HARNESS_ROOT,
    PROTECTED_PATHS,
    PROTECTED_HOLDOUT_HASHES,
)
from ..models import ValidationIssue, IssueSeverity


class SafetyViolationError(RuntimeError):
    """Raised when an operation attempts to breach the sandbox or touch protected assets."""
    pass


class SafetyGuard:
    """Enforces execution boundaries, path isolation, and cryptographic freeze on production assets."""

    def __init__(self, sandbox_root: Optional[Path] = None):
        self.sandbox_root = (sandbox_root or HARNESS_ROOT).resolve()

    def enforce_synthetic_mode(self, synthetic_only: bool) -> None:
        """Enforces that the execution has explicitly declared synthetic-only mode."""
        if not synthetic_only:
            raise SafetyViolationError(
                "GOVERNANCE VIOLATION: Execution blocked. Task 2 requires explicit '--synthetic-only' flag. "
                "Real data export and training remain strictly prohibited until C6 QA sign-off."
            )

    def validate_target_path(self, target_path: Path) -> List[ValidationIssue]:
        """Validates that target directory is strictly contained within the harness sandbox."""
        issues: List[ValidationIssue] = []
        resolved = target_path.resolve()

        # 1. Path traversal / containment check
        try:
            resolved.relative_to(self.sandbox_root)
        except ValueError:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="SAFETY_SANDBOX_BREACH",
                message=f"Target path '{target_path}' lies outside harness sandbox '{self.sandbox_root}'.",
                target=str(target_path)
            ))
            return issues

        # 2. Explicit protected path collision check
        for protected in PROTECTED_PATHS:
            if resolved == protected or protected in resolved.parents:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="SAFETY_PROTECTED_PATH_COLLISION",
                    message=f"Target path '{target_path}' collides with protected production path '{protected}'.",
                    target=str(target_path)
                ))

        return issues

    def screen_file_hash(self, file_hash: str, filename: str) -> Optional[ValidationIssue]:
        """Screens a file SHA-256 against the protected holdout database."""
        h_upper = file_hash.upper()
        if h_upper in PROTECTED_HOLDOUT_HASHES:
            holdout_desc = PROTECTED_HOLDOUT_HASHES[h_upper]
            return ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="SAFETY_HOLDOUT_COLLISION",
                message=f"Contamination detected! File '{filename}' matches protected asset: {holdout_desc}.",
                target=filename,
                details={"matched_hash": h_upper, "description": holdout_desc}
            )
        return None

    def verify_quarantine_integrity(self) -> List[ValidationIssue]:
        """Verifies that the 85 canonical Phase 9 YOLO labels remain untouched at strictly 0 bytes."""
        issues: List[ValidationIssue] = []
        quarantine_dir = REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "annotation" / "phase9" / "labels"
        
        if not quarantine_dir.is_dir():
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="SAFETY_QUARANTINE_MISSING",
                message=f"Quarantine directory missing: {quarantine_dir}",
                target=str(quarantine_dir)
            ))
            return issues

        label_files = list(quarantine_dir.glob("*.txt"))
        if len(label_files) != 85:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="SAFETY_QUARANTINE_FILE_COUNT",
                message=f"Expected exactly 85 quarantined label files, found {len(label_files)}.",
                target=str(quarantine_dir)
            ))

        non_zero = [f.name for f in label_files if f.stat().st_size != 0]
        if non_zero:
            issues.append(ValidationIssue(
                severity=IssueSeverity.ERROR,
                category="SAFETY_QUARANTINE_BREACH",
                message=f"Quarantine breach! Found {len(non_zero)} non-zero label files: {non_zero[:5]}",
                target=str(quarantine_dir),
                details={"violating_files": non_zero}
            ) )

        return issues

    def verify_production_assets(self) -> List[ValidationIssue]:
        """Verifies cryptographic hashes of all protected databases, models, and indexes."""
        issues: List[ValidationIssue] = []
        assets_to_check = {
            "EXP04_MODEL": (
                REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt",
                "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"
            ),
            "PRODUCTION_DB": (
                REPO_ROOT / "storage" / "civicfix.db",
                "AF494CCD26A4A987A068B5C3272048D6C33CDD3E6EEB3CCDC6840869FBC32057"
            ),
            "C5_CAMPAIGN_DB": (
                REPO_ROOT / "label_studio_data_real" / "label_studio.sqlite3",
                "EA47F220E9A4F1B69658A6A96708B55668CA8D6C8B9816C0E800887CB295BA3E"
            ),
            "C6_QA_DB": (
                REPO_ROOT / "EXP11_RealWorld_Domain_Adaptation" / "C6_Independent_QA" / "database" / "c6_qa.sqlite3",
                "E679976802C86F9747CA18743C9EEA7E9AA4B9DBF53DF0DFE70F91B5333ED243"
            ),
            "PRODUCTION_RAG_INDEX": (
                REPO_ROOT / "storage" / "rag_index" / "embeddings.npy",
                "EEBF5EC213A0E9E7A109B5BCE518A2915314722461B5D4429E27F09339DC26A2"
            )
        }

        for name, (path, expected_hash) in assets_to_check.items():
            if not path.is_file():
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="SAFETY_ASSET_MISSING",
                    message=f"Protected asset '{name}' is missing at: {path}",
                    target=str(path)
                ))
                continue
            
            h = hashlib.sha256()
            with open(path, "rb") as f:
                while chunk := f.read(65536):
                    h.update(chunk)
            actual_hash = h.hexdigest().upper()

            if actual_hash != expected_hash:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    category="SAFETY_ASSET_MUTATION",
                    message=f"CRITICAL: Protected asset '{name}' has mutated! Expected {expected_hash}, got {actual_hash}.",
                    target=str(path),
                    details={"expected": expected_hash, "actual": actual_hash}
                ))

        return issues

