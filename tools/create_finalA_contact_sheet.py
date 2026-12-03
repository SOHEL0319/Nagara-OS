import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def create_finalA_contact_sheet():
    root = Path("c:/CivicFix_AI")
    staging = root / "dataset" / "CivicFix_EXP07_Challenge_Staging_Phase2_FinalA"
    out_dir = root / "reports" / "EXP07_design_review" / "challenge_acquisition_v2_finalA"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "finalA_contact_sheet.jpg"
    
    files = sorted(list((staging / "water_filled_potholes").glob("*.*")))
    
    tile_w, tile_h = 400, 300
    header_h = 50
    cat_header_h = 60
    cols = 3
    rows = (len(files) + cols - 1) // cols
    
    sheet_w = cols * tile_w
    sheet_h = cat_header_h + rows * (tile_h + header_h)
    
    sheet = Image.new('RGB', (sheet_w, sheet_h), color=(25, 28, 35))
    draw = ImageDraw.Draw(sheet)
    
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None
        
    draw.rectangle([0, 0, sheet_w, cat_header_h], fill=(30, 50, 75))
    draw.text((25, 20), f"CivicFix AI EXP07: Final Category A Replacement Candidates ({len(files)} Acquired)", fill=(255, 255, 255), font=font)
    
    for idx, f in enumerate(files):
        col = idx % cols
        row = idx // cols
        x = col * tile_w
        y = cat_header_h + row * (tile_h + header_h)
        
        cid = f.stem
        draw.rectangle([x, y, x + tile_w, y + header_h], fill=(18, 22, 28))
        draw.text((x + 10, y + 16), f"{cid} | {f.name}", fill=(0, 220, 255), font=font)
        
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
            
    sheet.save(out_path, quality=90)
    print(f"Saved FinalA contact sheet to {out_path} ({sheet_w}x{sheet_h})")

if __name__ == '__main__':
    create_finalA_contact_sheet()

