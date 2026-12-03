import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def create_contact_sheet():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2"
    out_dir = root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "candidate_contact_sheet.jpg"
    
    cats = [
        ('water_filled_potholes', 'Category A: Water-Filled Potholes (CAND_A_01 - CAND_A_10)'),
        ('vehicle_wheel_negatives', 'Category B: Vehicle Wheels Hard Negatives (CAND_B_01 - CAND_B_10)'),
        ('municipal_utility_negatives', 'Category C: Municipal Utilities Hard Negatives (CAND_C_01 - CAND_C_10)')
    ]
    
    tile_w, tile_h = 320, 240
    header_h = 40
    cat_header_h = 50
    cols = 5
    rows_per_cat = 2
    
    sheet_w = cols * tile_w
    sheet_h = len(cats) * (cat_header_h + rows_per_cat * (tile_h + header_h))
    
    sheet = Image.new('RGB', (sheet_w, sheet_h), color=(30, 30, 30))
    draw = ImageDraw.Draw(sheet)
    
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None
        
    y_offset = 0
    for cat_dir_name, cat_title in cats:
        # Draw category banner
        draw.rectangle([0, y_offset, sheet_w, y_offset + cat_header_h], fill=(45, 55, 72))
        draw.text((20, y_offset + 15), cat_title, fill=(255, 255, 255), font=font)
        y_offset += cat_header_h
        
        cat_dir = staging / cat_dir_name
        files = sorted(list(cat_dir.glob("*.*")))
        
        for idx, f in enumerate(files):
            col = idx % cols
            row = idx // cols
            x = col * tile_w
            y = y_offset + row * (tile_h + header_h)
            
            # Draw cell header
            cid = f.stem
            draw.rectangle([x, y, x + tile_w, y + header_h], fill=(20, 24, 30))
            draw.text((x + 10, y + 12), f"{cid} | {f.name[:25]}", fill=(0, 220, 255), font=font)
            
            # Load and thumbnail image
            try:
                with Image.open(f) as img:
                    img_rgb = img.convert('RGB')
                    img_rgb.thumbnail((tile_w, tile_h), Image.Resampling.LANCZOS)
                    # center in tile
                    thumb_w, thumb_h = img_rgb.size
                    pad_x = x + (tile_w - thumb_w) // 2
                    pad_y = y + header_h + (tile_h - thumb_h) // 2
                    sheet.paste(img_rgb, (pad_x, pad_y))
            except Exception as e:
                draw.text((x + 10, y + header_h + 50), f"Error: {e}", fill=(255, 50, 50), font=font)
                
        y_offset += rows_per_cat * (tile_h + header_h)
        
    sheet.save(out_path, quality=85)
    print(f"Saved contact sheet to {out_path} ({sheet_w}x{sheet_h})")

if __name__ == '__main__':
    create_contact_sheet()

