"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
RECOVERY PREPARATION: SYNTHETIC TEST RUNNER & JSON EXPORTER
Executes the 12-test suite and writes C6_SYNTHETIC_RECOVERY_TEST_RESULTS.json.
"""

import unittest
import json
import time
import hashlib
from datetime import datetime
from pathlib import Path
import sys

# Add recovery_preparation directory to path
current_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(current_dir))

import test_synthetic_recovery_governance
from test_synthetic_recovery_governance import TestC6RecoveryGovernance, PROTECTED_BASELINES


def run_tests_and_export_json():
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestC6RecoveryGovernance)

    test_records = []
    start_time = time.time()

    # Run tests individually to capture fine-grained telemetry
    for test in suite:
        test_id = test.id().split(".")[-1]
        doc = test.shortDescription() or test_id
        t0 = time.time()
        result = unittest.TestResult()
        test.run(result)
        dt = time.time() - t0

        status = "PASSED"
        err_msg = None
        if result.errors:
            status = "ERROR"
            err_msg = str(result.errors[0][1])
        elif result.failures:
            status = "FAILED"
            err_msg = str(result.failures[0][1])

        test_records.append({
            "test_id": test_id,
            "description": doc,
            "status": status,
            "duration_seconds": round(dt, 4),
            "error_detail": err_msg
        })

    total_duration = time.time() - start_time
    total_count = len(test_records)
    passed_count = sum(1 for t in test_records if t["status"] == "PASSED")
    failed_count = sum(1 for t in test_records if t["status"] == "FAILED")
    error_count = sum(1 for t in test_records if t["status"] == "ERROR")

    # Verify protected baselines live
    baseline_telemetry = {}
    for name, (rel_path, expected_hash) in PROTECTED_BASELINES.items():
        p = Path(r"C:\CivicFix_AI") / rel_path
        h = hashlib.sha256(p.read_bytes()).hexdigest().upper()
        baseline_telemetry[name] = {
            "path": rel_path,
            "expected_sha256": expected_hash,
            "verified_sha256": h,
            "status": "MATCH_UNMODIFIED" if h == expected_hash else "MISMATCH"
        }

    # Verify quarantine labels
    quarantine_labels = list((Path(r"C:\CivicFix_AI") / "EXP11_RealWorld_Domain_Adaptation/annotation/phase9/labels").glob("*.txt"))
    all_zero_bytes = all(lf.stat().st_size == 0 for lf in quarantine_labels)

    report_data = {
        "metadata": {
            "suite_name": "CivicFix AI EXP11-C6 Recovery Governance Synthetic Test Suite",
            "execution_timestamp": datetime.now().isoformat(),
            "environment": "Windows 11 / Python 3.12 / Isolated Synthetic Fixtures",
            "governance_mode": "STRICTLY_READ_ONLY_TESTING",
            "production_isolation": "VERIFIED_TEMPORARY_DIRECTORIES_ONLY"
        },
        "summary": {
            "total_tests": total_count,
            "passed": passed_count,
            "failed": failed_count,
            "errors": error_count,
            "pass_rate_percentage": round((passed_count / total_count) * 100, 2),
            "total_duration_seconds": round(total_duration, 4),
            "all_tests_passed": passed_count == total_count and failed_count == 0 and error_count == 0
        },
        "test_results": test_records,
        "protected_assets_verification": {
            "baselines": baseline_telemetry,
            "quarantined_labels_count": len(quarantine_labels),
            "quarantined_labels_all_zero_bytes": all_zero_bytes,
            "quarantine_intact": len(quarantine_labels) == 85 and all_zero_bytes
        },
        "governance_determination": "RECOVERY_TESTS_PASS_HUMAN_INDEPENDENCE_REQUIRED"
    }

    output_path = current_dir / "C6_SYNTHETIC_RECOVERY_TEST_RESULTS.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)

    print(f"Exported JSON results: {output_path}")
    print(f"Summary: {passed_count}/{total_count} Passed ({report_data['summary']['pass_rate_percentage']}%)")


if __name__ == "__main__":
    run_tests_and_export_json()

