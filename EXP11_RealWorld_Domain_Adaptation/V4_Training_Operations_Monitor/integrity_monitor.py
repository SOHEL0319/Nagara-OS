"""
CIVICFIX AI — EXP11 V4 TRAINING OPERATIONS MONITOR
INTEGRITY MONITOR MODULE
Strictly read-only cryptographic verification of model checkpoints and configurations.
ZERO WRITE OPERATIONS.
"""

import hashlib
from pathlib import Path
from typing import Dict, Any, Optional

from config import (
    EXP04_CHECKPOINT_PATH,
    EXP04_CHECKPOINT_SHA256,
    PROTECTED_BASELINES,
    QUARANTINE_LABELS_DIR,
    EXPECTED_QUARANTINE_LABEL_COUNT,
    WORKSPACE_ROOT
)


class CheckpointIntegrityError(Exception):
    """Raised when checkpoint hash does not match expected baseline."""
    pass


class ConfigurationIntegrityError(Exception):
    """Raised when training configuration file hash does not match expected baseline."""
    pass


class IntegrityMonitor:
    """Verifies file hashes using SHA-256 in read-only binary chunked mode."""

    @staticmethod
    def compute_sha256(file_path: Path) -> str:
        """Computes SHA-256 hex digest strictly in read-only mode."""
        if not file_path.is_file():
            raise FileNotFoundError(f"File not found for hash calculation: {file_path}")

        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest().upper()

    def check_exp04_checkpoint(self, checkpoint_path: Optional[Path] = None, expected_sha256: Optional[str] = None) -> Dict[str, Any]:
        """
        Verifies EXP04 production checkpoint integrity.
        Supports custom path/hash for synthetic testing.
        """
        target = checkpoint_path or EXP04_CHECKPOINT_PATH
        expected = (expected_sha256 or EXP04_CHECKPOINT_SHA256).upper()

        if not target.is_file():
            return {
                "asset": "EXP04_CHECKPOINT",
                "path": str(target),
                "status": "MISSING",
                "expected_sha256": expected,
                "actual_sha256": "NONE",
                "verified": False
            }

        actual = self.compute_sha256(target)
        verified = (actual == expected)

        return {
            "asset": "EXP04_CHECKPOINT",
            "path": str(target),
            "status": "VALID" if verified else "HASH_MISMATCH",
            "expected_sha256": expected,
            "actual_sha256": actual,
            "size_bytes": target.stat().st_size,
            "verified": verified
        }

    def check_configuration_file(self, config_path: Path, expected_sha256: str) -> Dict[str, Any]:
        """Verifies training configuration file integrity."""
        expected = expected_sha256.upper()
        if not config_path.is_file():
            return {
                "asset": "TRAINING_CONFIGURATION",
                "path": str(config_path),
                "status": "MISSING",
                "expected_sha256": expected,
                "actual_sha256": "NONE",
                "verified": False
            }

        actual = self.compute_sha256(config_path)
        verified = (actual == expected)

        return {
            "asset": "TRAINING_CONFIGURATION",
            "path": str(config_path),
            "status": "VALID" if verified else "HASH_MISMATCH",
            "expected_sha256": expected,
            "actual_sha256": actual,
            "size_bytes": config_path.stat().st_size,
            "verified": verified
        }

    def check_all_protected_baselines(self) -> Dict[str, Any]:
        """Verifies all production baselines and 85 quarantined labels."""
        results: Dict[str, Any] = {}
        all_ok = True

        for name, data in PROTECTED_BASELINES.items():
            full_path = WORKSPACE_ROOT / data["path"]
            if not full_path.is_file():
                results[name] = {"status": "MISSING", "verified": False}
                all_ok = False
                continue

            actual_sha = self.compute_sha256(full_path)
            expected_sha = data["sha256"]
            match = (actual_sha == expected_sha)
            if not match:
                all_ok = False

            results[name] = {
                "path": data["path"],
                "expected_sha256": expected_sha,
                "actual_sha256": actual_sha,
                "verified": match,
                "status": "VERIFIED_MATCH" if match else "INTEGRITY_MISMATCH"
            }

        # Quarantine labels verification
        quarantine_labels = list(QUARANTINE_LABELS_DIR.glob("*.txt")) if QUARANTINE_LABELS_DIR.is_dir() else []
        quarantine_count = len(quarantine_labels)
        all_zero = all(lf.stat().st_size == 0 for lf in quarantine_labels) if quarantine_labels else False
        quarantine_valid = (quarantine_count == EXPECTED_QUARANTINE_LABEL_COUNT and all_zero)

        if not quarantine_valid:
            all_ok = False

        results["Phase 9 Quarantined Labels"] = {
            "path": str(QUARANTINE_LABELS_DIR),
            "count": quarantine_count,
            "expected_count": EXPECTED_QUARANTINE_LABEL_COUNT,
            "all_strictly_zero_bytes": all_zero,
            "verified": quarantine_valid,
            "status": "STRICT_QUARANTINE_PRESERVED" if quarantine_valid else "QUARANTINE_BREACH"
        }

        return {
            "all_protected_assets_verified": all_ok,
            "details": results
        }

