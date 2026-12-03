"""
CivicFix AI — Filesystem Security Module
File: core/fs_security.py

Implements rigorous OS-level filesystem security controls:
1. Canonical path containment and boundary enforcement
2. Symlink, junction point, and NTFS reparse point detection
3. Kernel-level atomic file creation with zero-overwrite guarantee (O_CREAT | O_EXCL)
4. Multi-factor safe deletion engine restricted to demonstration roots
5. Binary magic-byte image validation (JPEG / PNG)
"""

import io
import os
from pathlib import Path
import stat
import time
from typing import BinaryIO, List, Optional, Tuple, Union
import uuid

from core.environment import EnvironmentDescriptor, EnvironmentMode, PathConflictError


# =========================================================================
# Custom Security Exceptions
# =========================================================================

class FilesystemSecurityError(Exception):
    """Base exception for all filesystem security violations."""
    pass


class PathTraversalError(FilesystemSecurityError):
    """Raised when a path escapes its authorized containment root."""
    pass


class SymlinkSecurityError(FilesystemSecurityError):
    """Raised when a symlink, junction, or reparse point is detected."""
    pass


class DemonstrationFileReservationError(FilesystemSecurityError):
    """Raised when atomic file reservation fails after retries."""
    pass


class InvalidImagePayloadError(FilesystemSecurityError):
    """Raised when binary file content fails magic byte validation."""
    pass


class SafeDeletionError(FilesystemSecurityError):
    """Raised when a file deletion request violates safety policies."""
    pass


# =========================================================================
# Magic Byte Signatures
# =========================================================================

JPEG_MAGIC_PREFIX = b"\xff\xd8\xff"
PNG_MAGIC_SIGNATURE = b"\x89PNG\r\n\x1a\n"  # \x89\x50\x4e\x47\x0d\x0a\x1a\x0a

# Windows NTFS Reparse Point attribute flag
FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400


# =========================================================================
# A. Path Containment & Traversal Defense
# =========================================================================

def validate_path_containment(
    target_path: Union[str, Path],
    allowed_root: Union[str, Path],
    allow_symlinks: bool = False,
    reject_production_paths: bool = True,
) -> Path:
    """
    Canonically resolves target_path and verifies that it resides strictly
    within allowed_root. Rejects directory traversal attempts (..), escaping
    absolute paths, and cross-environment production paths.

    Returns the canonically resolved Path.
    """
    raw_target = Path(target_path)
    root_resolved = Path(allowed_root).resolve()

    # Reject empty string or blank target
    if not str(target_path).strip():
        raise PathTraversalError("FATAL: Target path cannot be empty or blank.")

    # Canonical absolute resolution
    target_resolved = raw_target.resolve()

    # Enforce strict containment
    try:
        is_contained = target_resolved.is_relative_to(root_resolved)
    except AttributeError:
        # Fallback for Python versions prior to is_relative_to (commonpath check)
        try:
            is_contained = (os.path.commonpath([str(target_resolved), str(root_resolved)]) == str(root_resolved))
        except ValueError:
            is_contained = False

    if not is_contained:
        raise PathTraversalError(
            f"SECURITY VIOLATION: Path '{target_resolved}' escapes authorized root '{root_resolved}'."
        )

    # Rejection of root itself as target file
    if target_resolved == root_resolved:
        raise PathTraversalError(
            f"SECURITY VIOLATION: Target path cannot be the containment root itself: '{target_resolved}'."
        )

    # Cross-environment production path protection
    if reject_production_paths:
        name_lower = target_resolved.name.lower()
        if name_lower == "civicfix.db":
            raise PathConflictError(
                f"CRITICAL SAFETY VIOLATION: Access to production database '{target_resolved}' is strictly prohibited!"
            )
        path_str_lower = str(target_resolved).lower()
        # Ensure target does not resolve into standard production storage directories
        if r"\storage\uploads" in path_str_lower and "atmakur_demo" not in path_str_lower:
            raise PathConflictError(
                f"CRITICAL SAFETY VIOLATION: Access to production uploads directory '{target_resolved}' is prohibited!"
            )

    # Symlink and reparse point hierarchy check
    if not allow_symlinks and target_resolved.exists():
        assert_not_symlink_or_reparse_point(target_resolved, stop_at_root=root_resolved)

    return target_resolved


# =========================================================================
# B. Symlink & Windows Junction (Reparse Point) Detection
# =========================================================================

def is_symlink_or_reparse_point(path: Union[str, Path]) -> bool:
    """
    Checks whether the specified path is a symbolic link or Windows NTFS junction/reparse point.
    Uses lstat to avoid following link targets.
    """
    path_str = str(path)
    # Check standard symlink
    if os.path.islink(path_str):
        return True

    # Check Windows NTFS Reparse Point (Junctions, AppExecLinks, etc.)
    try:
        st = os.lstat(path_str)
        if hasattr(st, "st_file_attributes"):
            if bool(st.st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT):
                return True
    except OSError:
        pass

    return False


def assert_not_symlink_or_reparse_point(
    path: Union[str, Path],
    stop_at_root: Optional[Union[str, Path]] = None,
) -> None:
    """
    Asserts that the specified path and all its ancestor components up to stop_at_root
    are not symbolic links or NTFS reparse points.
    Fails closed by raising SymlinkSecurityError if any link is detected.
    """
    curr = Path(path)
    root_resolved = Path(stop_at_root).resolve() if stop_at_root else None

    # Check the path itself and parents up to root
    while True:
        if curr.exists() or os.path.islink(str(curr)):
            if is_symlink_or_reparse_point(curr):
                raise SymlinkSecurityError(
                    f"SECURITY VIOLATION: Path component '{curr}' is a symbolic link or NTFS reparse point. "
                    f"Symlink and junction traversal is strictly prohibited."
                )

        if root_resolved and curr.resolve() == root_resolved:
            break
        if curr.parent == curr:
            break
        curr = curr.parent


# =========================================================================
# C. Atomic File Creation with Zero-Overwrite Guarantee
# =========================================================================

def reserve_unique_demonstration_file(
    uploads_dir: Union[str, Path],
    extension: str = ".jpg",
    max_retries: int = 10,
    prefix: str = "",
) -> Tuple[int, Path]:
    """
    Atomically reserves a unique file descriptor in uploads_dir using OS-level
    atomic creation flags (O_CREAT | O_EXCL | O_WRONLY).
    Guarantees that pre-existing files can NEVER be overwritten.
    Returns (file_descriptor, candidate_path). Caller is responsible for closing fd.
    """
    dir_path = Path(uploads_dir).resolve()
    if not dir_path.is_dir():
        raise FilesystemSecurityError(f"FATAL: Target directory '{dir_path}' does not exist or is not a directory.")

    # Sanitize and normalize extension
    ext_clean = extension.strip().lower()
    if not ext_clean.startswith("."):
        ext_clean = f".{ext_clean}"

    for attempt in range(1, max_retries + 1):
        candidate_uuid = uuid.uuid4().hex
        candidate_path = dir_path / f"{prefix}{candidate_uuid}{ext_clean}"

        try:
            # Atomic creation at the kernel level:
            # os.O_CREAT | os.O_EXCL fails atomically with FileExistsError if the file already exists.
            fd = os.open(
                str(candidate_path),
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600
            )
            return fd, candidate_path
        except FileExistsError:
            # Collision occurred; retry with fresh UUID
            continue
        except PermissionError as perm_err:
            # Transient Windows sharing violation or permission error; retry with backoff
            if attempt < max_retries:
                time.sleep(0.01 * attempt)
                continue
            raise FilesystemSecurityError(
                f"FATAL: Permission error reserving file in '{dir_path}': {perm_err}"
            ) from perm_err
        except OSError as os_err:
            raise FilesystemSecurityError(
                f"FATAL: OS error reserving file in '{dir_path}': {os_err}"
            ) from os_err

    raise DemonstrationFileReservationError(
        f"CRITICAL: Failed to reserve unique file in '{dir_path}' after {max_retries} attempts."
    )


# =========================================================================
# D. Multi-Factor Safe Deletion Engine
# =========================================================================

def safe_delete_demonstration_file(
    target_path: Union[str, Path],
    allowed_root: Union[str, Path],
    bypass_symlink_check: bool = False,
) -> bool:
    """
    Safely deletes a demonstration file after verifying:
    1. Canonical containment within allowed_root
    2. Rejection of deletion of the containment root itself
    3. Target is not a directory, symlink, or junction
    4. Target is a regular file
    5. Target does not match production databases or storage

    Returns True upon successful deletion; raises SafeDeletionError on violation.
    """
    # Pre-containment symlink / Windows NTFS junction check
    target_str = str(target_path)
    is_link_or_junction = False
    try:
        if os.path.islink(target_str):
            is_link_or_junction = True
        else:
            st = os.lstat(target_str)
            if hasattr(st, "st_file_attributes") and bool(st.st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT):
                is_link_or_junction = True
    except OSError:
        pass

    if not is_link_or_junction and is_symlink_or_reparse_point(target_path):
        is_link_or_junction = True

    if is_link_or_junction:
        parent_dir = os.path.abspath(os.path.dirname(target_str))
        root_dir = os.path.abspath(str(allowed_root))
        if not (parent_dir == root_dir or parent_dir.startswith(root_dir + os.sep)):
            raise PathTraversalError(
                f"SECURITY VIOLATION: Junction parent directory '{parent_dir}' escapes authorized root '{root_dir}'."
            )
        if not bypass_symlink_check:
            raise SafeDeletionError(
                f"SECURITY VIOLATION: Cannot safely delete '{target_path}' because it is a symbolic link or junction."
            )
        try:
            os.rmdir(target_str)
            return True
        except OSError:
            os.unlink(target_str)
            return True

    # Containment validation
    resolved_target = validate_path_containment(
        target_path=target_path,
        allowed_root=allowed_root,
        allow_symlinks=bypass_symlink_check,
        reject_production_paths=True,
    )

    if not resolved_target.exists():
        return False  # Target already absent

    # Check symlinks
    if not bypass_symlink_check and is_symlink_or_reparse_point(resolved_target):
        raise SafeDeletionError(
            f"SECURITY VIOLATION: Cannot safely delete '{resolved_target}' because it is a symbolic link or junction."
        )

    # Must be regular file
    if resolved_target.is_dir():
        raise SafeDeletionError(
            f"SECURITY VIOLATION: Target '{resolved_target}' is a directory. Directory deletion is forbidden."
        )

    if not resolved_target.is_file():
        raise SafeDeletionError(
            f"SECURITY VIOLATION: Target '{resolved_target}' is not a regular file."
        )

    # Perform deletion
    try:
        os.unlink(str(resolved_target))
        return True
    except OSError as err:
        raise SafeDeletionError(f"FATAL: Failed to delete '{resolved_target}': {err}") from err


# =========================================================================
# E. Binary Magic Byte Validation
# =========================================================================

def validate_image_payload(
    file_source: Union[bytes, BinaryIO, Path, str],
    allowed_formats: Optional[List[str]] = None,
) -> str:
    """
    Inspects raw binary header bytes to verify authentic JPEG or PNG content.
    Rejects disguised, spoofed, or truncated payloads.
    Returns format string ('JPEG' or 'PNG').
    """
    target_formats = [fmt.upper() for fmt in (allowed_formats or ["JPEG", "PNG"])]

    # Ingest header bytes (at least 8 bytes)
    header_bytes: bytes = b""

    if isinstance(file_source, bytes):
        header_bytes = file_source[:16]
    elif hasattr(file_source, "read"):
        current_pos = file_source.tell() if hasattr(file_source, "tell") else None
        header_bytes = file_source.read(16)
        if current_pos is not None and hasattr(file_source, "seek"):
            file_source.seek(current_pos)
    elif isinstance(file_source, (str, Path)):
        p = Path(file_source)
        if not p.is_file():
            raise InvalidImagePayloadError(f"FATAL: Image file '{p}' does not exist or is not a regular file.")
        try:
            with open(p, "rb") as f:
                header_bytes = f.read(16)
        except Exception as read_err:
            raise InvalidImagePayloadError(f"FATAL: Unable to read image file '{p}': {read_err}") from read_err
    else:
        raise InvalidImagePayloadError(f"FATAL: Unsupported file source type '{type(file_source)}'.")

    if len(header_bytes) < 3:
        raise InvalidImagePayloadError(
            f"SECURITY REJECTION: Incomplete payload ({len(header_bytes)} bytes); insufficient for magic byte check."
        )

    # JPEG Check (SOI marker: FF D8 FF)
    if header_bytes.startswith(JPEG_MAGIC_PREFIX):
        if "JPEG" not in target_formats:
            raise InvalidImagePayloadError("SECURITY REJECTION: JPEG format is not authorized.")
        return "JPEG"

    # PNG Check (89 50 4E 47 0D 0A 1A 0A)
    if header_bytes.startswith(PNG_MAGIC_SIGNATURE):
        if "PNG" not in target_formats:
            raise InvalidImagePayloadError("SECURITY REJECTION: PNG format is not authorized.")
        return "PNG"

    # Disguised or unsupported payload
    raise InvalidImagePayloadError(
        f"SECURITY REJECTION: Header bytes {header_bytes[:8].hex().upper()} do not match authentic JPEG or PNG magic signatures."
    )

