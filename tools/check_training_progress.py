"""
Check current training progress in models/
"""
import os
import pandas as pd
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")

for exp_dir in sorted(repo_root.glob("models/EXP10_*")):
    if exp_dir.is_dir():
        res_csv = exp_dir / "results.csv"
        if res_csv.exists():
            df = pd.read_csv(res_csv)
            df.columns = df.columns.str.strip()
            print(f"\n[{exp_dir.name}] Total Epochs Logged: {len(df)}")
            cols = [c for c in ["epoch", "train/box_loss", "train/cls_loss", "metrics/precision(B)", "metrics/recall(B)", "metrics/mAP50(B)", "metrics/mAP50-95(B)"] if c in df.columns]
            print(df[cols].tail(5).to_string())
        else:
            print(f"\n[{exp_dir.name}] No results.csv yet")

