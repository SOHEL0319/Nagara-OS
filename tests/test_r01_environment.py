"""
CivicFix AI — Stage 1 Isolated Unit Test Suite
File: tests/test_r01_environment.py

Tests all invariants of core/environment.py:
1. Valid production environment selection
2. Valid Atmakur demo environment selection
3. Missing environment selection (fail-closed)
4. Invalid environment value (fail-closed)
5. Environment path separation
6. Conflicting consumer constructor arguments
7. Missing or invalid required paths
8. Production/demo cross-environment path rejection
9. Immutable descriptor behavior (frozen dataclass)
10. Fail-closed singleton management
11. Pre-dotenv quarantine scanner permutations (bare, export, whitespace, comments)
12. Pre-dotenv scanner binary/malformed fail-closed behavior
13. Zero credential/secret leakage in error reporting
"""

from dataclasses import FrozenInstanceError
import os
from pathlib import Path
import tempfile
import unittest

from core.environment import (
    EnvironmentMode,
    EnvironmentDescriptor,
    EnvironmentConfigurationError,
    SecurityConfigurationError,
    PathConflictError,
    assert_no_dotenv_environment_injection,
    get_environment_descriptor,
    set_environment_descriptor,
    reset_environment_descriptor,
    validate_consumer_path_consistency,
)


class TestR01EnvironmentModule(unittest.TestCase):
    """Isolated unit tests for core/environment.py."""

    def setUp(self):
        """Prepare clean test environment before each test."""
        self._orig_env = os.environ.get("CIVICFIX_ENV")
        reset_environment_descriptor()
        self.temp_dir = tempfile.TemporaryDirectory(prefix="civicfix_test_env_")
        self.mock_root = Path(self.temp_dir.name)
        (self.mock_root / "storage").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        """Restore environment and clean up test directories."""
        reset_environment_descriptor()
        if self._orig_env is not None:
            os.environ["CIVICFIX_ENV"] = self._orig_env
        else:
            os.environ.pop("CIVICFIX_ENV", None)
        self.temp_dir.cleanup()

    # ---------------------------------------------------------------------
    # Test 1: Valid production environment selection
    # ---------------------------------------------------------------------
    def test_valid_production_environment_selection(self):
        os.environ["CIVICFIX_ENV"] = "PRODUCTION"
        desc = EnvironmentDescriptor.from_environment(repo_root=self.mock_root)

        self.assertEqual(desc.mode, EnvironmentMode.PRODUCTION)
        self.assertEqual(desc.db_path, (self.mock_root / "storage" / "civicfix.db").resolve())
        self.assertEqual(desc.uploads_dir, (self.mock_root / "storage" / "uploads").resolve())
        self.assertEqual(desc.annotated_dir, (self.mock_root / "storage" / "annotated").resolve())
        self.assertEqual(desc.exports_dir, (self.mock_root / "storage" / "exports").resolve())
        self.assertEqual(desc.temp_dir, (self.mock_root / "storage" / "temp").resolve())

    # ---------------------------------------------------------------------
    # Test 2: Valid Atmakur demo environment selection
    # ---------------------------------------------------------------------
    def test_valid_atmakur_demo_environment_selection(self):
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        desc = EnvironmentDescriptor.from_environment(repo_root=self.mock_root)

        self.assertEqual(desc.mode, EnvironmentMode.ATMAKUR_DEMO)
        self.assertEqual(desc.db_path, (self.mock_root / "storage" / "atmakur_demo.db").resolve())
        self.assertEqual(desc.uploads_dir, (self.mock_root / "storage" / "atmakur_demo_uploads").resolve())
        self.assertEqual(desc.annotated_dir, (self.mock_root / "storage" / "atmakur_demo_uploads" / "annotated").resolve())
        self.assertEqual(desc.exports_dir, (self.mock_root / "storage" / "atmakur_demo_exports").resolve())
        self.assertEqual(desc.temp_dir, (self.mock_root / "storage" / "atmakur_demo_temp").resolve())

    # ---------------------------------------------------------------------
    # Test 3: Missing environment selection fails closed
    # ---------------------------------------------------------------------
    def test_missing_environment_selection_fails_closed(self):
        os.environ.pop("CIVICFIX_ENV", None)
        with self.assertRaises(EnvironmentConfigurationError) as ctx:
            EnvironmentDescriptor.from_environment(repo_root=self.mock_root)
        self.assertIn("is not set", str(ctx.exception))
        self.assertIn("Fail-closed", str(ctx.exception))

        # Empty string also fails closed
        os.environ["CIVICFIX_ENV"] = "   "
        with self.assertRaises(EnvironmentConfigurationError):
            EnvironmentDescriptor.from_environment(repo_root=self.mock_root)

    # ---------------------------------------------------------------------
    # Test 4: Invalid environment value fails closed
    # ---------------------------------------------------------------------
    def test_invalid_environment_value_fails_closed(self):
        invalid_values = ["STAGING", "DEV", "TEST", "LOCAL", "PROD", "123", "atmakur"]
        for val in invalid_values:
            with self.subTest(val=val):
                os.environ["CIVICFIX_ENV"] = val
                with self.assertRaises(EnvironmentConfigurationError) as ctx:
                    EnvironmentDescriptor.from_environment(repo_root=self.mock_root)
                self.assertIn("Invalid", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 5: Environment path separation
    # ---------------------------------------------------------------------
    def test_environment_path_separation(self):
        os.environ["CIVICFIX_ENV"] = "PRODUCTION"
        prod_desc = EnvironmentDescriptor.from_environment(repo_root=self.mock_root)

        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        demo_desc = EnvironmentDescriptor.from_environment(repo_root=self.mock_root)

        self.assertNotEqual(prod_desc.db_path, demo_desc.db_path)
        self.assertNotEqual(prod_desc.uploads_dir, demo_desc.uploads_dir)
        self.assertNotEqual(prod_desc.annotated_dir, demo_desc.annotated_dir)
        self.assertNotEqual(prod_desc.exports_dir, demo_desc.exports_dir)
        self.assertNotEqual(prod_desc.temp_dir, demo_desc.temp_dir)

    # ---------------------------------------------------------------------
    # Test 6: Conflicting consumer constructor arguments
    # ---------------------------------------------------------------------
    def test_conflicting_consumer_constructor_arguments(self):
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        demo_desc = EnvironmentDescriptor.from_environment(repo_root=self.mock_root)

        # Consistent arguments pass without exception
        validate_consumer_path_consistency(
            descriptor=demo_desc,
            consumer_name="DatabaseManager",
            db_path=demo_desc.db_path,
            mode=EnvironmentMode.ATMAKUR_DEMO,
        )

        # Passing production db_path under demo descriptor must raise PathConflictError
        prod_db_path = self.mock_root / "storage" / "civicfix.db"
        with self.assertRaises(PathConflictError) as ctx:
            validate_consumer_path_consistency(
                descriptor=demo_desc,
                consumer_name="DatabaseManager",
                db_path=prod_db_path,
            )
        self.assertIn("does not match authoritative descriptor", str(ctx.exception))

        # Passing conflicting mode must raise PathConflictError
        with self.assertRaises(PathConflictError) as ctx:
            validate_consumer_path_consistency(
                descriptor=demo_desc,
                consumer_name="DatabaseManager",
                mode=EnvironmentMode.PRODUCTION,
            )
        self.assertIn("conflicts with authoritative descriptor mode", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 7: Missing or invalid required paths
    # ---------------------------------------------------------------------
    def test_missing_or_invalid_required_paths(self):
        # Invalid mode string passed to constructor directly
        with self.assertRaises(EnvironmentConfigurationError):
            EnvironmentDescriptor(
                mode="NON_EXISTENT_MODE",  # type: ignore
                db_path=self.mock_root / "storage" / "test.db",
                uploads_dir=self.mock_root / "storage" / "uploads",
                annotated_dir=self.mock_root / "storage" / "annotated",
                exports_dir=self.mock_root / "storage" / "exports",
                temp_dir=self.mock_root / "storage" / "temp",
            )

    # ---------------------------------------------------------------------
    # Test 8: Production/demo cross-environment path rejection
    # ---------------------------------------------------------------------
    def test_production_demo_cross_environment_path_rejection(self):
        # 1. ATMAKUR_DEMO mode rejecting production database name
        with self.assertRaises(PathConflictError) as ctx:
            EnvironmentDescriptor(
                mode=EnvironmentMode.ATMAKUR_DEMO,
                db_path=self.mock_root / "storage" / "civicfix.db",
                uploads_dir=self.mock_root / "storage" / "atmakur_demo_uploads",
                annotated_dir=self.mock_root / "storage" / "atmakur_demo_uploads" / "annotated",
                exports_dir=self.mock_root / "storage" / "atmakur_demo_exports",
                temp_dir=self.mock_root / "storage" / "atmakur_demo_temp",
            )
        self.assertIn("cannot point to production database", str(ctx.exception))

        # 2. ATMAKUR_DEMO mode rejecting production uploads directory name
        with self.assertRaises(PathConflictError) as ctx:
            EnvironmentDescriptor(
                mode=EnvironmentMode.ATMAKUR_DEMO,
                db_path=self.mock_root / "storage" / "atmakur_demo.db",
                uploads_dir=self.mock_root / "storage" / "uploads",
                annotated_dir=self.mock_root / "storage" / "atmakur_demo_uploads" / "annotated",
                exports_dir=self.mock_root / "storage" / "atmakur_demo_exports",
                temp_dir=self.mock_root / "storage" / "atmakur_demo_temp",
            )
        self.assertIn("cannot use standard production name 'uploads'", str(ctx.exception))

        # 3. PRODUCTION mode rejecting demonstration database name
        with self.assertRaises(PathConflictError) as ctx:
            EnvironmentDescriptor(
                mode=EnvironmentMode.PRODUCTION,
                db_path=self.mock_root / "storage" / "atmakur_demo.db",
                uploads_dir=self.mock_root / "storage" / "uploads",
                annotated_dir=self.mock_root / "storage" / "annotated",
                exports_dir=self.mock_root / "storage" / "exports",
                temp_dir=self.mock_root / "storage" / "temp",
            )
        self.assertIn("cannot point to demonstration database", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 9: Immutable descriptor behavior (Frozen Dataclass)
    # ---------------------------------------------------------------------
    def test_immutable_descriptor_behavior(self):
        os.environ["CIVICFIX_ENV"] = "PRODUCTION"
        desc = EnvironmentDescriptor.from_environment(repo_root=self.mock_root)

        with self.assertRaises(FrozenInstanceError):
            desc.mode = EnvironmentMode.ATMAKUR_DEMO  # type: ignore

        with self.assertRaises(FrozenInstanceError):
            desc.db_path = self.mock_root / "storage" / "other.db"  # type: ignore

    # ---------------------------------------------------------------------
    # Test 10: Fail-closed singleton management
    # ---------------------------------------------------------------------
    def test_fail_closed_singleton_management(self):
        reset_environment_descriptor()
        os.environ.pop("CIVICFIX_ENV", None)

        # Calling get_environment_descriptor when CIVICFIX_ENV is missing fails closed
        with self.assertRaises(EnvironmentConfigurationError):
            get_environment_descriptor()

        # Explicit set and get
        os.environ["CIVICFIX_ENV"] = "ATMAKUR_DEMO"
        desc = EnvironmentDescriptor.from_environment(repo_root=self.mock_root)
        set_environment_descriptor(desc)
        retrieved = get_environment_descriptor()
        self.assertIs(desc, retrieved)

        # Invalid type rejected
        with self.assertRaises(TypeError):
            set_environment_descriptor("INVALID_TYPE")  # type: ignore

    # ---------------------------------------------------------------------
    # Test 11: Pre-dotenv quarantine scanner permutations
    # ---------------------------------------------------------------------
    def test_dotenv_quarantine_scanner_permutations(self):
        test_cases = [
            ("CIVICFIX_ENV=PRODUCTION", True, "Standard assignment"),
            ("CIVICFIX_ENV = PRODUCTION", True, "Whitespace around delimiter"),
            ("export CIVICFIX_ENV=PRODUCTION", True, "Export with assignment"),
            ("CIVICFIX_ENV", True, "Bare declaration"),
            ("export CIVICFIX_ENV", True, "Bare export"),
            ("  CIVICFIX_ENV=PRODUCTION", True, "Leading whitespace"),
            ("CIVICFIX_ENV=PRODUCTION  ", True, "Trailing whitespace"),
            ("CIVICFIX_ENV=\"PRODUCTION\"", True, "Double quotes"),
            ("CIVICFIX_ENV='PRODUCTION'", True, "Single quotes"),
            ("CIVICFIX_ENV=PRODUCTION # note", True, "Inline comment"),
            ("CIVICFIX_ENV # bare note", True, "Bare with inline comment"),
            ("export CIVICFIX_ENV # note", True, "Bare export with comment"),
            ("CIVICFIX_ENV_EXTRA=VALUE", False, "Similarly named key with suffix"),
            ("# CIVICFIX_ENV=PRODUCTION", False, "Full-line comment"),
            ("   # CIVICFIX_ENV=PRODUCTION", False, "Indented comment"),
            ("OTHER_KEY=VALUE", False, "Unrelated standard key"),
            ("export OTHER_KEY=VALUE", False, "Unrelated key with export"),
            ("CIVICFIX_ENVIRONMENT=PRODUCTION", False, "Similarly named variable"),
        ]

        test_env_file = self.mock_root / "test.env"

        for line_content, should_reject, description in test_cases:
            with self.subTest(desc=description, line=line_content):
                test_env_file.write_text(line_content + "\n", encoding="utf-8")
                if should_reject:
                    with self.assertRaises(SecurityConfigurationError):
                        assert_no_dotenv_environment_injection(test_env_file)
                else:
                    # Should pass cleanly without exception
                    assert_no_dotenv_environment_injection(test_env_file)

    # ---------------------------------------------------------------------
    # Test 12: Pre-dotenv scanner binary/malformed fail-closed behavior
    # ---------------------------------------------------------------------
    def test_dotenv_scanner_binary_malformed_fail_closed(self):
        binary_file = self.mock_root / "binary.env"
        # Write invalid UTF-8 byte sequences
        with open(binary_file, "wb") as f:
            f.write(b"\xff\xfe\x00\x00CIVICFIX_ENV=HIDDEN_VALUE")

        with self.assertRaises(SecurityConfigurationError) as ctx:
            assert_no_dotenv_environment_injection(binary_file)
        self.assertIn("Unable to read or parse", str(ctx.exception))
        self.assertIn("Failing closed", str(ctx.exception))

    # ---------------------------------------------------------------------
    # Test 13: Zero credential/secret leakage in error reporting
    # ---------------------------------------------------------------------
    def test_dotenv_scanner_secret_redaction(self):
        secret_file = self.mock_root / "secret.env"
        secret_file.write_text("CIVICFIX_ENV=SECRET_TOKEN_VALUE_ABC_12345\n", encoding="utf-8")

        with self.assertRaises(SecurityConfigurationError) as ctx:
            assert_no_dotenv_environment_injection(secret_file)

        err_msg = str(ctx.exception)
        self.assertNotIn("SECRET_TOKEN_VALUE", err_msg)
        self.assertNotIn("ABC_12345", err_msg)
        self.assertIn("Forbidden key 'CIVICFIX_ENV' was detected", err_msg)


if __name__ == "__main__":
    unittest.main()

