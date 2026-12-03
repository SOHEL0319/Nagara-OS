"""
CivicFix AI — EXP11-03 Dataset Build Harness CLI Entry Point
Command-line interface for synthetic pre-flight validation and dry-run planning.
Default: Synthetic Dry-Run mode.
"""

import argparse
import sys
from pathlib import Path

# Add repo root to path
_REPO_ROOT = Path("C:/CivicFix_AI").resolve()
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.config import (
    HARNESS_ROOT,
    FIXTURES_DIR,
    REPORTS_DIR,
    GLOBAL_REPORTS_DIR
)
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.generators.synthetic_fixtures import SyntheticFixtureGenerator
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.core.build_planner import DryRunBuildPlanner
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.core.reporting import ReportGenerator
from EXP11_RealWorld_Domain_Adaptation.EXP11_03_Dataset_Build_Harness.validators.safety_guard import SafetyViolationError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CivicFix AI — EXP11-03 Synthetic Dataset Build Harness & Validation Engine"
    )
    parser.add_argument(
        "--synthetic-only",
        action="store_true",
        default=False,
        help="Mandatory safety flag certifying execution uses synthetic fixtures only."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Simulate validation and partitioning without writing dataset files (Default: True)."
    )
    parser.add_argument(
        "--generate-fixtures",
        action="store_true",
        default=False,
        help="Generate a fresh set of synthetic fixtures before running validation."
    )
    parser.add_argument(
        "--fixtures-dir",
        type=Path,
        default=FIXTURES_DIR,
        help=f"Directory for synthetic fixtures (default: {FIXTURES_DIR})"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPORTS_DIR,
        help=f"Directory for generated reports (default: {REPORTS_DIR})"
    )
    parser.add_argument(
        "--num-positive",
        type=int,
        default=12,
        help="Number of synthetic positive pothole images to generate (default: 12)"
    )
    parser.add_argument(
        "--num-negative",
        type=int,
        default=3,
        help="Number of synthetic certified clean road images to generate (default: 3)"
    )
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    print("=" * 75)
    print("CIVICFIX AI — EXP11-03 DATASET BUILD HARNESS & VALIDATION ENGINE")
    print("MODE: SYNTHETIC DRY-RUN ONLY")
    print("=" * 75)

    # 1. Enforce Mandatory Safety Flag
    if not args.synthetic_only:
        print("\n[CRITICAL ERROR] Execution blocked by Governance Policy Rule G-04:")
        print("  Task 2 requires explicit '--synthetic-only' flag.")
        print("  Real C5 annotation export and production dataset construction are strictly gated pending C6 QA closure.")
        return 2

    fixtures_dir = args.fixtures_dir.resolve()
    reports_dir = args.output_dir.resolve()
    reports_dir.mkdir(parents=True, exist_ok=True)
    GLOBAL_REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    certified_negatives = set()

    # 2. Optional: Generate synthetic fixtures
    if args.generate_fixtures or not (fixtures_dir / "raw_images").is_dir():
        print(f"\n[GENERATOR] Creating synthetic fixtures in: {fixtures_dir}")
        generator = SyntheticFixtureGenerator(root_dir=fixtures_dir)
        fixture_data = generator.build_synthetic_dataset_fixture(
            target_dir=fixtures_dir,
            num_positive=args.num_positive,
            num_negative=args.num_negative,
            num_clusters=3
        )
        certified_negatives = fixture_data["certified_negatives"]
        print(f"  + Generated {args.num_positive} synthetic positive samples.")
        print(f"  + Generated {args.num_negative} certified negative clean road samples.")
        print(f"  + Generated mock provenance manifest.")

    raw_images = fixtures_dir / "raw_images"
    raw_labels = fixtures_dir / "raw_labels"
    prov_path = fixtures_dir / "provenance_manifest.json"

    # 3. Execute Dry-Run Planning and Multi-Stage Validation
    print(f"\n[PLANNER] Executing multi-stage pre-flight validation...")
    planner = DryRunBuildPlanner(
        sandbox_root=HARNESS_ROOT,
        certified_negatives=certified_negatives
    )

    try:
        report = planner.plan_and_validate(
            images_dir=raw_images,
            labels_dir=raw_labels,
            provenance_manifest_path=prov_path if prov_path.exists() else None,
            synthetic_only=True
        )
    except SafetyViolationError as e:
        print(f"\n[SAFETY BREACH DETECTED]: {e}")
        return 1

    # 4. Generate Reports
    reporter = ReportGenerator()
    
    local_json = reports_dir / "EXP11_03_SYNTHETIC_VALIDATION_REPORT.json"
    local_md = reports_dir / "EXP11_03_IMPLEMENTATION_REPORT.md"
    
    global_json = GLOBAL_REPORTS_DIR / "EXP11_03_SYNTHETIC_VALIDATION_REPORT.json"
    global_md = GLOBAL_REPORTS_DIR / "EXP11_03_IMPLEMENTATION_REPORT.md"

    reporter.generate_json_report(report, local_json)
    reporter.generate_markdown_report(report, local_md)
    reporter.generate_json_report(report, global_json)
    reporter.generate_markdown_report(report, global_md)

    print(f"\n[REPORTING] Validation reports generated successfully:")
    print(f"  - Machine-readable JSON: {local_json}")
    print(f"  - Human-readable Markdown: {local_md}")

    # 5. Display Summary
    print("\n" + "=" * 75)
    print(f"EXECUTION SUMMARY: {'PASSED (COMPLIANT)' if report.is_valid else 'FAILED (ISSUES DETECTED)'}")
    print(f"  Images Evaluated:       {report.metrics.total_images}")
    print(f"  Bounding Boxes Checked: {report.metrics.total_boxes}")
    print(f"  Errors Detected:        {report.error_count}")
    print(f"  Warnings Detected:      {report.warning_count}")
    print(f"  Safety Checks:          {'VERIFIED 100%' if report.safety_checks_passed else 'FAILED'}")
    print(f"  Protected Baselines:    {'FROZEN & IMMUTABLE' if report.protected_baselines_verified else 'MUTATED'}")
    print("=" * 75)

    return 0 if report.is_valid else 1


if __name__ == "__main__":
    sys.exit(main())

