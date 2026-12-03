import os
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def create_corrective_contact_sheet():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_Corrections"
    out_dir = root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2_corrections"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "corrective_contact_sheet.jpg"
    
    # Copy manifests into report deliverables folder
    shutil.copy2(staging / "metadata" / "corrective_candidate_manifest.csv", out_dir / "corrective_candidate_manifest.csv")
    shutil.copy2(staging / "screening_logs" / "corrective_audit_log.csv", out_dir / "corrective_audit_log.csv")
    print("Copied manifest and audit log to deliverables directory.")

    cats = [
        ('water_filled_potholes', 'Category A: Water-Filled Potholes (CORR_A_01 - CORR_A_05)'),
        ('vehicle_wheel_negatives', 'Category B: Vehicle Wheels Hard Negatives (CORR_B_01 - CORR_B_05)'),
        ('municipal_utility_negatives', 'Category C: Municipal Utilities Hard Negatives (CORR_C_01 - CORR_C_05)')
    ]
    
    tile_w, tile_h = 360, 270
    header_h = 45
    cat_header_h = 55
    cols = 5
    
    sheet_w = cols * tile_w
    sheet_h = len(cats) * (cat_header_h + (tile_h + header_h))
    
    sheet = Image.new('RGB', (sheet_w, sheet_h), color=(25, 28, 35))
    draw = ImageDraw.Draw(sheet)
    
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None
        
    y_offset = 0
    for cat_dir_name, cat_title in cats:
        # Draw category banner
        draw.rectangle([0, y_offset, sheet_w, y_offset + cat_header_h], fill=(35, 45, 65))
        draw.text((20, y_offset + 18), cat_title, fill=(255, 255, 255), font=font)
        y_offset += cat_header_h
        
        cat_dir = staging / cat_dir_name
        files = sorted(list(cat_dir.glob("*.*")))
        
        for idx, f in enumerate(files):
            col = idx % cols
            x = col * tile_w
            y = y_offset
            
            cid = f.stem
            draw.rectangle([x, y, x + tile_w, y + header_h], fill=(18, 22, 28))
            draw.text((x + 10, y + 14), f"{cid} | {f.name}", fill=(0, 220, 255), font=font)
            
            try:
                with Image.open(f) as img:
                    img_rgb = img.convert('RGB')
                    img_rgb.thumbnail((tile_w, tile_h), Image.Resampling.LANCZOS)
                    thumb_w, thumb_h = img_rgb.size
                    pad_x = x + (tile_w - thumb_w) // 2
                    pad_y = y + header_h + (tile_h - thumb_h) // 2
                    sheet.paste(img_rgb, (pad_x, pad_y))
            except Exception as e:
                draw.text((x + 10, y + header_h + 50), f"Error: {e}", fill=(255, 50, 50), font=font)
                
        y_offset += tile_h + header_h
        
    sheet.save(out_path, quality=88)
    print(f"Saved corrective contact sheet to {out_path} ({sheet_w}x{sheet_h})")

if __name__ == '__main__':
    create_corrective_contact_sheet()

