# zoom_icon.py
from PIL import Image
from pathlib import Path

INPUT_PATH = Path("/Users/jacobleader/Downloads/Code/McHacks2026/LookBack/Media.xcassets/AppIcon.appiconset/icon.png")
ZOOM = 1.40  # 40% zoom-in

def zoom_in_keep_size(img: Image.Image, zoom: float) -> Image.Image:
    w, h = img.size
    new_w = int(round(w * zoom))
    new_h = int(round(h * zoom))

    # Scale up
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    # Center-crop back to original size
    left = (new_w - w) // 2
    top = (new_h - h) // 2
    right = left + w
    bottom = top + h

    return resized.crop((left, top, right, bottom))

def main():
    if not INPUT_PATH.exists():
        raise FileNotFoundError(f"Input file not found: {INPUT_PATH}")

    img = Image.open(INPUT_PATH)

    # Preserve alpha if present
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")

    out = zoom_in_keep_size(img, ZOOM)

    out_path = INPUT_PATH.with_name(INPUT_PATH.stem + "_zoom140.png")
    out.save(out_path, format="PNG", optimize=True)
    print(f"Saved: {out_path}")

if __name__ == "__main__":
    main()
