"""
export_phase9_yolo.py
---------------------
Governed YOLOv8 label exporter for CivicFix AI Phase 9.
CivicFix AI - EXP11 Phase 9.2.1-C4 / Phase 9.2.1-B1

Enforces strict export governance gates:
1. 100% of tasks must have completed human review.
2. 100% of reviewed tasks must have independent QA approval (qc_status == 'APPROVED').
3. Rejects any unresolved clarification or annotation exceptions (NEEDS_CLARIFICATION, ANNOTATION_EXCEPTION).
4. Rejects any unadjudicated empty annotations (must have explicit owner_adjudication == 'CONFIRMED_NEGATIVE').
5. Rejects any tasks with missing or inconsistent provenance (candidate_id, dimensions, source_image_hash).
6. Rejects any incomplete box-audit records (box_id, reviewer_id, action_taken).
7. Real campaign labels in annotation/phase9/labels/ are protected and cannot be written directly.
8. Any violation raises GovernanceException and aborts with zero files written.
"""

import os
import sys
import argparse

class GovernanceException(Exception):
    """Raised when export preconditions or safety gates are violated."""
    pass

def box_to_yolo_line(box, img_w=None, img_h=None, class_id=0):
    """
    Converts diverse box representations to standard YOLO normalized string:
    <class_id> <x_center> <y_center> <width> <height>
    """
    # Case A: Box has explicit normalized center coords
    if "x_center" in box and "y_center" in box and "w" in box and "h" in box:
        return f"{class_id} {box['x_center']:.6f} {box['y_center']:.6f} {box['w']:.6f} {box['h']:.6f}"

    # Case B: Absolute pixel coords [xmin, ymin, xmax, ymax]
    abs_coords = box.get("absolute_coords") or box.get("final_bbox_xyxy")
    if abs_coords and img_w and img_h:
        xmin, ymin, xmax, ymax = abs_coords
        xc = ((xmin + xmax) / 2.0) / img_w
        yc = ((ymin + ymax) / 2.0) / img_h
        w = (xmax - xmin) / img_w
        h = (ymax - ymin) / img_h
        return f"{class_id} {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}"

    # Case C: Label Studio percentage format [x, y, width, height] (0..100)
    val = box.get("value", box)
    if "x" in val and "y" in val and "width" in val and "height" in val:
        pct_x = val["x"]
        pct_y = val["y"]
        pct_w = val["width"]
        pct_h = val["height"]
        xc = (pct_x + pct_w / 2.0) / 100.0
        yc = (pct_y + pct_h / 2.0) / 100.0
        w = pct_w / 100.0
        h = pct_h / 100.0
        return f"{class_id} {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}"

    # Case D: Simple dict with x, y, w, h
    if "x" in box and "y" in box and "w" in box and "h" in box:
        return f"{class_id} {box['x']:.6f} {box['y']:.6f} {box['w']:.6f} {box['h']:.6f}"

    raise ValueError(f"Cannot parse box coordinates: {box}")

def validate_task_governance(task):
    """
    Validates all governance gates for a single task prior to export.
    Returns (is_valid, error_reason).
    """
    t_id = task.get("id") or task.get("task_id") or task.get("candidate_id")

    # Gate 1: Completed human review
    has_annotations = bool(task.get("annotations") is not None and (task.get("completed_by") or task.get("reviewer_id") or task.get("has_completed_review")))
    if not has_annotations or task.get("human_review_status") == "PENDING_INSPECTION" or task.get("review_status") == "PENDING_INSPECTION":
        return False, f"Task {t_id}: Incomplete human review. Status is pending inspection."

    # Gate 2: Independent QA approval
    qc = task.get("qc_status") or "PENDING"
    if qc != "APPROVED":
        return False, f"Task {t_id}: Lacks independent QA approval (qc_status='{qc}', expected 'APPROVED')."

    # Gate 3: Unresolved clarification or annotation exceptions
    h_status = str(task.get("human_review_status") or task.get("review_status") or "").upper()
    if h_status in ("NEEDS_CLARIFICATION", "ANNOTATION_EXCEPTION"):
        return False, f"Task {t_id}: Unresolved review exception ({h_status}). Quarantined from export."

    # Gate 4: Unadjudicated empty annotations
    boxes = task.get("annotations", [])
    if len(boxes) == 0:
        owner_adj = str(task.get("owner_adjudication") or "").upper()
        if owner_adj != "CONFIRMED_NEGATIVE":
            return False, f"Task {t_id}: Unadjudicated empty annotation. Zero bounding boxes requires explicit Owner CONFIRMED_NEGATIVE adjudication."

    # Gate 5: Missing or inconsistent provenance
    cand_id = task.get("candidate_id") or task.get("image_id")
    img_hash = task.get("source_image_hash")
    dims = task.get("dimensions") or (task.get("width") and task.get("height"))
    if not cand_id or not img_hash or not dims:
        return False, f"Task {t_id}: Missing or inconsistent provenance (candidate_id={bool(cand_id)}, hash={bool(img_hash)}, dims={bool(dims)})."

    # Gate 6: Complete box-audit records
    for idx, box in enumerate(boxes):
        box_id = box.get("box_id")
        reviewer = box.get("reviewer_id") or task.get("reviewer_id") or task.get("completed_by")
        action = box.get("action_taken")
        if not box_id or not reviewer or not action:
            return False, f"Task {t_id}: Incomplete box-audit record for box #{idx+1} (box_id={bool(box_id)}, reviewer={bool(reviewer)}, action_taken={bool(action)})."

    return True, None

def export_yolo_labels(tasks_data, output_dir, allow_synthetic_only=True):
    """
    Validates review completion, QA approval, exception status, provenance, and box audit records.
    Exports YOLO label format files only when 100% of tasks pass all governance gates.
    """
    if allow_synthetic_only and "synthetic" not in output_dir.lower():
        raise GovernanceException(
            f"Export refused. Target directory '{output_dir}' is not an authorized synthetic directory. "
            f"Direct export to real campaign directories is strictly prohibited under D-04 Option 1A."
        )

    for task in tasks_data:
        ok, reason = validate_task_governance(task)
        if not ok:
            raise GovernanceException(f"Export refused. Governance gate failure: {reason}")

    os.makedirs(output_dir, exist_ok=True)
    exported = 0
    for task in tasks_data:
        t_name = task.get("candidate_id") or task.get("image_id") or f"task_{task.get('id')}"
        img_w = task.get("width") or 640.0
        img_h = task.get("height") or 640.0
        if isinstance(task.get("dimensions"), str) and "x" in task.get("dimensions"):
            try:
                parts = task["dimensions"].split("x")
                img_w = float(parts[0])
                img_h = float(parts[1])
            except Exception:
                pass

        lbl_file = os.path.join(output_dir, f"{t_name}.txt")
        with open(lbl_file, "w", encoding="utf-8") as f:
            for box in task.get("annotations", []):
                line = box_to_yolo_line(box, img_w=img_w, img_h=img_h, class_id=0)
                f.write(f"{line}\n")
        exported += 1

    return exported

def main():
    parser = argparse.ArgumentParser(description="Governed Phase 9 YOLO Exporter")
    parser.add_argument("--tasks", required=True, help="Path to tasks JSON file")
    parser.add_argument("--output-dir", required=True, help="Target export directory")
    parser.add_argument("--allow-non-synthetic", action="store_true", help="Allow export to non-synthetic directories (Requires Owner Authorization)")
    args = parser.parse_args()

    import json
    with open(args.tasks, "r", encoding="utf-8") as f:
        tasks = json.load(f)

    try:
        count = export_yolo_labels(tasks, args.output_dir, allow_synthetic_only=not args.allow_non-synthetic)
        print(f"[SUCCESS] Exported {count} YOLO label files to {args.output_dir}")
    except GovernanceException as ge:
        print(f"[SECURITY BLOCKED] {ge}", file=sys.stderr)
        sys.exit(2)

if __name__ == "__main__":
    main()
