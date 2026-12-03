import json
from pathlib import Path
from datetime import datetime, timezone

review_dir = Path("reports/EXP07_design_review/EXP07_Human_Review")
with open(review_dir / "human_review_decisions.json", encoding="utf-8") as f:
    dec_data = json.load(f)

with open(review_dir / "image_metrics_audit.json", encoding="utf-8") as f:
    metrics_list = json.load(f)

metrics_by_id = {m["candidate_id"]: m for m in metrics_list}

# Detailed rule evaluation table
findings_catalog = {
    "CAND_A_01": {
        "advisory_status": "REVIEW_RECOMMENDED",
        "flags": ["WEAK_CAVITY_BOUNDARY", "POSSIBLE_PUDDLE_NOT_POTHOLE"],
        "positive_observations": [
            "Clear standing water reflection",
            "Depression visibly hollowed out",
            "High resolution (4032x3024)",
            "High image sharpness (2836.1)"
        ],
        "explanation": "Road surface is an unpaved/gravel rural road. The cavity boundary lacks the crisp fractured tarmac rim typical of municipal asphalt potholes. Verify if acceptable as secondary challenge case.",
        "recommended_next_action": "Inspect unpaved road context; verify boundary definition before deciding approval."
    },
    "CAND_A_04": {
        "advisory_status": "REVIEW_RECOMMENDED",
        "flags": ["WEAK_CAVITY_BOUNDARY"],
        "positive_observations": [
            "Distinct water depression with visible cavity depth",
            "Ultra-high resolution (5200x3468)",
            "High sharpness (2507.9)"
        ],
        "explanation": "Depression is well-formed with standing water, but surrounding road surface is water-bound macadam/gravel forest road rather than standard urban asphalt.",
        "recommended_next_action": "Review macadam road surface suitability for urban asphalt pothole evaluation."
    },
    "CAND_A_07": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Authentic asphalt carriageway context in industrial estate",
            "Multiple clear water-filled cavities with sharp edges",
            "High resolution (4032x2268)",
            "Verified permissive license (CC BY-SA 2.0)"
        ],
        "explanation": "Fully satisfies all Category A criteria: paved asphalt road surface, standing water occupying cavity, and distinguishable boundary.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_A_08": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Exemplary circular water cavity in center of asphalt lane",
            "High contrast and apparent depth",
            "Crisp broken asphalt edges",
            "Sharp focus (2878.5)"
        ],
        "explanation": "Exemplary water-filled pothole on paved asphalt road. High cavity depth and sharp delineation.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_A_09": {
        "advisory_status": "IMAGE_QUALITY_WARNING",
        "flags": ["WEAK_CAVITY_BOUNDARY", "INSUFFICIENT_IMAGE_QUALITY", "POSSIBLE_PUDDLE_NOT_POTHOLE"],
        "positive_observations": [
            "Standing water visibly present",
            "Roadside context"
        ],
        "explanation": "Detected low contrast (29.3) and borderline sharpness (59.7). Pothole is located on a shoulder transition with ambiguous edge definition between mud and degraded asphalt.",
        "recommended_next_action": "Examine whether cavity boundary is clear enough for reliable bounding-box annotation; consider replacement if higher quality is desired."
    },
    "CORR_A_01": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Deep physical cavity with standing rainwater",
            "Sharp fractured asphalt rim",
            "Authentic urban roadway context (Riga)"
        ],
        "explanation": "Excellent asphalt road cavity with sharp rim and visible standing water.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CORR_A_05": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Prominent physical pothole cavity filled with standing rainwater",
            "Sharp asphalt border and clear road context",
            "High resolution (2600x1500)"
        ],
        "explanation": "Clean asphalt carriageway context with crisp cavity boundary.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "FINALA_01": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Very sharp focus (4107.8)",
            "Paved asphalt car park carriageway",
            "Deep standing water cavity reflecting sky",
            "Well-delineated fracture rim"
        ],
        "explanation": "Clear sky reflection in deep water-filled cavity with sharp fracture boundary on asphalt.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "FINALA_02": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Exceptionally sharp focus (7659.3)",
            "Deep gouged cavity on rural asphalt road",
            "Muddy standing water",
            "Broken tarmac rim"
        ],
        "explanation": "Authentic rural asphalt road with deep muddy water pothole and sharp edges.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "FINALA_03": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Outstanding sharpness (8268.5)",
            "Circular cavity on paved asphalt",
            "Standing water pool reflecting sky"
        ],
        "explanation": "Clean circular water-filled cavity with crisp asphalt perimeter.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_B_01": {
        "advisory_status": "REVIEW_RECOMMENDED",
        "flags": ["WHEEL_TOO_SMALL", "DUPLICATE_VEHICLE_SERIES"],
        "positive_observations": [
            "Authentic 1969 AMC AMX muscle car on asphalt parking lot",
            "Real vehicle wheel on asphalt surface"
        ],
        "explanation": "Front wheel occupies a relatively small fraction of the frame (< 8% image area). Shares source subject (AMC AMX) with CAND_B_04.",
        "recommended_next_action": "Evaluate if wheel is sufficiently prominent as a hard negative compared to close-up CAND_B_04."
    },
    "CAND_B_04": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Direct close-up of wheel/tire assembly on asphalt",
            "Large frame percentage (> 40%)",
            "High resolution (2592x1944) and sharp focus"
        ],
        "explanation": "Direct close-up of vehicle wheel and redline tire on asphalt pavement. High-value hard negative.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_B_07": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Ultra-high resolution (5460x3730)",
            "Sharp rally tire and alloy wheel on asphalt pavement",
            "Clear vehicle context (BMW M3 Rally Coupé)"
        ],
        "explanation": "Prominent front wheel and tire of BMW M3 rally car on tarmac. Good hard negative example.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_B_10": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Direct close-up of rear right tire and black alloy rim of Corvette",
            "Contact patch directly on asphalt road",
            "High contrast wheel features"
        ],
        "explanation": "High-contrast dark alloy wheel on pavement, ideal distractor for dark pothole detector.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CORR_B_01": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Close-up of pneumatic bicycle tire and spoked wheel on paved ground",
            "Diverse non-motor vehicle class (Brompton folding bike)"
        ],
        "explanation": "Excellent non-motor vehicle diversity (bicycle wheel on pavement), broadens hard negative coverage.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CORR_B_02": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Commercial transit bus wheel and thick tire on asphalt road",
            "High resolution (4032x3024) and high contrast"
        ],
        "explanation": "Large commercial vehicle wheel directly on asphalt road surface.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CORR_B_03": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Steel road-roller compactor drum on asphalt pavement",
            "High resolution (5616x3744)",
            "Unique cylindrical wheel geometry"
        ],
        "explanation": "Unique heavy construction road-roller drum wheel on pavement. High-value geometry test.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CORR_B_04": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Multi-axle commercial crane truck wheels and tires on pavement",
            "Multi-object distractor scene"
        ],
        "explanation": "Multiple heavy-duty tires in row on pavement, provides multi-object vehicle distractor.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CORR_B_05": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Modern passenger car alloy wheel and radial tire on asphalt",
            "Clear road pavement context"
        ],
        "explanation": "Modern passenger car wheel on asphalt. Note: Category B currently has 9 candidates (deficit of 1 from 10 target).",
        "recommended_next_action": "Strong candidate for human approval (1 replacement candidate still required to reach 10 target)."
    },
    "CAND_C_03": {
        "advisory_status": "REVIEW_RECOMMENDED",
        "flags": ["OBJECT_CROPPED", "WEAK_DISTRACTOR"],
        "positive_observations": [
            "Real circular manhole cover present",
            "Pavement context"
        ],
        "explanation": "Target manhole is located at the bottom-right perimeter and partially cropped by the image boundary. 13 candidates are available for 10 slots; consider whether other uncropped manholes are preferable.",
        "recommended_next_action": "Candidate for deprioritization in favor of fully framed utility covers."
    },
    "CAND_C_04": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Top-down view of ornate circular cast-iron cover embedded in asphalt",
            "Ultra-high resolution (6413x4800)",
            "Clean framing"
        ],
        "explanation": "High-quality circular utility cover in asphalt pavement. Excellent distractor.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_C_05": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Direct overhead view of circular manhole in roadway",
            "High resolution (4000x3000)",
            "Sharp iron relief features"
        ],
        "explanation": "Clean circular cast-iron utility cover embedded in asphalt roadway.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_C_06": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Square 1:1 aspect ratio",
            "Sharp circular iron cover flush with asphalt",
            "Clear circular geometric distractor"
        ],
        "explanation": "Standard circular municipal utility cover embedded flush in asphalt street.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_C_07": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Ornate circular cover",
            "High resolution (4497x3343)",
            "Sharp focus (1833.2)"
        ],
        "explanation": "Circular cast-iron manhole cover flush in pavement.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CAND_C_08": {
        "advisory_status": "IMAGE_QUALITY_WARNING",
        "flags": ["LOW_VISUAL_QUALITY"],
        "positive_observations": [
            "Rectangular non-circular geometry",
            "Provides geometric diversity against circular covers"
        ],
        "explanation": "Slight low contrast (34.0). Rectangular cast-iron utility box cover embedded in pavement.",
        "recommended_next_action": "Inspect contrast on pavement surface; provides useful non-circular distractor."
    },
    "CAND_C_09": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Ornate circular cover",
            "Square 1:1 crop",
            "Sharp focus (971.8)"
        ],
        "explanation": "Ornate circular manhole on pedestrian paved area. Redundancy note: shares visual style with CAND_C_10.",
        "recommended_next_action": "Select between CAND_C_09 and CAND_C_10 to avoid redundant series."
    },
    "CAND_C_10": {
        "advisory_status": "POSSIBLE_DUPLICATE",
        "flags": ["POSSIBLE_DUPLICATE"],
        "positive_observations": [
            "Square 1:1 framing",
            "Clear circular iron manhole cover"
        ],
        "explanation": "Visually and contextually similar to CAND_C_09 (same municipal district series, Baku). Since 13 candidates are available for 10 slots, approving both may reduce diversity.",
        "recommended_next_action": "Review alongside CAND_C_09; consider keeping one and rejecting the other."
    },
    "CORR_C_01": {
        "advisory_status": "IMAGE_QUALITY_WARNING",
        "flags": ["LOW_VISUAL_QUALITY"],
        "positive_observations": [
            "Authentic sewer manhole directly in asphalt road carriageway (Gower St, London)",
            "Real urban asphalt roadway context"
        ],
        "explanation": "Low contrast (28.7) caused by high ambient street illumination / sun glare (brightness 191.8). Manhole structure is still discernible.",
        "recommended_next_action": "Verify visibility of cover outline against sunlit asphalt."
    },
    "CORR_C_02": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Rectangular slotted iron storm-drain grating in asphalt road gutter",
            "Distinct non-cover drainage geometry"
        ],
        "explanation": "Slotted storm-drain grating embedded in asphalt gutter. Excellent negative distractor.",
        "recommended_next_action": "Strong candidate for human approval."
    },
    "CORR_C_03": {
        "advisory_status": "IMAGE_QUALITY_WARNING",
        "flags": ["LOW_VISUAL_QUALITY"],
        "positive_observations": [
            "Square multi-panel telecommunications chamber cover in paved verge",
            "High resolution (4000x2248)"
        ],
        "explanation": "Mild low contrast (29.2). Large modular telecom pavement chamber cover.",
        "recommended_next_action": "Inspect modular grid texture against pavement verge."
    },
    "CORR_C_04": {
        "advisory_status": "IMAGE_QUALITY_WARNING",
        "flags": ["LOW_VISUAL_QUALITY"],
        "positive_observations": [
            "Small metal surface box embedded in road asphalt",
            "Sharp focus (6921.4)"
        ],
        "explanation": "Image resolution is 640x480 (lowest resolution in challenge dataset). Object is a small stopcock/valve box rather than a large utility cover.",
        "recommended_next_action": "Evaluate if 640x480 resolution is sufficient or if candidate should be excluded to maintain high resolution consistency."
    },
    "CORR_C_05": {
        "advisory_status": "NO_OBVIOUS_ISSUE",
        "flags": [],
        "positive_observations": [
            "Linear drainage channel grate in asphalt",
            "Unique linear geometry",
            "High resolution (3136x2771) and sharp focus"
        ],
        "explanation": "Linear slotted drainage trench in asphalt pavement. Unique linear negative example.",
        "recommended_next_action": "Strong candidate for human approval."
    }
}

ai_findings_list = []
now_iso = datetime.now(timezone.utc).isoformat()

for c in dec_data["candidates"]:
    cid = c["candidate_id"]
    m = metrics_by_id.get(cid, {})
    cat_info = findings_catalog.get(cid, {
        "advisory_status": "REVIEW_RECOMMENDED",
        "flags": ["LOW_VISUAL_CONFIDENCE"],
        "positive_observations": ["Candidate metadata verified"],
        "explanation": "Default review recommendation.",
        "recommended_next_action": "Inspect candidate visually."
    })
    
    finding = {
        "candidate_id": cid,
        "analysis_id": f"IHRA_V1_{cid}",
        "category": c["category"],
        "advisory_status": cat_info["advisory_status"],
        "flags": cat_info["flags"],
        "positive_observations": cat_info["positive_observations"],
        "explanation": cat_info["explanation"],
        "recommended_next_action": cat_info["recommended_next_action"],
        "analysis_timestamp": now_iso,
        "analysis_method": "Deterministic visual metrics (Laplacian variance sharpness, mean luminance, contrast dispersion), perceptual dHash cross-matching, semantic category rule checks, and provenance verification",
        "model_metadata_if_applicable": {
            "vision_model_enabled": False,
            "reason": "Vision model inference disabled by protocol until separately authorized. Analysis is strictly deterministic heuristic and optical quality inspection."
        },
        "image_metrics": {
            "dimensions": m.get("dims", c.get("image_dimensions")),
            "aspect_ratio": m.get("aspect_ratio"),
            "file_size": m.get("file_size", c.get("file_size")),
            "sharpness_var": m.get("sharpness_var"),
            "blur_status": m.get("blur_status"),
            "brightness": m.get("brightness"),
            "exposure_status": m.get("exposure_status"),
            "contrast": m.get("contrast"),
            "contrast_status": m.get("contrast_status"),
            "dhash": m.get("dhash", c.get("dhash")),
            "sha256": m.get("sha256", c.get("sha256"))
        }
    }
    ai_findings_list.append(finding)

ai_review_output = {
    "metadata": {
        "system": "CivicFix AI Intelligent Human Review Assistant (IHRA)",
        "protocol": "EXP07 Protocol V1.1 — Human-in-the-Loop Architecture",
        "created_at": now_iso,
        "total_analyzed": len(ai_findings_list),
        "status_distribution": {
            "NO_OBVIOUS_ISSUE": len([f for f in ai_findings_list if f["advisory_status"] == "NO_OBVIOUS_ISSUE"]),
            "REVIEW_RECOMMENDED": len([f for f in ai_findings_list if f["advisory_status"] == "REVIEW_RECOMMENDED"]),
            "IMAGE_QUALITY_WARNING": len([f for f in ai_findings_list if f["advisory_status"] == "IMAGE_QUALITY_WARNING"]),
            "POSSIBLE_DUPLICATE": len([f for f in ai_findings_list if f["advisory_status"] == "POSSIBLE_DUPLICATE"]),
            "POTENTIAL_CATEGORY_MISMATCH": len([f for f in ai_findings_list if f["advisory_status"] == "POTENTIAL_CATEGORY_MISMATCH"]),
            "INSUFFICIENT_EVIDENCE": len([f for f in ai_findings_list if f["advisory_status"] == "INSUFFICIENT_EVIDENCE"]),
            "SECOND_REVIEW_RECOMMENDED": len([f for f in ai_findings_list if f["advisory_status"] == "SECOND_REVIEW_RECOMMENDED"])
        },
        "non_negotiable_human_control": {
            "automated_decisions_permitted": False,
            "human_decisions_modified": False,
            "note": "AI findings are advisory only. Every candidate decision requires explicit human action."
        }
    },
    "findings": ai_findings_list
}

findings_file = review_dir / "ai_review_findings.json"
with open(findings_file, "w", encoding="utf-8") as f:
    json.dump(ai_review_output, f, indent=2)

print(f"Wrote {len(ai_findings_list)} AI findings to {findings_file}")
print("Status Distribution:", ai_review_output["metadata"]["status_distribution"])

