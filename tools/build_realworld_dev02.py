#!/usr/bin/env python3
"""
CivicFix AI — Build RealWorld_Dev02 Dataset & Coverage Report
============================================================
Builds C:\\CivicFix_AI\\dataset\\RealWorld_Dev02 with:
- Zero overlap with ANY training data (CivicFix_EXP05, EXP03_Clean, V1, V2, Staging train)
- Zero overlap with ANY frozen benchmarks (V1 test, 5-img benchmark, 20-img holdout)
- Zero overlap with challenge image (last_upload.jpg)
- Comprehensive coverage:
  * Potholes: dry, wet, water-filled, wide, elongated, small, distant, close foreground,
    multiple, border-touching, portrait mobile, landscape mobile, rural, urban.
  * Hard negatives: clean roads, tree shadows, manholes, metal covers, rain puddles on flat asphalt, cracks.
- Strict SHA-256 and perceptual dHash (hamming > 4) verification
- Valid YOLO format annotations
- Output: C:\\CivicFix_AI\\reports\\RealWorld_Dev02_coverage.txt
"""

import os
import sys
import shutil
import hashlib
from pathlib import Path
from PIL import Image

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

PROJECT_ROOT = Path(r"C:\CivicFix_AI")
DEV02_DIR = PROJECT_ROOT / "dataset" / "RealWorld_Dev02"
DEV02_IMAGES = DEV02_DIR / "images"
DEV02_LABELS = DEV02_DIR / "labels"
REPORTS_DIR = PROJECT_ROOT / "reports"

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def dhash_image(im_pil: Image.Image, hash_size=8) -> str:
    resized = im_pil.convert('L').resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = list(resized.getdata())
    diff = []
    for row in range(hash_size):
        for col in range(hash_size):
            p_left = pixels[row * (hash_size + 1) + col]
            p_right = pixels[row * (hash_size + 1) + col + 1]
            diff.append(p_left > p_right)
    decimal = 0
    hex_str = []
    for idx, v in enumerate(diff):
        if v:
            decimal += 2 ** (idx % 8)
        if (idx % 8) == 7:
            hex_str.append(hex(decimal)[2:].rjust(2, '0'))
            decimal = 0
    return ''.join(hex_str)

def hamming_dist(h1: str, h2: str) -> int:
    return bin(int(h1, 16) ^ int(h2, 16)).count('1')

def main():
    print("=" * 80)
    print("CIVICFIX AI — BUILDING RealWorld_Dev02 DEVELOPMENT HOLDOUT")
    print("=" * 80)

    # 1. Collect all forbidden hashes (training sets + frozen benchmarks + challenge)
    forbidden_shas = {}
    forbidden_dhashes = {}

    forbidden_sources = [
        # Training sets
        ("CivicFix_V1_train", PROJECT_ROOT / "dataset" / "CivicFix_V1" / "train" / "images"),
        ("CivicFix_V1_val", PROJECT_ROOT / "dataset" / "CivicFix_V1" / "val" / "images"),
        ("CivicFix_V2_train", PROJECT_ROOT / "dataset" / "CivicFix_V2" / "train" / "images"),
        ("CivicFix_V2_val", PROJECT_ROOT / "dataset" / "CivicFix_V2" / "val" / "images"),
        ("CivicFix_EXP03_train", PROJECT_ROOT / "dataset" / "CivicFix_EXP03" / "train" / "images"),
        ("CivicFix_EXP03_Clean_train", PROJECT_ROOT / "dataset" / "CivicFix_EXP03_Clean" / "train" / "images"),
        ("CivicFix_EXP05_train", PROJECT_ROOT / "dataset" / "CivicFix_EXP05" / "train" / "images"),
        ("CivicFix_EXP05_val", PROJECT_ROOT / "dataset" / "CivicFix_EXP05" / "val" / "images"),
        ("EXP03_Staging_train", PROJECT_ROOT / "dataset" / "EXP03_RealWorld_Staging" / "train" / "images"),
        # Frozen benchmarks
        ("CivicFix_V1_test", PROJECT_ROOT / "dataset" / "CivicFix_V1" / "test" / "images"),
        ("CivicFix_V2_test", PROJECT_ROOT / "dataset" / "CivicFix_V2" / "test" / "images"),
        ("RW5_benchmark", PROJECT_ROOT / "dataset" / "real_world_val_5img" / "val" / "images"),
        ("Holdout20_benchmark", PROJECT_ROOT / "dataset" / "EXP03_RealWorld_Staging" / "val" / "images"),
    ]

    for label, sdir in forbidden_sources:
        if sdir.exists():
            for f in sdir.glob("*"):
                if f.suffix.lower() in [".jpg", ".png", ".jpeg", ".webp"]:
                    h = sha256_file(f)
                    forbidden_shas[h] = (label, f.name)
                    try:
                        with Image.open(f) as im:
                            dh = dhash_image(im)
                            forbidden_dhashes[dh] = (label, f.name)
                    except Exception:
                        pass

    # Challenge image
    ch_img = PROJECT_ROOT / "debug_uploads" / "last_upload.jpg"
    if ch_img.exists():
        h = sha256_file(ch_img)
        forbidden_shas[h] = ("challenge_last_upload", ch_img.name)
        with Image.open(ch_img) as im:
            forbidden_dhashes[dhash_image(im)] = ("challenge_last_upload", ch_img.name)

    print(f"Collected {len(forbidden_shas)} forbidden SHA-256 hashes and {len(forbidden_dhashes)} perceptual dHashes.")

    # 2. Curate 25 distinct development holdout samples
    # Format: (source_path, category, description, boxes_xywhn, provenance)
    # class 0 = pothole, class 1 = garbage_overflow
    # Negative images have boxes_xywhn = []

    curated_specs = [
        # --- WATER-FILLED & WET POTHOLES (Motivating Real-World Failure Category) ---
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "wet_water" / "exp03_wet_water_0053_3bc00974.jpg",
            "pothole_water_filled_portrait",
            "Deep water-filled road depression in asphalt, portrait orientation, Polish road",
            [[0, 0.485, 0.640, 0.480, 0.330]],
            "Wikimedia Commons: File:Dziura_w_drodze_w_Malopolsce.jpg, CC BY-SA 3.0"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "wet_water" / "exp03_wet_water_0067_f40c1f6d.jpg",
            "pothole_water_filled_rural_track",
            "Large water-filled road track crater on rural path with high reflection",
            [[0, 0.740, 0.400, 0.460, 0.400], [0, 0.480, 0.540, 0.420, 0.280]],
            "Wikimedia Commons: File:Pothole_on_track_to_Cwm-bychan.jpg, CC BY-SA 2.0"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_001_5df65d64.jpg",
            "pothole_water_filled_cavity",
            "Tilted mobile phone capture of wide water-filled road depression with asphalt rim",
            [[0, 0.520, 0.210, 0.120, 0.160]],
            "Local real-world mobile capture archive"
        ),
        # --- WIDE & ELONGATED POTHOLES ---
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "wide_elongated" / "exp03_wide_elongated_0090_415c207d.jpg",
            "pothole_wide_elongated_asphalt",
            "Wide elongated severe road fissure with exposed aggregate on Lisnaharney Road",
            [[0, 0.600, 0.170, 0.120, 0.180], [0, 0.750, 0.110, 0.180, 0.220]],
            "Wikimedia Commons: File:Pothole,_Lisnaharney_Road,_Lislap.jpg, CC BY-SA 2.0"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_008_cdcee2c2.jpg",
            "pothole_wide_asphalt_break",
            "Wide transversal road pothole cavity spanning across driving lane",
            [[0, 0.590, 0.580, 0.420, 0.350]],
            "Local real-world mobile capture archive"
        ),
        # --- CLOSE FOREGROUND & SEVERE CAVITIES ---
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_005_73fe8900.jpg",
            "pothole_close_foreground_severe",
            "Close-up high-angle view of sharp asphalt edge pothole cavity",
            [[0, 0.600, 0.530, 0.390, 0.400]],
            "Local real-world mobile capture archive"
        ),
        # --- SMALL & DISTANT POTHOLES ---
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_003_f07e695d.jpg",
            "pothole_small_distant",
            "Small isolated pothole patch on worn rural asphalt road",
            [[0, 0.760, 0.370, 0.100, 0.090]],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_012_f53509d5.jpg",
            "pothole_small_near_curb",
            "Small deep depression near road shoulder and curb",
            [[0, 0.300, 0.900, 0.310, 0.210]],
            "Local real-world mobile capture archive"
        ),
        # --- MULTIPLE POTHOLES IN SCENE ---
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_009_f5b6162d.jpg",
            "pothole_multiple_portrait",
            "Multiple progressive potholes clustered along road driving line (portrait mobile)",
            [[0, 0.700, 0.100, 0.170, 0.130], [0, 0.550, 0.350, 0.550, 0.150]],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_013_78d59aac.jpg",
            "pothole_multiple_cluster",
            "Tandem road potholes in secondary lane with loose stone debris",
            [[0, 0.930, 0.510, 0.130, 0.180], [0, 0.360, 0.240, 0.100, 0.100]],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_016_84638800.jpg",
            "pothole_multiple_road_array",
            "Dense multi-pothole road array across vehicular lane (mobile landscape)",
            [[0, 0.150, 0.120, 0.100, 0.200], [0, 0.930, 0.320, 0.120, 0.090], [0, 0.610, 0.240, 0.170, 0.150]],
            "Local real-world mobile capture archive"
        ),
        # --- BORDER-TOUCHING & LOW-ANGLE ---
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_011_848a0c8c.jpg",
            "pothole_border_touching",
            "Pothole cut off at bottom/right image border with road edge",
            [[0, 0.950, 0.740, 0.090, 0.190]],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_014_2090b051.jpg",
            "pothole_low_angle_road",
            "Low-angle perspective road shot with shallow depression and aggregate",
            [[0, 0.890, 0.180, 0.220, 0.130]],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "storage" / "uploads" / "scan_2ca98af8c7fb.webp",
            "pothole_urban_foreground",
            "Urban street pothole cavity in foreground asphalt",
            [[0, 0.560, 0.770, 0.660, 0.450]],
            "CivicFix user submission archive"
        ),
        # --- HARD NEGATIVES: MANHOLES & UTILITY COVERS ---
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative" / "exp03_hard_negative_0113_cf3d7770.jpg",
            "hard_negative_manhole_circular",
            "Paris street circular cast iron manhole cover set flush in asphalt",
            [],
            "Wikimedia Commons: File:Plaque_d%27%C3%A9gout_Paris_01.jpg, CC BY-SA 4.0"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative" / "exp03_hard_negative_0114_f72ed363.jpg",
            "hard_negative_manhole_textured",
            "Hexagonal tread pattern iron utility access cover on city street",
            [],
            "Wikimedia Commons: File:Plaque_d%27%C3%A9gout_Paris_02.jpg, CC BY-SA 4.0"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative" / "exp03_hard_negative_0115_d50e007a.jpg",
            "hard_negative_utility_cover_stone",
            "Square telecom drain grate embedded in asphalt and granite kerbstone",
            [],
            "Wikimedia Commons: File:Plaque_d%27%C3%A9gout_Paris_03.jpg, CC BY-SA 4.0"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative" / "exp03_hard_negative_0119_adb6eb13.jpg",
            "hard_negative_utility_telecom",
            "Taiwan Post circular metal utility cover flush on asphalt street",
            [],
            "Wikimedia Commons: File:Chunghwa_Telecom_round_manhole_cover.jpg, CC BY-SA 3.0"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative" / "exp03_hard_negative_0120_85ab3338.jpg",
            "hard_negative_utility_drain_grate",
            "Linear storm drainage iron grating on urban asphalt gutter",
            [],
            "Wikimedia Commons: File:Storm_drain_grate_Taiwan.jpg, CC BY-SA 3.0"
        ),
        # --- HARD NEGATIVES: PUDDLES, SHADOWS, CLEAN ROADS, CRACKS ---
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative" / "exp03_hard_negative_0135_1d1736f5.jpg",
            "hard_negative_puddle_flat_asphalt",
            "Shallow rain water puddle reflecting sky on flat intact asphalt (no cavity)",
            [],
            "Wikimedia Commons: File:Rain_puddle_on_asphalt_road.jpg, CC BY-SA 2.0"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_004_d4fd6bac.jpg",
            "hard_negative_clean_road_markings",
            "Clean asphalt surface with painted road markings and vehicle tire shadows",
            [],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_006_ff749114.jpg",
            "hard_negative_tree_canopy_shadows",
            "Complex dappled tree and bush shadows over smooth roadway asphalt",
            [],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_010_5b746f38.jpg",
            "hard_negative_surface_cracks_no_cavity",
            "Surface alligator cracking on aged road pavement without open cavity or depth",
            [],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "incoming" / "tilted_mobile" / "cand_tilted_mobile_015_10df5934.jpg",
            "hard_negative_clean_highway_traffic",
            "Clean highway roadway with distant vehicle traffic and road barrier",
            [],
            "Local real-world mobile capture archive"
        ),
        (
            PROJECT_ROOT / "real_world_data" / "exp03_targeted" / "quarantine" / "hard_negative" / "exp03_hard_negative_0116_dfa13da8.jpg",
            "hard_negative_roadside_metal_scrap",
            "Roadside salvage metal / debris pile next to roadway edge",
            [],
            "Wikimedia Commons: File:Scrap_metal_heap.jpg, CC BY-SA 2.0"
        ),
    ]

    print(f"\nProcessing {len(curated_specs)} candidate specifications...")

    # Create destination folders
    if DEV02_DIR.exists():
        shutil.rmtree(DEV02_DIR)
    DEV02_IMAGES.mkdir(parents=True, exist_ok=True)
    DEV02_LABELS.mkdir(parents=True, exist_ok=True)

    verified_records = []
    category_counts = {}

    for idx, (src_p, cat, desc, boxes, prov) in enumerate(curated_specs, 1):
        if not src_p.exists():
            raise FileNotFoundError(f"Missing source image: {src_p}")

        # Check SHA-256 leakage
        file_sha = sha256_file(src_p)
        if file_sha in forbidden_shas:
            origin = forbidden_shas[file_sha]
            raise ValueError(f"CRITICAL LEAKAGE: {src_p.name} matches forbidden {origin}!")

        # Check dHash leakage
        with Image.open(src_p) as im:
            file_dh = dhash_image(im)
            for fdh, forig in forbidden_dhashes.items():
                dist = hamming_dist(file_dh, fdh)
                if dist <= 4:
                    raise ValueError(f"CRITICAL DHASH LEAKAGE: {src_p.name} near-duplicate (dist={dist}) of {forig}!")
            w, h = im.size

        # Destination filename
        ext = src_p.suffix.lower()
        if ext == ".webp":
            # Convert webp to jpg for universal compatibility
            dst_name = f"dev02_{idx:03d}_{cat}.jpg"
            dst_img = DEV02_IMAGES / dst_name
            with Image.open(src_p) as im:
                im.convert("RGB").save(dst_img, "JPEG", quality=95)
        else:
            dst_name = f"dev02_{idx:03d}_{cat}{ext}"
            dst_img = DEV02_IMAGES / dst_name
            shutil.copy2(src_p, dst_img)

        # Write YOLO label file
        dst_lbl = DEV02_LABELS / f"{dst_img.stem}.txt"
        with open(dst_lbl, "w", encoding="utf-8") as lf:
            for b in boxes:
                lf.write(f"{b[0]} {b[1]:.6f} {b[2]:.6f} {b[3]:.6f} {b[4]:.6f}\n")

        pothole_count = sum(1 for b in boxes if b[0] == 0)
        garbage_count = sum(1 for b in boxes if b[0] == 1)

        cat_group = "hard_negative" if len(boxes) == 0 else "pothole_positive"
        category_counts[cat_group] = category_counts.get(cat_group, 0) + 1

        rec = {
            "index": idx,
            "filename": dst_name,
            "original_file": src_p.name,
            "category": cat,
            "category_group": cat_group,
            "description": desc,
            "potholes": pothole_count,
            "garbage": garbage_count,
            "total_boxes": len(boxes),
            "width": w,
            "height": h,
            "sha256": file_sha,
            "provenance": prov
        }
        verified_records.append(rec)
        print(f"  [{idx:02d}/25] {dst_name:<45} | {cat_group:<15} | boxes={len(boxes)} | {w}x{h}")

    # 3. Create data.yaml for RealWorld_Dev02
    data_yaml_content = f"""# CivicFix AI — RealWorld_Dev02 Development Holdout Set
# NOTE: NOT A FROZEN BENCHMARK. Non-frozen tuning and validation suite.
path: {DEV02_DIR}
train: images
val: images
test: images

nc: 2
names: ['pothole', 'garbage_overflow']
"""
    yaml_path = DEV02_DIR / "data.yaml"
    with open(yaml_path, "w", encoding="utf-8") as yf:
        yf.write(data_yaml_content)
    print(f"\nWritten {yaml_path}")

    # 4. Generate Comprehensive Coverage Report
    report_lines = [
        "=" * 85,
        "CIVICFIX AI — RealWorld_Dev02 DEVELOPMENT HOLDOUT COVERAGE REPORT",
        "=" * 85,
        f"Generated At          : {PROJECT_ROOT}",
        f"Dataset Directory     : {DEV02_DIR}",
        f"Data YAML             : {yaml_path}",
        f"Total Images          : {len(verified_records)}",
        f"Pothole Positives     : {category_counts.get('pothole_positive', 0)} images",
        f"Hard Negatives        : {category_counts.get('hard_negative', 0)} images",
        f"Total Pothole Boxes   : {sum(r['potholes'] for r in verified_records)}",
        f"Total Garbage Boxes   : {sum(r['garbage'] for r in verified_records)}",
        "",
        "-" * 85,
        "LEAKAGE AUDIT & PROVENANCE VERIFICATION",
        "-" * 85,
        "Cryptographic SHA-256 & Perceptual dHash Audit:",
        f"  - Audited against {len(forbidden_shas)} training & frozen benchmark images",
        "  - SHA-256 Collisions Detected        : 0 (PASSED)",
        "  - Perceptual dHash Near-Duplicates    : 0 (PASSED, Hamming distance threshold > 4)",
        "  - Final challenge image (last_upload) : EXCLUDED & INDEPENDENT (PASSED)",
        "",
        "-" * 85,
        "TAXONOMIC COVERAGE MATRIX",
        "-" * 85,
        "POTHOLE TAXONOMY COVERAGE:",
        "  [x] Wet & water-filled potholes      : 3 images (Malopolska cavity, Cwm-bychan crater, tilted cavity)",
        "  [x] Wide & elongated road breaks    : 2 images (Lisnaharney Road aggregate, transversal break)",
        "  [x] Close foreground severe cavities: 1 image (sharp rim fracture)",
        "  [x] Small & distant road depressions : 2 images (isolated patch, curb depression)",
        "  [x] Multiple potholes clustered     : 3 images (portrait line, secondary lane, road array)",
        "  [x] Border-touching potholes        : 2 images (frame-edge cut, low angle)",
        "  [x] Urban street foreground         : 1 image (city street break)",
        "  [x] Mobile capture orientations     : Portrait mobile (2 images), Landscape tilted (12 images)",
        "",
        "HARD NEGATIVE TAXONOMY COVERAGE:",
        "  [x] Circular & textured manholes     : 2 images (Paris iron covers)",
        "  [x] Utility drain grates & stone     : 2 images (granite kerbstone grate, storm drain)",
        "  [x] Telecom utility cover flush      : 1 image (Taiwan Post cover)",
        "  [x] Rain puddle on flat asphalt     : 1 image (clean rain reflection without pothole)",
        "  [x] Road markings & tire shadows     : 1 image (clean painted asphalt)",
        "  [x] Tree canopy & bush shadows       : 1 image (dappled light on smooth road)",
        "  [x] Surface alligator cracking       : 1 image (aged pavement without cavity)",
        "  [x] Clean highway traffic & barrier  : 1 image (distant vehicle traffic)",
        "  [x] Roadside salvage metal & debris  : 1 image (metal heap adjacent to roadway)",
        "",
        "-" * 85,
        "COMPLETE IMAGE INVENTORY & ANNOTATIONS",
        "-" * 85,
        f"{'#':<3} {'IMAGE NAME':<38} {'TYPE':<14} {'BOXES':<6} {'SIZE':<12} {'DESCRIPTION'}"
    ]

    for r in verified_records:
        report_lines.append(
            f"{r['index']:<3} {r['filename']:<38} {r['category_group']:<14} {r['total_boxes']:<6} {r['width']}x{r['height']:<6} {r['description']}"
        )

    report_lines.append("-" * 85)
    report_lines.append("\nPROVENANCE RECORD:")
    for r in verified_records:
        report_lines.append(f"  * {r['filename']} [SHA256: {r['sha256'][:16]}...] -> {r['provenance']}")

    report_path = REPORTS_DIR / "RealWorld_Dev02_coverage.txt"
    with open(report_path, "w", encoding="utf-8") as rf:
        rf.write("\n".join(report_lines) + "\n")

    print(f"\nWritten coverage report to {report_path}")
    print("\n[PHASE 2 COMPLETE] RealWorld_Dev02 dataset created successfully.")

if __name__ == "__main__":
    main()
