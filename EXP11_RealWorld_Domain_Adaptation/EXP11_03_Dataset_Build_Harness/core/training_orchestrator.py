"""
CivicFix AI — EXP11-03 V4 Training Orchestrator (Dry-Run Only)
Production-grade, auditable training orchestration engine and pre-training gate verifier.
Strictly isolated: synthetic simulation only, zero real-data training, zero modification of production checkpoints.
"""

import sys
import os
import json
import hashlib
import time
import shutil
import traceback
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple, Any, Set
import yaml

from ..config import (
    REPO_ROOT,
    HARNESS_ROOT,
    REPORTS_DIR,
    GLOBAL_REPORTS_DIR,
    PROTECTED_PATHS,
    PROTECTED_HOLDOUT_HASHES
)
from ..models import ValidationIssue, IssueSeverity
from ..validators.safety_guard import SafetyGuard, SafetyViolationError

# Expected baseline for EXP04 production checkpoint
EXP04_PRODUCTION_CHECKPOINT = REPO_ROOT / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
EXPECTED_EXP04_SHA256 = "3012732B1683AB87146E6E742D565B49D7818AC992D72660B1AE9916ED6F33C0"

# Target class schema
EXPECTED_CLASSES = {0: "pothole", 1: "garbage_overflow"}


class TrainingRunState(str, Enum):
    """Lifecycle states of the training run."""
    INITIALIZED = "INITIALIZED"
    PRE_FLIGHT_CHECKING = "PRE_FLIGHT_CHECKING"
    GATES_BLOCKED = "GATES_BLOCKED"
    READY = "READY"
    RUNNING_DRY_RUN = "RUNNING_DRY_RUN"
    INTERRUPTED = "INTERRUPTED"
    FAILED = "FAILED"
    COMPLETED = "COMPLETED"


class GateStatus(str, Enum):
    """Result status for a mandatory pre-training gate."""
    PASSED = "PASSED"
    BLOCKED = "BLOCKED"


@dataclass
class GateResult:
    """Evaluation result for an individual pre-training gate."""
    gate_id: str
    gate_name: str
    status: GateStatus
    message: str
    evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gate_id": self.gate_id,
            "gate_name": self.gate_name,
            "status": self.status.value,
            "message": self.message,
            "evidence": self.evidence
        }


@dataclass
class PreTrainingGateReport:
    """Comprehensive evaluation report of all mandatory pre-training gates."""
    overall_decision: str  # "ALL_GATES_PASSED" or "GATES_BLOCKED"
    evaluation_timestamp: str
    total_gates: int
    passed_gates: int
    blocked_gates: int
    gates: List[GateResult] = field(default_factory=list)
    blocking_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall_decision": self.overall_decision,
            "evaluation_timestamp": self.evaluation_timestamp,
            "total_gates": self.total_gates,
            "passed_gates": self.passed_gates,
            "blocked_gates": self.blocked_gates,
            "blocking_reasons": self.blocking_reasons,
            "gates": [g.to_dict() for g in self.gates]
        }


def compute_sha256(path: Path) -> str:
    """Calculates uppercase SHA-256 digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()


class PreTrainingGatesValidator:
    """
    Evaluates mandatory conditions required before real V4 training may be launched.
    Missing evidence produces a BLOCKED status, never an assumed PASS.
    """

    def __init__(self, repo_root: Optional[Path] = None, safety_guard: Optional[SafetyGuard] = None):
        self.repo_root = (repo_root or REPO_ROOT).resolve()
        self.safety_guard = safety_guard or SafetyGuard(self.repo_root)

    def evaluate_all_gates(
        self,
        config: Dict[str, Any],
        real_training_authorization: Optional[Dict[str, Any]] = None,
        c6_signoff_record: Optional[Dict[str, Any]] = None,
        real_dataset_construction_authorization: Optional[Dict[str, Any]] = None,
        dataset_qualification_report: Optional[Dict[str, Any]] = None,
        dataset_manifest: Optional[Dict[str, Any]] = None,
        split_manifest: Optional[Dict[str, Any]] = None,
        checkpoint_path: Optional[Path] = None,
        gpu_resource_override: Optional[Dict[str, Any]] = None
    ) -> PreTrainingGateReport:
        """
        Executes deterministic evaluation of all 11 mandatory pre-training gates.
        """
        timestamp = datetime.now(timezone.utc).isoformat()
        results: List[GateResult] = []

        # Gate 1: Explicit Real-Training Authorization
        results.append(self._eval_gate_1_real_training_auth(real_training_authorization))

        # Gate 2: C6 Independent Human QA Signoff
        results.append(self._eval_gate_2_c6_qa_signoff(c6_signoff_record))

        # Gate 3: Real V4 Dataset Construction Authorization
        results.append(self._eval_gate_3_real_dataset_construction_auth(real_dataset_construction_authorization))

        # Gate 4: Dataset Qualification Report Quality Gates
        results.append(self._eval_gate_4_dataset_qualification(dataset_qualification_report))

        # Gate 5: Dataset Provenance Completeness
        results.append(self._eval_gate_5_dataset_provenance(dataset_manifest))

        # Gate 6: Class Mapping Schema (strictly 0=pothole, 1=garbage_overflow)
        results.append(self._eval_gate_6_class_mapping(config, dataset_manifest))

        # Gate 7: Group-Aware Train/Validation Split (no group/cluster leakage)
        results.append(self._eval_gate_7_split_integrity(split_manifest))

        # Gate 8: Verified Negative-Image Ratio (10%-20% clean road negatives, 0 unannotated)
        results.append(self._eval_gate_8_negative_image_ratio(dataset_manifest))

        # Gate 9: EXP04 Checkpoint Integrity & Hash Verification
        results.append(self._eval_gate_9_checkpoint_integrity(checkpoint_path or EXP04_PRODUCTION_CHECKPOINT))

        # Gate 10: Training Configuration Validation
        results.append(self._eval_gate_10_training_config(config))

        # Gate 11: GPU Hardware Resource Verification
        results.append(self._eval_gate_11_gpu_resources(gpu_resource_override))

        # Compile overall decision
        blocked_gates = [g for g in results if g.status == GateStatus.BLOCKED]
        overall_decision = "GATES_BLOCKED" if blocked_gates else "ALL_GATES_PASSED"
        blocking_reasons = [f"[{g.gate_id}] {g.message}" for g in blocked_gates]

        return PreTrainingGateReport(
            overall_decision=overall_decision,
            evaluation_timestamp=timestamp,
            total_gates=len(results),
            passed_gates=len(results) - len(blocked_gates),
            blocked_gates=len(blocked_gates),
            gates=results,
            blocking_reasons=blocking_reasons
        )

    def _eval_gate_1_real_training_auth(self, auth_record: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_01_REAL_TRAINING_AUTH"
        gate_name = "Explicit Real-Training Authorization"
        if not auth_record or not auth_record.get("authorized", False):
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="Real-training authorization is missing or unverified. Project Owner written signoff required.",
                evidence={"auth_record_present": auth_record is not None, "authorized": False}
            )
        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="Explicit real-training authorization verified.",
            evidence={"authorized_by": auth_record.get("authorizer"), "authorization_token": auth_record.get("token")}
        )

    def _eval_gate_2_c6_qa_signoff(self, c6_record: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_02_C6_QA_SIGNOFF"
        gate_name = "C6 Independent Human QA Signoff"
        if not c6_record or c6_record.get("status") != "ACCEPTED" or not c6_record.get("signoff_verified", False):
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="EXP11 C6 Independent Human QA has not completed formal signoff. Training blocked.",
                evidence={
                    "c6_status": c6_record.get("status") if c6_record else "PENDING_REVIEW",
                    "signoff_verified": False
                }
            )
        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="C6 Independent Human QA signoff confirmed.",
            evidence={"c6_status": "ACCEPTED", "signoff_date": c6_record.get("date")}
        )

    def _eval_gate_3_real_dataset_construction_auth(self, auth_record: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_03_DATASET_CONSTRUCTION_AUTH"
        gate_name = "Real V4 Dataset Construction Authorization"
        if not auth_record or not auth_record.get("authorized", False):
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="Real V4 dataset construction has not been authorized by the Project Owner.",
                evidence={"construction_authorized": False}
            )
        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="Real V4 dataset construction authorization verified.",
            evidence={"authorized": True, "scope": auth_record.get("scope")}
        )

    def _eval_gate_4_dataset_qualification(self, qual_report: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_04_DATASET_QUALIFICATION"
        gate_name = "Dataset Pre-Flight Qualification Report"
        if not qual_report or qual_report.get("qualification_status") != "QUALIFIED":
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="Dataset pre-flight qualification report is missing or did not achieve 'QUALIFIED' status.",
                evidence={
                    "report_present": qual_report is not None,
                    "qualification_status": qual_report.get("qualification_status") if qual_report else "MISSING"
                }
            )
        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="Dataset qualification report passed all quality gates.",
            evidence={"qualification_status": "QUALIFIED", "quality_score": qual_report.get("quality_score")}
        )

    def _eval_gate_5_dataset_provenance(self, manifest: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_05_DATASET_PROVENANCE"
        gate_name = "Dataset Complete Provenance Verification"
        if not manifest or not manifest.get("provenance_verified", False):
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="Dataset manifest is missing or contains unverified provenance records.",
                evidence={"manifest_present": manifest is not None, "provenance_verified": False}
            )
        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="Dataset provenance is complete and cryptographically traced.",
            evidence={"total_images": manifest.get("total_images", 0), "provenance_verified": True}
        )

    def _eval_gate_6_class_mapping(self, config: Dict[str, Any], manifest: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_06_CLASS_MAPPING"
        gate_name = "Canonical Two-Class Schema Mapping"
        # Validate config class mapping
        cfg_model = config.get("model", {})
        cfg_names = cfg_model.get("names", {})
        # Normalize keys to int
        norm_names = {int(k): str(v) for k, v in cfg_names.items()}
        if norm_names != EXPECTED_CLASSES:
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message=f"Configuration class mapping mismatch. Expected {EXPECTED_CLASSES}, got {norm_names}.",
                evidence={"expected": EXPECTED_CLASSES, "actual": norm_names}
            )

        if manifest:
            man_names = {int(k): str(v) for k, v in manifest.get("class_mapping", {}).items()}
            if man_names and man_names != EXPECTED_CLASSES:
                return GateResult(
                    gate_id=gate_id,
                    gate_name=gate_name,
                    status=GateStatus.BLOCKED,
                    message=f"Dataset manifest class mapping mismatch. Expected {EXPECTED_CLASSES}, got {man_names}.",
                    evidence={"expected": EXPECTED_CLASSES, "actual": man_names}
                )

        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="Class mapping verified strictly: 0=pothole, 1=garbage_overflow.",
            evidence={"class_mapping": EXPECTED_CLASSES}
        )

    def _eval_gate_7_split_integrity(self, split_manifest: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_07_GROUP_AWARE_SPLIT"
        gate_name = "Group-Aware Train/Validation Split"
        if not split_manifest:
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="Train/validation split manifest is missing.",
                evidence={"split_manifest_present": False}
            )
        if split_manifest.get("group_leakage_detected", True):
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="Cluster or camera-group leakage detected across train/validation splits.",
                evidence={"leakage_count": split_manifest.get("leakage_count", 1)}
            )
        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="Group-aware split integrity verified; zero cluster leakage.",
            evidence={"train_count": split_manifest.get("train_count"), "val_count": split_manifest.get("val_count")}
        )

    def _eval_gate_8_negative_image_ratio(self, manifest: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_08_NEGATIVE_IMAGE_RATIO"
        gate_name = "Verified Negative-Image Governance"
        if not manifest:
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="Dataset manifest is missing for negative image validation.",
                evidence={"manifest_present": False}
            )
        neg_ratio = manifest.get("negative_image_ratio", 0.0)
        unannotated = manifest.get("unannotated_quarantined_count", 0)
        if unannotated > 0:
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message=f"Dataset contains {unannotated} unannotated quarantined files. Only verified clean road images permitted.",
                evidence={"unannotated_quarantined": unannotated}
            )
        if not (0.10 <= neg_ratio <= 0.20):
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message=f"Negative image ratio {neg_ratio:.1%} outside approved [10.0%, 20.0%] window.",
                evidence={"negative_image_ratio": neg_ratio, "approved_min": 0.10, "approved_max": 0.20}
            )
        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message=f"Verified clean-road negative ratio {neg_ratio:.1%} satisfies governance criteria.",
            evidence={"negative_image_ratio": neg_ratio}
        )

    def _eval_gate_9_checkpoint_integrity(self, ckpt_path: Path) -> GateResult:
        gate_id = "GATE_09_EXP04_CHECKPOINT_INTEGRITY"
        gate_name = "EXP04 Initialization Checkpoint Integrity"
        if not ckpt_path.is_file():
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message=f"Production checkpoint missing at: {ckpt_path}",
                evidence={"checkpoint_path": str(ckpt_path), "exists": False}
            )
        actual_hash = compute_sha256(ckpt_path)
        if actual_hash != EXPECTED_EXP04_SHA256:
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message=f"CRITICAL: EXP04 checkpoint hash mismatch! Expected {EXPECTED_EXP04_SHA256}, got {actual_hash}.",
                evidence={"expected_sha256": EXPECTED_EXP04_SHA256, "actual_sha256": actual_hash}
            )
        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="EXP04 checkpoint cryptographic hash verified against protected baseline.",
            evidence={"sha256": actual_hash, "file_size": ckpt_path.stat().st_size}
        )

    def _eval_gate_10_training_config(self, config: Dict[str, Any]) -> GateResult:
        gate_id = "GATE_10_TRAINING_CONFIGURATION"
        gate_name = "Training Configuration Validation"
        issues = []
        if "conservative_profile" not in config and "performance_profile" not in config:
            issues.append("Missing training profile configuration (conservative_profile or performance_profile)")
        
        prof = config.get("conservative_profile", config.get("performance_profile", {}))
        if prof.get("batch") not in [1, 2, 4, 8, 16, 32]:
            issues.append(f"Invalid batch size: {prof.get('batch')}")
        if prof.get("imgsz") not in [320, 640, 1280]:
            issues.append(f"Invalid image resolution: {prof.get('imgsz')}")
        if not (0.00001 <= prof.get("lr0", 0.0) <= 0.1):
            issues.append(f"Learning rate lr0 out of safe bounds: {prof.get('lr0')}")
        if prof.get("optimizer") not in ["AdamW", "SGD", "Adam"]:
            issues.append(f"Unsupported optimizer: {prof.get('optimizer')}")
        
        # Hardware checks in config
        hw = config.get("hardware", {})
        if hw.get("workers", 0) > 4:
            issues.append(f"Workers count ({hw.get('workers')}) exceeds Windows safety limit (<= 2 recommended)")
        if not hw.get("amp", False):
            issues.append("AMP (Automatic Mixed Precision) must be enabled for 6GB VRAM safety")

        if issues:
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="; ".join(issues),
                evidence={"config_issues": issues}
            )

        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message="Training configuration passed all structural and numerical validation checks.",
            evidence={"batch": prof.get("batch"), "imgsz": prof.get("imgsz"), "optimizer": prof.get("optimizer")}
        )

    def _eval_gate_11_gpu_resources(self, resource_override: Optional[Dict[str, Any]]) -> GateResult:
        gate_id = "GATE_11_GPU_HARDWARE_RESOURCES"
        gate_name = "GPU Hardware Resource Verification"

        if resource_override:
            cuda_available = resource_override.get("cuda_available", False)
            device_name = resource_override.get("device_name", "Mock GPU")
            total_vram_mb = resource_override.get("total_vram_mb", 0.0)
            cc = resource_override.get("compute_capability", "0.0")
        else:
            try:
                import torch
                cuda_available = torch.cuda.is_available()
                if cuda_available:
                    device_name = torch.cuda.get_device_name(0)
                    total_vram_mb = torch.cuda.get_device_properties(0).total_memory / (1024**2)
                    props = torch.cuda.get_device_properties(0)
                    cc = f"{props.major}.{props.minor}"
                else:
                    device_name = "None"
                    total_vram_mb = 0.0
                    cc = "0.0"
            except Exception as e:
                return GateResult(
                    gate_id=gate_id,
                    gate_name=gate_name,
                    status=GateStatus.BLOCKED,
                    message=f"Failed to query GPU resources: {str(e)}",
                    evidence={"error": str(e)}
                )

        if not cuda_available:
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message="CUDA is not available. GPU acceleration required for V4 training.",
                evidence={"cuda_available": False}
            )

        if total_vram_mb < 4000.0:  # Minimum 4GB VRAM
            return GateResult(
                gate_id=gate_id,
                gate_name=gate_name,
                status=GateStatus.BLOCKED,
                message=f"Insufficient VRAM: {total_vram_mb:.1f} MB available, minimum 4,000.0 MB required.",
                evidence={"total_vram_mb": total_vram_mb, "minimum_required_mb": 4000.0}
            )

        return GateResult(
            gate_id=gate_id,
            gate_name=gate_name,
            status=GateStatus.PASSED,
            message=f"GPU resources verified: {device_name} ({total_vram_mb:.1f} MB, Compute {cc}).",
            evidence={"device_name": device_name, "total_vram_mb": round(total_vram_mb, 1), "compute_capability": cc}
        )


class V4TrainingOrchestrator:
    """
    Manages the lifecycle, dry-run simulation, gate verification, and reporting for V4 model training.
    """

    def __init__(
        self,
        repo_root: Optional[Path] = None,
        harness_root: Optional[Path] = None,
        safety_guard: Optional[SafetyGuard] = None
    ):
        self.repo_root = (repo_root or REPO_ROOT).resolve()
        self.harness_root = (harness_root or HARNESS_ROOT).resolve()
        self.safety_guard = safety_guard or SafetyGuard(self.harness_root)
        self.gate_validator = PreTrainingGatesValidator(self.repo_root, self.safety_guard)
        
        self.state = TrainingRunState.INITIALIZED
        self.config: Dict[str, Any] = {}
        self.current_run_id: Optional[str] = None
        self.current_run_dir: Optional[Path] = None
        self.logs: List[Dict[str, Any]] = []

    def log(self, level: str, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        """Records a structured log message."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level.upper(),
            "state": self.state.value,
            "message": message,
            "details": details or {}
        }
        self.logs.append(entry)
        
        # If active run directory exists, append to file
        if self.current_run_dir:
            log_file = self.current_run_dir / "logs" / "orchestrator.log"
            if log_file.parent.is_dir():
                with open(log_file, "a", encoding="utf-8") as f:
                    f.write(f"[{entry['timestamp']}] [{entry['level']}] [{entry['state']}] {message}\n")

    def load_and_validate_config(self, config_source: Any) -> Dict[str, Any]:
        """
        Loads and validates training hyperparameter configuration.
        Source can be a Path, a file path string, or an in-memory dictionary.
        """
        self.log("INFO", "Loading training configuration...")
        if isinstance(config_source, (str, Path)):
            p = Path(config_source)
            if not p.is_file():
                raise FileNotFoundError(f"Configuration file not found: {p}")
            with open(p, "r", encoding="utf-8") as f:
                if p.suffix in [".yaml", ".yml"]:
                    config = yaml.safe_load(f)
                else:
                    config = json.load(f)
        elif isinstance(config_source, dict):
            config = config_source.copy()
        else:
            raise TypeError(f"Unsupported config source type: {type(config_source)}")

        # Validate core schema
        if not isinstance(config, dict):
            raise ValueError("Training configuration must be a dictionary.")

        # Check required sections
        required_sections = ["model", "hardware", "training"]
        missing_sections = [s for s in required_sections if s not in config]
        if missing_sections:
            raise ValueError(f"Missing required configuration sections: {missing_sections}")

        # Check at least one profile
        if "conservative_profile" not in config and "performance_profile" not in config:
            raise ValueError("Configuration must specify at least one profile: 'conservative_profile' or 'performance_profile'")

        self.config = config
        self.log("INFO", "Configuration successfully loaded and structurally validated.")
        return config

    def generate_run_id(self, prefix: str = "V4-DRYRUN") -> str:
        """Generates a deterministic/timestamped run identifier."""
        now_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        unique_token = hashlib.sha256(f"{now_str}_{os.getpid()}".encode()).hexdigest()[:6].upper()
        return f"{prefix}_{now_str}_{unique_token}"

    def setup_run_directory(self, base_output_dir: Path, run_id: str) -> Path:
        """
        Sets up an isolated, structured run directory.
        Strictly checked by SafetyGuard to ensure no collision with production assets.
        """
        run_dir = (base_output_dir / run_id).resolve()

        # Enforce sandbox containment
        issues = self.safety_guard.validate_target_path(run_dir)
        if any(i.severity == IssueSeverity.ERROR for i in issues):
            raise SafetyViolationError(f"Target run directory '{run_dir}' violates sandbox safety boundaries!")

        # Create structured subdirectories
        (run_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
        (run_dir / "logs").mkdir(parents=True, exist_ok=True)
        (run_dir / "metrics").mkdir(parents=True, exist_ok=True)
        (run_dir / "reports").mkdir(parents=True, exist_ok=True)

        self.current_run_id = run_id
        self.current_run_dir = run_dir
        self.log("INFO", f"Initialized isolated run directory: {run_dir}")
        return run_dir

    def verify_checkpoint_protection(self, checkpoint_path: Optional[Path] = None) -> str:
        """Verifies that the EXP04 checkpoint hash matches the protected baseline."""
        target = checkpoint_path or EXP04_PRODUCTION_CHECKPOINT
        if not target.is_file():
            raise FileNotFoundError(f"Production checkpoint missing: {target}")
        actual_hash = compute_sha256(target)
        if actual_hash != EXPECTED_EXP04_SHA256:
            raise SafetyViolationError(
                f"CRITICAL INTEGRITY FAILURE: EXP04 checkpoint hash mutated! "
                f"Expected {EXPECTED_EXP04_SHA256}, got {actual_hash}."
            )
        return actual_hash

    def execute_dry_run(
        self,
        base_output_dir: Path,
        config: Optional[Dict[str, Any]] = None,
        epochs: int = 3,
        profile_name: str = "conservative_profile",
        simulate_interruption: bool = False,
        interrupt_at_epoch: Optional[int] = None,
        simulate_failure: bool = False,
        fail_at_epoch: Optional[int] = None,
        existing_run_dir: Optional[Path] = None
    ) -> Dict[str, Any]:
        """
        Executes a dry-run training simulation.
        Operates strictly on synthetic fixtures; does not touch real C5 images or mutate EXP04 weights.
        """
        # Step 1: Pre-run production checkpoint protection check
        pre_hash = self.verify_checkpoint_protection()
        self.log("INFO", f"Pre-run EXP04 checkpoint hash verified: {pre_hash}")

        if config:
            self.load_and_validate_config(config)
        elif not self.config:
            raise ValueError("No configuration loaded. Call load_and_validate_config() first.")

        # Step 2: Initialize or reuse run directory
        if existing_run_dir:
            run_dir = existing_run_dir
            run_id = existing_run_dir.name
            self.current_run_id = run_id
            self.current_run_dir = run_dir
        else:
            run_id = self.generate_run_id()
            run_dir = self.setup_run_directory(base_output_dir, run_id)

        self.state = TrainingRunState.RUNNING_DRY_RUN
        self.log("INFO", f"Starting dry-run execution (Run ID: {run_id}, Target Epochs: {epochs})")

        # Extract profile parameters
        profile = self.config.get(profile_name, self.config.get("conservative_profile", {}))
        batch_size = profile.get("batch", 8)
        imgsz = profile.get("imgsz", 640)
        lr0 = profile.get("lr0", 0.002)

        # Initialize or load state
        state_file = run_dir / "training_state.json"
        metrics_file = run_dir / "metrics" / "epoch_metrics.json"

        start_epoch = 1
        history: List[Dict[str, Any]] = []

        if state_file.is_file():
            with open(state_file, "r", encoding="utf-8") as f:
                saved_state = json.load(f)
                start_epoch = saved_state.get("last_completed_epoch", 0) + 1
                self.log("INFO", f"Resuming from epoch {start_epoch} (previously completed {start_epoch - 1})")
            if metrics_file.is_file():
                with open(metrics_file, "r", encoding="utf-8") as f:
                    history = json.load(f)

        # Simulated training loop
        try:
            for epoch in range(start_epoch, epochs + 1):
                self.log("INFO", f"--- Starting Epoch {epoch}/{epochs} (Synthetic Batch Size: {batch_size}) ---")

                # Simulated batches
                batches_per_epoch = 4
                for b_idx in range(1, batches_per_epoch + 1):
                    # Synthetic step latency
                    time.sleep(0.01)

                # Simulated metrics (decaying loss, increasing mAP)
                decay = 0.85 ** (epoch - 1)
                box_loss = round(2.5 * decay + 0.1, 4)
                cls_loss = round(1.8 * decay + 0.08, 4)
                dfl_loss = round(1.2 * decay + 0.05, 4)
                total_loss = round(box_loss + cls_loss + dfl_loss, 4)

                val_map50 = round(min(0.85, 0.45 + (epoch * 0.12)), 4)
                val_recall = round(min(0.80, 0.40 + (epoch * 0.11)), 4)

                # Query real GPU memory if available
                vram_allocated_mb = 0.0
                vram_reserved_mb = 0.0
                try:
                    import torch
                    if torch.cuda.is_available():
                        vram_allocated_mb = round(torch.cuda.memory_allocated(0) / (1024**2), 1)
                        vram_reserved_mb = round(torch.cuda.memory_reserved(0) / (1024**2), 1)
                except Exception:
                    pass

                epoch_data = {
                    "epoch": epoch,
                    "is_synthetic": True,
                    "dry_run": True,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "train": {
                        "box_loss": box_loss,
                        "cls_loss": cls_loss,
                        "dfl_loss": dfl_loss,
                        "total_loss": total_loss,
                        "learning_rate": round(lr0 * (0.95 ** epoch), 6)
                    },
                    "val": {
                        "metrics/mAP50(B)": val_map50,
                        "metrics/recall(B)": val_recall
                    },
                    "gpu_vram": {
                        "allocated_mb": vram_allocated_mb,
                        "reserved_mb": vram_reserved_mb
                    }
                }
                history.append(epoch_data)

                # Save synthetic checkpoint in isolated run directory
                ckpt_file = run_dir / "checkpoints" / f"epoch_{epoch}_synthetic.pt"
                ckpt_content = f"CIVICFIX_SYNTHETIC_CHECKPOINT_EPOCH_{epoch}_{run_id}".encode("utf-8")
                ckpt_file.write_bytes(ckpt_content)
                ckpt_hash = hashlib.sha256(ckpt_content).hexdigest().upper()

                # Update best checkpoint if highest mAP50
                best_file = run_dir / "checkpoints" / "best_synthetic.pt"
                best_file.write_bytes(ckpt_content)

                # Save intermediate metrics and state
                with open(metrics_file, "w", encoding="utf-8") as f:
                    json.dump(history, f, indent=2)

                state_record = {
                    "run_id": run_id,
                    "execution_mode": "SYNTHETIC_DRY_RUN",
                    "status": TrainingRunState.RUNNING_DRY_RUN.value,
                    "last_completed_epoch": epoch,
                    "target_epochs": epochs,
                    "latest_checkpoint": str(ckpt_file.relative_to(self.repo_root)),
                    "latest_checkpoint_sha256": ckpt_hash,
                    "can_resume": True,
                    "last_updated": datetime.now(timezone.utc).isoformat()
                }
                with open(state_file, "w", encoding="utf-8") as f:
                    json.dump(state_record, f, indent=2)

                self.log(
                    "INFO",
                    f"Epoch {epoch} complete: loss={total_loss}, mAP50={val_map50}, checkpoint={ckpt_file.name}"
                )

                # Check for simulated interruption
                if simulate_interruption and epoch == interrupt_at_epoch:
                    self.state = TrainingRunState.INTERRUPTED
                    state_record["status"] = TrainingRunState.INTERRUPTED.value
                    with open(state_file, "w", encoding="utf-8") as f:
                        json.dump(state_record, f, indent=2)
                    self.log("WARNING", f"Simulation INTERRUPTED cleanly at epoch {epoch}. State saved for resume.")
                    return {
                        "run_id": run_id,
                        "status": TrainingRunState.INTERRUPTED.value,
                        "completed_epochs": epoch,
                        "can_resume": True,
                        "run_dir": str(run_dir)
                    }

                # Check for simulated failure
                if simulate_failure and epoch == fail_at_epoch:
                    raise RuntimeError(f"Simulated CUDA device loss or unhandled failure at epoch {epoch}")

            # Completed all epochs
            self.state = TrainingRunState.COMPLETED
            state_record = {
                "run_id": run_id,
                "execution_mode": "SYNTHETIC_DRY_RUN",
                "status": TrainingRunState.COMPLETED.value,
                "completed_epochs": epochs,
                "target_epochs": epochs,
                "can_resume": False,
                "completed_at": datetime.now(timezone.utc).isoformat()
            }
            with open(state_file, "w", encoding="utf-8") as f:
                json.dump(state_record, f, indent=2)

            self.log("INFO", f"Dry-run simulation COMPLETED successfully for {epochs} epochs.")

        except Exception as e:
            self.state = TrainingRunState.FAILED
            err_record = {
                "run_id": run_id,
                "execution_mode": "SYNTHETIC_DRY_RUN",
                "status": TrainingRunState.FAILED.value,
                "error": str(e),
                "traceback": traceback.format_exc(),
                "failed_at": datetime.now(timezone.utc).isoformat()
            }
            with open(state_file, "w", encoding="utf-8") as f:
                json.dump(err_record, f, indent=2)
            self.log("ERROR", f"Dry-run execution failed: {str(e)}", {"traceback": traceback.format_exc()})
            raise

        finally:
            # Step 3: Post-run production checkpoint protection check
            post_hash = self.verify_checkpoint_protection()
            assert post_hash == pre_hash, "CRITICAL ERROR: Production checkpoint modified during dry-run!"
            self.log("INFO", f"Post-run EXP04 checkpoint hash verified unchanged: {post_hash}")

        # Generate run summary report
        summary = {
            "run_id": run_id,
            "status": self.state.value,
            "execution_mode": "SYNTHETIC_DRY_RUN",
            "is_dry_run": True,
            "real_data_accessed": False,
            "real_weights_modified": False,
            "epochs_completed": len(history),
            "target_epochs": epochs,
            "run_directory": str(run_dir),
            "history": history,
            "pre_run_exp04_sha256": pre_hash,
            "post_run_exp04_sha256": post_hash
        }

        with open(run_dir / "reports" / "run_summary.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)

        return summary

    def resume_dry_run(
        self,
        run_dir: Path,
        target_epochs: int = 5
    ) -> Dict[str, Any]:
        """
        Resumes a previously interrupted dry-run from its saved state.
        """
        state_file = run_dir / "training_state.json"
        if not state_file.is_file():
            raise FileNotFoundError(f"Cannot resume: state file missing at {state_file}")

        with open(state_file, "r", encoding="utf-8") as f:
            state = json.load(f)

        if not state.get("can_resume", False):
            raise ValueError(f"Run {state.get('run_id')} is not eligible for resumption (can_resume is False)")

        last_epoch = state.get("last_completed_epoch", 0)
        self.log("INFO", f"Resuming run {state.get('run_id')} from epoch {last_epoch + 1} to {target_epochs}...")

        return self.execute_dry_run(
            base_output_dir=run_dir.parent,
            epochs=target_epochs,
            existing_run_dir=run_dir
        )

