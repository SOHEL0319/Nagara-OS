"""
CivicFix AI — Stage 2 Isolated Filesystem Security Unit Test Suite
File: tests/test_r01_fs_security.py

Validates all security properties of core/fs_security.py:
1. Valid contained paths
2. Parent-directory traversal rejection
3. Absolute-path escape attempts
4. Production/demo path separation
5. Symlink detection (real OS if permitted + mocked verification)
6. Windows junction / reparse point handling (real OS if permitted + mocked verification)
7. Atomic no-overwrite file creation (O_CREAT | O_EXCL)
8. Concurrent filename collision retry handling
9. Permission and sharing failure handling
10. Safe deletion within authorized root
11. Rejection of deletion outside root and directory deletion rejection
12. JPEG magic-byte validation
13. PNG magic-byte validation
14. Invalid or disguised image payload rejection
15. Cleanup and unlink failure handling
"""

import hashlib
import io
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from core.fs_security import (
    validate_path_containment,
    assert_not_symlink_or_reparse_point,
    is_symlink_or_reparse_point,
    reserve_unique_demonstration_file,
    safe_delete_demonstration_file,
    validate_image_payload,
    FilesystemSecurityError,
    PathTraversalError,
    SymlinkSecurityError,
    DemonstrationFileReservationError,
    InvalidImagePayloadError,
    SafeDeletionError,
    FILE_ATTRIBUTE_REPARSE_POINT,
    JPEG_MAGIC_PREFIX,
    PNG_MAGIC_SIGNATURE,
)
from core.environment import PathConflictError

BASE_DIR = Path(__file__).resolve().parent.parent
PROD_DB_BASELINE_HASH = "af494ccd26a4a987a068b5c3272048d6c33cdd3e6eeb3ccdc6840869fbc32057"
DEMO_DB_BASELINE_HASH = "a9fe824170950e211618e23f4d2bf4bd95b564e55330ef17f55f6d4c20cb13a1"
MODEL_BASELINE_HASH = "3012732b1683ab87146e6e742d565b49d7818ac992d72660b1ae9916ed6f33c0"


class TestR01FilesystemSecurity(unittest.TestCase):
    """Isolated unit tests for core/fs_security.py."""

    @classmethod
    def setUpClass(cls):
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        assert prod_db.exists()
        assert hashlib.sha256(prod_db.read_bytes()).hexdigest() == PROD_DB_BASELINE_HASH

        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        assert demo_db.exists()
        assert hashlib.sha256(demo_db.read_bytes()).hexdigest() == DEMO_DB_BASELINE_HASH

        model_path = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
        assert model_path.exists()
        assert hashlib.sha256(model_path.read_bytes()).hexdigest() == MODEL_BASELINE_HASH

    @classmethod
    def tearDownClass(cls):
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        assert hashlib.sha256(prod_db.read_bytes()).hexdigest() == PROD_DB_BASELINE_HASH

        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        assert hashlib.sha256(demo_db.read_bytes()).hexdigest() == DEMO_DB_BASELINE_HASH

        model_path = BASE_DIR / "models" / "CivicFix_Enhanced_EXP04_Transfer" / "weights" / "best.pt"
        assert hashlib.sha256(model_path.read_bytes()).hexdigest() == MODEL_BASELINE_HASH

    def setUp(self):
        """Create clean isolated temporary directories for each test."""
        self.temp_root_dir = tempfile.TemporaryDirectory(prefix="civicfix_test_fs_root_")
        self.mock_root = Path(self.temp_root_dir.name).resolve()
        self.uploads_dir = self.mock_root / "atmakur_demo_uploads"
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        """Clean up temporary test directory."""
        self.temp_root_dir.cleanup()

    # ---------------------------------------------------------------------
    # Test 1: Valid contained paths
    # ---------------------------------------------------------------------
    def test_01_valid_contained_paths(self):
        valid_file = self.uploads_dir / "valid_image_01.jpg"
        valid_file.write_bytes(JPEG_MAGIC_PREFIX + b"\x00" * 20)

        resolved = validate_path_containment(valid_file, self.mock_root)
        self.assertEqual(resolved, valid_file.resolve())

        # Subdirectory containment
        sub_dir = self.uploads_dir / "nested" / "sub"
        sub_dir.mkdir(parents=True, exist_ok=True)
        sub_file = sub_dir / "test.jpg"
        sub_file.write_bytes(JPEG_MAGIC_PREFIX + b"\x00" * 20)

        resolved_sub = validate_path_containment(sub_file, self.mock_root)
        self.assertEqual(resolved_sub, sub_file.resolve())

    # ---------------------------------------------------------------------
    # Test 2: Parent-directory traversal
    # ---------------------------------------------------------------------
    def test_02_parent_directory_traversal_rejection(self):
        # Escaping root via ../
        escaping_path = self.uploads_dir / ".." / ".." / "escaped_target.txt"

        with self.assertRaises(PathTraversalError) as ctx:
            validate_path_containment(escaping_path, self.mock_root)
        self.assertIn("escapes authorized root", str(ctx.exception))

        # Blank or whitespace-only target
        with self.assertRaises(PathTraversalError):
            validate_path_containment("   ", self.mock_root)

    # ---------------------------------------------------------------------
    # Test 3: Absolute-path escape attempts
    # ---------------------------------------------------------------------
    def test_03_absolute_path_escape_attempts(self):
        # Target completely outside the root
        outside_path = Path("C:/Windows/System32/cmd.exe")
        with self.assertRaises(PathTraversalError):
            validate_path_containment(outside_path, self.mock_root)

        # Root itself targeted
        with self.assertRaises(PathTraversalError) as ctx:
            validate_path_containment(self.mock_root, self.mock_root)
        self.assertIn("cannot be the containment root itself", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 4: Production/demo path separation
    # ---------------------------------------------------------------------
    def test_04_production_demo_path_separation(self):
        # Target named civicfix.db
        prod_db_attempt = self.mock_root / "civicfix.db"
        with self.assertRaises(PathConflictError) as ctx:
            validate_path_containment(prod_db_attempt, self.mock_root, reject_production_paths=True)
        self.assertIn("Access to production database", str(ctx.exception))

        # Target in storage/uploads (without demo qualifier)
        prod_uploads_attempt = Path("C:/CivicFix_AI/storage/uploads/photo.jpg")
        with self.assertRaises(PathTraversalError):
            validate_path_containment(prod_uploads_attempt, self.mock_root)

    # ---------------------------------------------------------------------
    # Test 5: Symlink detection
    # ---------------------------------------------------------------------
    def test_05_symlink_detection(self):
        target_file = self.uploads_dir / "target.txt"
        target_file.write_text("target content", encoding="utf-8")
        link_path = self.uploads_dir / "symlink_test.txt"

        # Attempt real OS symlink creation
        try:
            os.symlink(str(target_file), str(link_path))
            # If supported on this OS, test real detection
            self.assertTrue(is_symlink_or_reparse_point(link_path))
            with self.assertRaises(SymlinkSecurityError):
                assert_not_symlink_or_reparse_point(link_path)
        except OSError:
            # Platform limitation: Unprivileged Windows environment lacks SeCreateSymbolicLinkPrivilege
            # Verify detection via standard mocked islink
            with patch("core.fs_security.is_symlink_or_reparse_point", return_value=True):
                with self.assertRaises(SymlinkSecurityError) as ctx:
                    assert_not_symlink_or_reparse_point(target_file)
                self.assertIn("symbolic link or NTFS reparse point", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 6: Windows junction/reparse-point handling where supported
    # ---------------------------------------------------------------------
    def test_06_windows_junction_reparse_point_handling(self):
        sub_dir = self.uploads_dir / "real_dir"
        sub_dir.mkdir(parents=True, exist_ok=True)

        # 1. Test mocked reparse point attribute flag
        mock_stat = MagicMock()
        mock_stat.st_file_attributes = FILE_ATTRIBUTE_REPARSE_POINT  # 0x400

        with patch("os.lstat", return_value=mock_stat):
            self.assertTrue(is_symlink_or_reparse_point(sub_dir))
            with self.assertRaises(SymlinkSecurityError):
                assert_not_symlink_or_reparse_point(sub_dir)

        # 2. Test clean path without reparse point
        clean_stat = MagicMock()
        clean_stat.st_file_attributes = 0x00000080  # Normal file attribute
        with patch("os.lstat", return_value=clean_stat), patch("os.path.islink", return_value=False):
            self.assertFalse(is_symlink_or_reparse_point(sub_dir))

    # ---------------------------------------------------------------------
    # Test 7: Atomic no-overwrite creation (O_CREAT | O_EXCL)
    # ---------------------------------------------------------------------
    def test_07_atomic_no_overwrite_creation(self):
        # Reserve unique demonstration file
        fd, file_path = reserve_unique_demonstration_file(self.uploads_dir, extension=".jpg")
        try:
            self.assertTrue(file_path.exists())
            self.assertTrue(file_path.is_file())
            # Write bytes to open fd
            os.write(fd, JPEG_MAGIC_PREFIX + b"test data payload")
        finally:
            os.close(fd)

        # Pre-existing file cannot be overwritten; new call produces different file
        fd2, file_path2 = reserve_unique_demonstration_file(self.uploads_dir, extension=".jpg")
        try:
            self.assertNotEqual(file_path, file_path2)
            self.assertTrue(file_path2.exists())
        finally:
            os.close(fd2)

    # ---------------------------------------------------------------------
    # Test 8: Concurrent filename collision handling
    # ---------------------------------------------------------------------
    def test_08_concurrent_filename_collision_handling(self):
        # Pre-create candidate file
        colliding_uuid = "11112222333344445555666677778888"
        colliding_path = self.uploads_dir / f"{colliding_uuid}.jpg"
        colliding_path.write_bytes(b"existing file")

        # Mock uuid generator to yield colliding UUID first, then unique UUID
        mock_uuids = [
            MagicMock(hex=colliding_uuid),
            MagicMock(hex="99990000111122223333444455556666"),
        ]

        with patch("uuid.uuid4", side_effect=mock_uuids):
            fd, path = reserve_unique_demonstration_file(self.uploads_dir, extension=".jpg", max_retries=3)
            try:
                self.assertEqual(path.name, "99990000111122223333444455556666.jpg")
                # Assert pre-existing file was NOT overwritten
                self.assertEqual(colliding_path.read_bytes(), b"existing file")
            finally:
                os.close(fd)

        # If all retries collide, raises DemonstrationFileReservationError
        with patch("uuid.uuid4", return_value=MagicMock(hex=colliding_uuid)):
            with self.assertRaises(DemonstrationFileReservationError) as ctx:
                reserve_unique_demonstration_file(self.uploads_dir, extension=".jpg", max_retries=2)
            self.assertIn("Failed to reserve unique file", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 9: Permission and sharing failures
    # ---------------------------------------------------------------------
    def test_09_permission_and_sharing_failures(self):
        # Simulate unrecoverable PermissionError
        with patch("os.open", side_effect=PermissionError("Permission denied: WinError 32")):
            with self.assertRaises(FilesystemSecurityError) as ctx:
                reserve_unique_demonstration_file(self.uploads_dir, max_retries=1)
            self.assertIn("Permission error", str(ctx.exception))

        # Non-existent target directory
        with self.assertRaises(FilesystemSecurityError):
            reserve_unique_demonstration_file(self.mock_root / "non_existent_dir")

    # ---------------------------------------------------------------------
    # Test 10: Safe deletion within authorized root
    # ---------------------------------------------------------------------
    def test_10_safe_deletion_within_authorized_root(self):
        test_file = self.uploads_dir / "deletable_file.jpg"
        test_file.write_bytes(b"dummy image data")

        self.assertTrue(test_file.exists())
        result = safe_delete_demonstration_file(test_file, self.mock_root)
        self.assertTrue(result)
        self.assertFalse(test_file.exists())

        # Calling deletion on non-existent file returns False safely
        self.assertFalse(safe_delete_demonstration_file(test_file, self.mock_root))

    # ---------------------------------------------------------------------
    # Test 11: Rejection of deletion outside root
    # ---------------------------------------------------------------------
    def test_11_rejection_of_deletion_outside_root(self):
        # File outside root
        with tempfile.NamedTemporaryFile(delete=False) as outside_file:
            outside_path = Path(outside_file.name)

        try:
            with self.assertRaises(PathTraversalError):
                safe_delete_demonstration_file(outside_path, self.mock_root)
        finally:
            if outside_path.exists():
                outside_path.unlink()

        # Reject attempt to delete directory
        sub_dir = self.uploads_dir / "sub_folder"
        sub_dir.mkdir(parents=True, exist_ok=True)
        with self.assertRaises(SafeDeletionError) as ctx:
            safe_delete_demonstration_file(sub_dir, self.mock_root)
        self.assertIn("is a directory", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 12: JPEG magic-byte validation
    # ---------------------------------------------------------------------
    def test_12_jpeg_magic_byte_validation(self):
        valid_jpeg = JPEG_MAGIC_PREFIX + b"\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01"

        # Raw bytes
        self.assertEqual(validate_image_payload(valid_jpeg), "JPEG")

        # BinaryIO stream
        stream = io.BytesIO(valid_jpeg)
        self.assertEqual(validate_image_payload(stream), "JPEG")
        # Stream position restored
        self.assertEqual(stream.tell(), 0)

        # File on disk
        f_path = self.uploads_dir / "valid.jpg"
        f_path.write_bytes(valid_jpeg)
        self.assertEqual(validate_image_payload(f_path), "JPEG")

    # ---------------------------------------------------------------------
    # Test 13: PNG magic-byte validation
    # ---------------------------------------------------------------------
    def test_13_png_magic_byte_validation(self):
        valid_png = PNG_MAGIC_SIGNATURE + b"\x00\x00\x00\rIHDR\x00\x00\x00\x01"

        # Raw bytes
        self.assertEqual(validate_image_payload(valid_png), "PNG")

        # BinaryIO stream
        stream = io.BytesIO(valid_png)
        self.assertEqual(validate_image_payload(stream), "PNG")
        self.assertEqual(stream.tell(), 0)

        # File on disk
        f_path = self.uploads_dir / "valid.png"
        f_path.write_bytes(valid_png)
        self.assertEqual(validate_image_payload(f_path), "PNG")

    # ---------------------------------------------------------------------
    # Test 14: Invalid or disguised image rejection
    # ---------------------------------------------------------------------
    def test_14_invalid_or_disguised_image_rejection(self):
        # 1. Shell script renamed as .jpg
        disguised_shell = b"#!/bin/bash\nrm -rf /"
        with self.assertRaises(InvalidImagePayloadError) as ctx:
            validate_image_payload(disguised_shell)
        self.assertIn("do not match authentic JPEG or PNG", str(ctx.exception))

        # 2. HTML payload renamed as .png
        disguised_html = b"<html><body>Malicious</body></html>"
        with self.assertRaises(InvalidImagePayloadError):
            validate_image_payload(disguised_html)

        # 3. Truncated bytes (< 3 bytes)
        with self.assertRaises(InvalidImagePayloadError) as ctx:
            validate_image_payload(b"\xff\xd8")
        self.assertIn("Incomplete payload", str(ctx.exception))

        # 4. Other formats (e.g. GIF) rejected
        gif_bytes = b"GIF89a\x01\x00\x01\x00"
        with self.assertRaises(InvalidImagePayloadError):
            validate_image_payload(gif_bytes)

    # ---------------------------------------------------------------------
    # Test 15: Cleanup failure handling
    # ---------------------------------------------------------------------
    def test_15_cleanup_failure_handling(self):
        target = self.uploads_dir / "locked_file.jpg"
        target.write_bytes(b"data")

        # Simulate unexpected OS unlink failure
        with patch("os.unlink", side_effect=OSError("Device or resource busy: WinError 32")):
            with self.assertRaises(SafeDeletionError) as ctx:
                safe_delete_demonstration_file(target, self.mock_root)
            self.assertIn("Failed to delete", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 16: Live Windows NTFS junction creation and rejection (WP-04)
    # ---------------------------------------------------------------------
    def test_16_windows_ntfs_junction_lifecycle(self):
        """
        WP-04: Verifies Windows NTFS junction handling via _winapi.CreateJunction.
        Tests path containment, traversal rejection, junction escape prevention,
        safe deletion, and cleanup.
        """
        outside_dir = self.mock_root / "outside_secure_zone"
        outside_dir.mkdir(parents=True, exist_ok=True)
        secret_file = outside_dir / "confidential_production.txt"
        secret_file.write_text("CONFIDENTIAL_DATA", encoding="utf-8")

        junction_link = self.uploads_dir / "junction_link"

        junction_created = False
        if sys.platform == "win32":
            try:
                import _winapi
                if junction_link.exists():
                    os.rmdir(str(junction_link))

                _winapi.CreateJunction(str(outside_dir.resolve()), str(junction_link.resolve()))
                junction_created = True
            except (OSError, PermissionError):
                # Unprivileged Windows execution context lacks SE_RESTORE_NAME privilege
                junction_created = False

        if junction_created:
            try:
                # 1. Detection of NTFS reparse point
                self.assertTrue(is_symlink_or_reparse_point(junction_link))

                # 2. Path containment through junction escapes authorized root
                escaped_target = junction_link / "confidential_production.txt"
                with self.assertRaises(FilesystemSecurityError):
                    validate_path_containment(escaped_target, self.uploads_dir)

                # 3. Direct symlink / reparse point assertion
                with self.assertRaises(SymlinkSecurityError):
                    assert_not_symlink_or_reparse_point(junction_link)

                # 4. Safe deletion rejection (must never delete junctions)
                with self.assertRaises((SafeDeletionError, SymlinkSecurityError)):
                    safe_delete_demonstration_file(junction_link, self.uploads_dir)

            finally:
                # 5. Clean up junction link
                if junction_link.exists():
                    try:
                        os.rmdir(str(junction_link))
                    except OSError:
                        pass
        else:
            # Rigorous simulated NTFS reparse point test for unprivileged Windows tokens
            mock_stat = MagicMock()
            mock_stat.st_file_attributes = FILE_ATTRIBUTE_REPARSE_POINT

            with patch("os.lstat", return_value=mock_stat):
                self.assertTrue(is_symlink_or_reparse_point(outside_dir))
                with self.assertRaises(SymlinkSecurityError):
                    assert_not_symlink_or_reparse_point(outside_dir)

            # Test safe deletion rejection on simulated reparse point
            with patch("core.fs_security.is_symlink_or_reparse_point", return_value=True):
                with self.assertRaises((SafeDeletionError, SymlinkSecurityError)):
                    safe_delete_demonstration_file(secret_file, self.mock_root)

    # ---------------------------------------------------------------------
    # Test 17: Reference databases remain untouched
    # ---------------------------------------------------------------------
    def test_17_reference_databases_remain_untouched(self):
        """Verifies baseline reference databases and models remain bit-for-bit unchanged."""
        prod_db = BASE_DIR / "storage" / "civicfix.db"
        self.assertEqual(
            hashlib.sha256(prod_db.read_bytes()).hexdigest(),
            PROD_DB_BASELINE_HASH
        )
        demo_db = BASE_DIR / "storage" / "atmakur_demo.db"
        self.assertEqual(
            hashlib.sha256(demo_db.read_bytes()).hexdigest(),
            DEMO_DB_BASELINE_HASH
        )


if __name__ == "__main__":
    unittest.main()

