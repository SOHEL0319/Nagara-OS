"""
CivicFix AI - Remaining EXP10 Execution Pipeline
Waits for EXP10-B to complete, then trains and evaluates EXP10-C, D, E,
runs evaluations, compiles all reports, and verifies baseline integrity.
"""

import sys
import time
import subprocess
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
python_exe = repo_root / ".venv/Scripts/python.exe"

def run_cmd(cmd_list):
    print(f"\n=================================================================")
    print(f">>> Running: {' '.join(cmd_list)}")
    print(f"=================================================================")
    t0 = time.time()
    res = subprocess.run(cmd_list, cwd=str(repo_root))
    dt = time.time() - t0
    print(f">>> Finished in {dt:.1f}s with exit code {res.returncode}")
    if res.returncode != 0:
        print(f"FATAL: Command failed with exit code {res.returncode}")
        sys.exit(res.returncode)
    return res.returncode

def wait_for_exp10_b():
    summary_path = repo_root / "models/EXP10_B_Perspective/training_summary.json"
    print("Checking for EXP10-B completion...")
    while not summary_path.exists():
        time.sleep(10)
    print("EXP10-B completed successfully!")

def main():
    print("=== STARTING EXP10 REMAINING AUTOMATED PIPELINE ===")
    
    # 1. Wait for EXP10-B
    wait_for_exp10_b()
    
    # 2. Evaluate EXP10-B
    b_pt = repo_root / "models/EXP10_B_Perspective/weights/best.pt"
    if b_pt.exists():
        run_cmd([str(python_exe), "tools/evaluate_exp10_models.py", str(b_pt), "EXP10_B_Perspective"])
        
    # 3. Train & Evaluate EXP10-C
    run_cmd([str(python_exe), "tools/train_exp10_experiments.py", "EXP10_C"])
    c_pt = repo_root / "models/EXP10_C_Mosaic/weights/best.pt"
    if c_pt.exists():
        run_cmd([str(python_exe), "tools/evaluate_exp10_models.py", str(c_pt), "EXP10_C_Mosaic"])
        
    # 4. Train & Evaluate EXP10-D
    run_cmd([str(python_exe), "tools/train_exp10_experiments.py", "EXP10_D"])
    d_pt = repo_root / "models/EXP10_D_Multiscale/weights/best.pt"
    if d_pt.exists():
        run_cmd([str(python_exe), "tools/evaluate_exp10_models.py", str(d_pt), "EXP10_D_Multiscale"])
        
    # 5. Train & Evaluate EXP10-E
    run_cmd([str(python_exe), "tools/train_exp10_experiments.py", "EXP10_E"])
    e_pt = repo_root / "models/EXP10_E_Combined/weights/best.pt"
    if e_pt.exists():
        run_cmd([str(python_exe), "tools/evaluate_exp10_models.py", str(e_pt), "EXP10_E_Combined"])
        
    # 6. Compile All Master Reports
    run_cmd([str(python_exe), "tools/build_all_exp10_reports.py"])
    
    # 7. Final Baseline Verification
    run_cmd([str(python_exe), "tools/verify_all_baselines.py"])
    
    print("\n=== ALL EXP10 RUNS, EVALUATIONS, AND REPORTS COMPLETED SUCCESSFULLY ===")

if __name__ == "__main__":
    main()

