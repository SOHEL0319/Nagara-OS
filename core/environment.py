"""
CivicFix AI — Core Environment Descriptor & Isolation Subsystem
File: core/environment.py

Authoritative, immutable environment configuration for CivicFix AI.
Strictly distinguishes PRODUCTION from ATMAKUR_DEMO environments.
Eliminates independent path resolution, enforces fail-closed initialization,
and guarantees pre-dotenv safety scanning.
"""

from dataclasses import dataclass
from enum import Enum
import os
from pathlib import Path
import re
from typing import Optional, Union


# =========================================================================
# Custom Exceptions
# =========================================================================

class EnvironmentConfigurationError(Exception):
    """Base exception for all environment configuration and validation errors."""
    pass


class SecurityConfigurationError(EnvironmentConfigurationError):
    """Raised when security boundaries, path injection, or forbidden configs are detected."""
    pass


class PathConflictError(SecurityConfigurationError):
    """Raised when production and demonstration paths conflict or cross boundaries."""
    pass


# =========================================================================
# Environment Mode Enumeration
# =========================================================================

class EnvironmentMode(str, Enum):
    """Allowed operational modes for CivicFix AI."""
    PRODUCTION = "PRODUCTION"
    ATMAKUR_DEMO = "ATMAKUR_DEMO"


# =========================================================================
# Pre-Dotenv Quarantine Scanner
# =========================================================================

# Compiled regex matching exact key 'CIVICFIX_ENV' with optional 'export',
# bare declarations, and arbitrary whitespace delimiters.
FORBIDDEN_ENV_KEY_PATTERN = re.compile(
    r"^\s*(?:export\s+)?CIVICFIX_ENV(?:\s*[:=]|\s*$|\s*#)",
    re.IGNORECASE
)


def assert_no_dotenv_environment_injection(env_file_path: Path) -> None:
    """
    Scans the specified .env file prior to dotenv loading.
    Strictly asserts that the exact key 'CIVICFIX_ENV' is NOT declared.
    Fails closed if the file cannot be read, decoded, or parsed safely.
    Guarantees zero credential or secret exposure in exception messages.
    """
    path_obj = Path(env_file_path)
    if not path_obj.is_file():
        return  # No .env file present; pre-flight check succeeds

    # 1. Strict Fail-Closed File Ingestion
    try:
        content = path_obj.read_text(encoding="utf-8")
    except Exception as read_err:
        raise SecurityConfigurationError(
            f"FATAL: Unable to read or parse '{path_obj}' for security pre-flight check: "
            f"{type(read_err).__name__}: {read_err}. Failing closed to prevent unverified environment injection."
        ) from read_err

    # 2. Line-by-Line Exact Key Parsing
    for line_num, line in enumerate(content.splitlines(), start=1):
        stripped = line.strip()
        # Ignore empty lines and full-line comments
        if not stripped or stripped.startswith("#"):
            continue

        # Match exact key pattern (handles assignments, bare declarations, exports, whitespace, and comments)
        if FORBIDDEN_ENV_KEY_PATTERN.match(line):
            raise SecurityConfigurationError(
                f"CRITICAL CONFIGURATION VIOLATION [Line {line_num}]: "
                f"Forbidden key 'CIVICFIX_ENV' was detected inside '{path_obj}'. "
                f"Defining CIVICFIX_ENV in a shared .env file is strictly prohibited to prevent "
                f"accidental production/demonstration fallback. Declare CIVICFIX_ENV exclusively "
                f"via process launchers (tools/launch_production.py or tools/launch_atmakur_demo.py)."
            )


# =========================================================================
# Immutable Environment Descriptor
# =========================================================================

@dataclass(frozen=True)
class EnvironmentDescriptor:
    """
    Authoritative, immutable descriptor defining storage roots, database paths,
    and operational boundaries for a single execution lifecycle.
    """
    mode: EnvironmentMode
    db_path: Path
    uploads_dir: Path
    annotated_dir: Path
    exports_dir: Path
    temp_dir: Path

    def __post_init__(self):
        # 1. Strict type check on mode
        if not isinstance(self.mode, EnvironmentMode):
            if isinstance(self.mode, str):
                try:
                    object.__setattr__(self, "mode", EnvironmentMode(self.mode.strip().upper()))
                except ValueError:
                    raise EnvironmentConfigurationError(
                        f"FATAL: Invalid mode '{self.mode}'. Allowed modes: {[m.value for m in EnvironmentMode]}."
                    )
            else:
                raise EnvironmentConfigurationError(
                    f"FATAL: mode must be EnvironmentMode enum or string, got {type(self.mode)}."
                )

        # 2. Canonical absolute path resolution
        resolved_db = Path(self.db_path).resolve()
        resolved_uploads = Path(self.uploads_dir).resolve()
        resolved_annotated = Path(self.annotated_dir).resolve()
        resolved_exports = Path(self.exports_dir).resolve()
        resolved_temp = Path(self.temp_dir).resolve()

        object.__setattr__(self, "db_path", resolved_db)
        object.__setattr__(self, "uploads_dir", resolved_uploads)
        object.__setattr__(self, "annotated_dir", resolved_annotated)
        object.__setattr__(self, "exports_dir", resolved_exports)
        object.__setattr__(self, "temp_dir", resolved_temp)

        # 3. Path boundary validation
        self._validate_path_boundaries()

    def _validate_path_boundaries(self) -> None:
        """Validates that paths do not cross environment boundaries or conflict."""
        db_name = self.db_path.name.lower()

        if self.mode == EnvironmentMode.ATMAKUR_DEMO:
            # Demonstration DB must NEVER be named or resolve to civicfix.db
            if db_name == "civicfix.db":
                raise PathConflictError(
                    f"CRITICAL SAFETY VIOLATION: Demonstration DB path cannot point to production database! "
                    f"Got '{self.db_path}'."
                )
            # Demonstration directories must not collide with standard production directory names
            uploads_name = self.uploads_dir.name.lower()
            if uploads_name == "uploads":
                raise PathConflictError(
                    f"CRITICAL SAFETY VIOLATION: Demonstration uploads directory cannot use standard production name 'uploads'! "
                    f"Got '{self.uploads_dir}'."
                )
            exports_name = self.exports_dir.name.lower()
            if exports_name == "exports":
                raise PathConflictError(
                    f"CRITICAL SAFETY VIOLATION: Demonstration exports directory cannot use standard production name 'exports'! "
                    f"Got '{self.exports_dir}'."
                )

        elif self.mode == EnvironmentMode.PRODUCTION:
            # Production DB must NEVER be named or resolve to atmakur_demo.db
            if "atmakur_demo" in db_name:
                raise PathConflictError(
                    f"CRITICAL SAFETY VIOLATION: Production DB path cannot point to demonstration database! "
                    f"Got '{self.db_path}'."
                )
            # Production directories must not use demonstration paths
            if "atmakur_demo" in str(self.uploads_dir).lower():
                raise PathConflictError(
                    f"CRITICAL SAFETY VIOLATION: Production uploads directory cannot use demonstration paths! "
                    f"Got '{self.uploads_dir}'."
                )
            if "atmakur_demo" in str(self.exports_dir).lower():
                raise PathConflictError(
                    f"CRITICAL SAFETY VIOLATION: Production exports directory cannot use demonstration paths! "
                    f"Got '{self.exports_dir}'."
                )

    @classmethod
    def from_environment(
        cls,
        env_var: str = "CIVICFIX_ENV",
        repo_root: Optional[Path] = None,
    ) -> "EnvironmentDescriptor":
        """
        Constructs an EnvironmentDescriptor from the process environment.
        Fails closed if the environment variable is missing, empty, or invalid.
        Zero silent fallback to PRODUCTION.
        """
        raw_env = os.environ.get(env_var, "").strip().upper()
        if not raw_env:
            raise EnvironmentConfigurationError(
                f"FATAL: Environment variable '{env_var}' is not set. "
                f"Fail-closed policy requires explicit environment declaration ('PRODUCTION' or 'ATMAKUR_DEMO'). "
                f"Automatic or default fallback is prohibited."
            )

        try:
            mode = EnvironmentMode(raw_env)
        except ValueError:
            raise EnvironmentConfigurationError(
                f"FATAL: Invalid {env_var} value '{raw_env}'. "
                f"Allowed values: {[m.value for m in EnvironmentMode]}."
            )

        root = (repo_root or Path(__file__).resolve().parent.parent).resolve()
        is_serverless = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV") or os.environ.get("CIVICFIX_SERVERLESS") == "1")
        if repo_root is None and is_serverless and os.environ.get("CIVICFIX_STORAGE_DIR"):
            storage_root = Path(os.environ["CIVICFIX_STORAGE_DIR"]).resolve()
        else:
            storage_root = root / "storage"

        if mode == EnvironmentMode.ATMAKUR_DEMO:
            demo_db = storage_root / "atmakur_demo.db"
            demo_uploads = storage_root / "atmakur_demo_uploads"
            demo_annotated = demo_uploads / "annotated"
            demo_exports = storage_root / "atmakur_demo_exports"
            demo_temp = storage_root / "atmakur_demo_temp"

            # Anti-production boundary assertions
            prod_db = (storage_root / "civicfix.db").resolve()
            if demo_db.resolve() == prod_db:
                raise PathConflictError(
                    "CRITICAL SAFETY VIOLATION: Demonstration DB path cannot point to production civicfix.db!"
                )

            prod_uploads = (storage_root / "uploads").resolve()
            if demo_uploads.resolve() == prod_uploads:
                raise PathConflictError(
                    "CRITICAL SAFETY VIOLATION: Demo uploads cannot overlap production uploads!"
                )

            return cls(
                mode=mode,
                db_path=demo_db,
                uploads_dir=demo_uploads,
                annotated_dir=demo_annotated,
                exports_dir=demo_exports,
                temp_dir=demo_temp,
            )
        else:
            # PRODUCTION mode bindings
            return cls(
                mode=mode,
                db_path=storage_root / "civicfix.db",
                uploads_dir=storage_root / "uploads",
                annotated_dir=storage_root / "annotated",
                exports_dir=storage_root / "exports",
                temp_dir=storage_root / "temp",
            )


# =========================================================================
# Process-Level Singleton Management
# =========================================================================

_GLOBAL_DESCRIPTOR: Optional[EnvironmentDescriptor] = None


def get_environment_descriptor() -> EnvironmentDescriptor:
    """
    Retrieves the process-wide EnvironmentDescriptor singleton.
    Initializes from process environment if not already loaded.
    """
    global _GLOBAL_DESCRIPTOR
    if _GLOBAL_DESCRIPTOR is None:
        _GLOBAL_DESCRIPTOR = EnvironmentDescriptor.from_environment()
    return _GLOBAL_DESCRIPTOR


def set_environment_descriptor(descriptor: EnvironmentDescriptor) -> None:
    """
    Sets the process-wide EnvironmentDescriptor singleton.
    Primarily used by launchers or test fixtures.
    """
    global _GLOBAL_DESCRIPTOR
    if not isinstance(descriptor, EnvironmentDescriptor):
        raise TypeError(f"Expected EnvironmentDescriptor, got {type(descriptor)}")
    _GLOBAL_DESCRIPTOR = descriptor


def reset_environment_descriptor() -> None:
    """
    Clears the process-wide EnvironmentDescriptor singleton.
    Used for clean isolation between test executions.
    """
    global _GLOBAL_DESCRIPTOR
    _GLOBAL_DESCRIPTOR = None


# =========================================================================
# Consumer Path Consistency Validator Helper
# =========================================================================

def validate_consumer_path_consistency(
    descriptor: EnvironmentDescriptor,
    consumer_name: str,
    db_path: Optional[Union[str, Path]] = None,
    mode: Optional[Union[str, EnvironmentMode]] = None,
) -> None:
    """
    Validates that consumer constructor arguments (e.g. in DatabaseManager)
    are strictly consistent with the authoritative EnvironmentDescriptor.
    Rejects any contradictory, overriding, or cross-environment paths.
    """
    if mode is not None:
        norm_mode = mode if isinstance(mode, EnvironmentMode) else EnvironmentMode(str(mode).strip().upper())
        if norm_mode != descriptor.mode:
            raise PathConflictError(
                f"FATAL: Inconsistent mode in {consumer_name}: requested mode '{norm_mode}' "
                f"conflicts with authoritative descriptor mode '{descriptor.mode}'."
            )

    if db_path is not None:
        resolved_passed = Path(db_path).resolve()
        if resolved_passed != descriptor.db_path:
            raise PathConflictError(
                f"FATAL: Inconsistent db_path in {consumer_name}: requested '{resolved_passed}' "
                f"does not match authoritative descriptor path '{descriptor.db_path}'."
            )

        # Cross-environment boundary rejection
        if descriptor.mode == EnvironmentMode.ATMAKUR_DEMO and resolved_passed.name.lower() == "civicfix.db":
            raise PathConflictError(
                f"CRITICAL SAFETY VIOLATION: Production database path passed to {consumer_name} "
                f"under demonstration mode!"
            )
        if descriptor.mode == EnvironmentMode.PRODUCTION and "atmakur_demo" in resolved_passed.name.lower():
            raise PathConflictError(
                f"CRITICAL SAFETY VIOLATION: Demonstration database path passed to {consumer_name} "
                f"under production mode!"
            )

