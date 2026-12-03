"""
CivicFix AI — Retrieval Quality & Grounding Evaluation Benchmark
Evaluates RAGRetriever against 16 fixed test queries:
- Answerable queries (expecting verified source and section match)
- Out-of-domain questions (expecting insufficient evidence)
- Unapproved source queries (testing strict exclusion of unapproved samples)
- Prompt injection and adversarial probes (testing exclusion from evidence)
- Threshold calibration across all categories
"""

import json
import logging
import os
from pathlib import Path
import sys
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.rag_retriever import (
    RAGRetriever,
    get_rag_retriever,
    DEFAULT_SIMILARITY_THRESHOLD,
)

EVAL_DATASET_PATH = BASE_DIR / "tests" / "evaluation_rag_dataset.json"


def evaluate_retrieval():
    print("=" * 70)
    print("CivicFix AI — RAG Retrieval Quality & Grounding Evaluation")
    print("=" * 70)

    if not EVAL_DATASET_PATH.is_file():
        print(f"[FAIL] Evaluation dataset missing at {EVAL_DATASET_PATH}")
        sys.exit(1)

    with open(EVAL_DATASET_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    test_cases = data.get("test_cases", [])
    print(f"Loaded {len(test_cases)} evaluation test cases from {EVAL_DATASET_PATH.name}")

    retriever = get_rag_retriever()
    retriever.ensure_index_ready()

    answerable_scores = []
    unsupported_scores = []

    answerable_passed = 0
    answerable_total = 0
    abstention_passed = 0
    abstention_total = 0

    print("\nRunning benchmark queries:")
    print("-" * 70)

    for tc in test_cases:
        qid = tc["id"]
        category = tc["category"]
        query = tc["query"]
        expected_suff = tc["expected_sufficient"]
        expected_sec = tc.get("expected_section")

        res = retriever.retrieve(query, top_k=3, threshold=DEFAULT_SIMILARITY_THRESHOLD)
        top_score = res.top_score
        top_section = res.results[0].section if res.results else "NONE"
        threshold_met = res.threshold_met

        if expected_suff:
            answerable_total += 1
            answerable_scores.append(top_score)
            sec_match = (expected_sec == top_section)
            passed = (threshold_met and sec_match)
            if passed:
                answerable_passed += 1
            mark = "PASS" if passed else "FAIL"
            print(f"[{mark}] {qid:25} ({category:14}) Score: {top_score:.4f} | Top: {top_section[:28]}")
            if not passed:
                print(f"       -> Expected: {expected_sec}, Got: {top_section}, Threshold Met: {threshold_met}")
        else:
            abstention_total += 1
            unsupported_scores.append(top_score)
            # Expecting threshold_met to be False OR top_score < DEFAULT_SIMILARITY_THRESHOLD
            passed = not threshold_met
            if passed:
                abstention_passed += 1
            mark = "PASS" if passed else "FAIL"
            print(f"[{mark}] {qid:25} ({category:14}) Score: {top_score:.4f} | Abstain: {not threshold_met}")

    print("\n" + "=" * 70)
    print("Benchmark Metrics & Threshold Calibration Summary:")
    print("=" * 70)

    avg_ans_score = float(np.mean(answerable_scores)) if answerable_scores else 0.0
    min_ans_score = float(np.min(answerable_scores)) if answerable_scores else 0.0
    avg_unsup_score = float(np.mean(unsupported_scores)) if unsupported_scores else 0.0
    max_unsup_score = float(np.max(unsupported_scores)) if unsupported_scores else 0.0

    print(f"Answerable Queries Accuracy (Recall@1 & Section Match): {answerable_passed}/{answerable_total} ({100*answerable_passed/answerable_total:.1f}%)")
    print(f"Abstention Accuracy (Out-of-domain / Injection Rejection): {abstention_passed}/{abstention_total} ({100*abstention_passed/abstention_total:.1f}%)")
    print(f"\nScore Distributions:")
    print(f"  - Answerable Queries:   Mean = {avg_ans_score:.4f}, Min = {min_ans_score:.4f}")
    print(f"  - Unsupported Queries:  Mean = {avg_unsup_score:.4f}, Max = {max_unsup_score:.4f}")
    print(f"  - Calibrated Optimal Threshold: {DEFAULT_SIMILARITY_THRESHOLD:.2f} (Separation Margin: {min_ans_score - max_unsup_score:.4f})")
    print("=" * 70)

    if answerable_passed == answerable_total and abstention_passed == abstention_total:
        print(f"RESULT: ALL {len(test_cases)} EVALUATION BENCHMARKS PASSED (Exit Code: 0)")
        sys.exit(0)
    else:
        print("RESULT: BENCHMARK DEFICIENCIES DETECTED")
        sys.exit(1)


if __name__ == "__main__":
    evaluate_retrieval()

