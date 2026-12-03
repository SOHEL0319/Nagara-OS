"""
CivicFix AI - Automated Pipeline for EXP10-B through EXP10-E,
Multi-Suite Evaluation, and Master Report Generation.
"""

import sys
import time
import subprocess
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
python_exe = repo_root / ".venv/Scripts/python.exe"

def run_cmd(cmd_list):
    print(f"\n>>> Running: {' '.join(cmd_list)}")
    t0 = time.time()
    res = subprocess.run(cmd_list, cwd=str(repo_root))
    dt = time.time() - t0
    print(f">>> Finished in {dt:.1f}s with code {res.returncode}")
    return res.returncode

def main():
    print("=== STARTING EXP10 ABLATIONS & EVALUATION PIPELINE ===")
    
    # Run EXP10-B, C, D, E sequentially
    for exp_target in ["EXP10_B", "EXP10_C", "EXP10_D", "EXP10_E"]:
        code = run_cmd([str(python_exe), "tools/train_exp10_experiments.py", exp_target])
        if code != 0:
            print(f"ERROR: {exp_target} failed with exit code {code}")
            sys.exit(code)
            
    # Run Evaluations
    print("\n=== RUNNING BENCHMARK EVALUATIONS ACROSS ALL SUITES ===")
    checkpoints = [
        ("models/CivicFix_Enhanced_EXP04_Transfer/weights/best.pt", "EXP04_Production_Baseline"),
        ("models/EXP10_A_Data_Baseline/weights/best.pt", "EXP10_A_Data_Baseline"),
        ("models/EXP10_B_Perspective/weights/best.pt", "EXP10_B_Perspective"),
        ("models/EXP10_C_Mosaic/weights/best.pt", "EXP10_C_Mosaic"),
        ("models/EXP10_D_Multiscale/weights/best.pt", "EXP10_D_Multiscale"),
        ("models/EXP10_E_Combined/weights/best.pt", "EXP10_E_Combined")
    ]
    
    for ckpt_rel, label in checkpoints:
        ckpt_p = repo_root / ckpt_rel
        if ckpt_p.exists():
            run_cmd([str(python_exe), "tools/evaluate_exp10_models.py", str(ckpt_p), label])
            
    # Compile Master Reports
    print("\n=== GENERATING COMPREHENSIVE EXPERIMENT REPORTS ===")
    run_cmd([str(python_exe), "tools/build_all_exp10_reports.py"])
    
    # Final Baseline Integrity Verification
    print("\n=== VERIFYING PROTECTED BASELINES ===")
    run_cmd([str(python_exe), "tools/verify_all_baselines.py"])
    
    print("\n=== FULL EXP10 EXECUTION COMPLETED SUCCESSFULLY ===")

if __name__ == "__main__":
    main()

