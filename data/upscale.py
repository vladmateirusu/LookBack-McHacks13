# upscale_faces_x4.py
# Upscales all images in data/faces (typically 100x100) to 400x400 using an x4 super-resolution model (EDSR) via OpenCV DNN SuperRes.

import argparse
import os
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

try:
    import requests
except ImportError:
    requests = None


EDSR_X4_URL = "https://github.com/Saafke/EDSR_Tensorflow/raw/master/models/EDSR_x4.pb"

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def ensure_model(model_path: Path, url: str = EDSR_X4_URL) -> None:
    model_path.parent.mkdir(parents=True, exist_ok=True)
    if model_path.exists():
        return

    if requests is None:
        raise RuntimeError(
            "requests is not installed, so I can't auto-download the model.\n"
            f"Either: pip install requests\n"
            f"Or manually download EDSR_x4.pb from:\n{url}\n"
            f"and place it at:\n{model_path}"
        )

    print(f"[model] Downloading super-res model -> {model_path}")
    r = requests.get(url, stream=True, timeout=60)
    r.raise_for_status()
    tmp = model_path.with_suffix(model_path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        for chunk in r.iter_content(chunk_size=1 << 20):
            if chunk:
                f.write(chunk)
    tmp.replace(model_path)
    print("[model] Download complete.")


def load_sr(model_path: Path, model_name: str = "edsr", scale: int = 4):
    # Requires opencv-contrib-python
    if not hasattr(cv2, "dnn_superres"):
        raise RuntimeError(
            "Your OpenCV build doesn't include dnn_superres.\n"
            "Install: pip install opencv-contrib-python"
        )
    sr = cv2.dnn_superres.DnnSuperResImpl_create()
    sr.readModel(str(model_path))
    sr.setModel(model_name.lower(), int(scale))
    return sr


def imread_bgr(path: Path) -> Optional[np.ndarray]:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    return img


def force_to_100(img: np.ndarray) -> np.ndarray:
    # If your inputs are already 100x100, this is a no-op.
    if img.shape[0] == 100 and img.shape[1] == 100:
        return img
    return cv2.resize(img, (100, 100), interpolation=cv2.INTER_AREA)


def save_image(out_path: Path, img: np.ndarray) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(str(out_path), img)
    if not ok:
        raise RuntimeError(f"Failed to write: {out_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in_dir", default="data/faces", help="Input folder of 100x100 images")
    ap.add_argument("--out_dir", default="data/faces_400", help="Output folder for 400x400 images")
    ap.add_argument("--model_path", default="models/EDSR_x4.pb", help="Path to EDSR x4 .pb model")
    ap.add_argument("--no_download", action="store_true", help="Do not auto-download the model")
    ap.add_argument("--force_100", action="store_true", help="Resize inputs to 100x100 before upscaling")
    ap.add_argument("--overwrite", action="store_true", help="Overwrite existing outputs")
    args = ap.parse_args()

    in_dir = Path(args.in_dir)
    out_dir = Path(args.out_dir)
    model_path = Path(args.model_path)

    if not in_dir.exists():
        raise SystemExit(f"Input directory does not exist: {in_dir}")

    if not args.no_download:
        ensure_model(model_path)

    sr = load_sr(model_path, model_name="edsr", scale=4)

    files = [p for p in sorted(in_dir.iterdir()) if p.is_file() and p.suffix.lower() in IMG_EXTS]
    if not files:
        print(f"No images found in {in_dir}")
        return

    total = len(files)
    done = 0
    skipped = 0
    failed = 0

    for i, p in enumerate(files, 1):
        out_path = out_dir / p.name
        if out_path.exists() and not args.overwrite:
            skipped += 1
            continue

        try:
            img = imread_bgr(p)
            if img is None:
                print(f"[{i}/{total}] [fail] unreadable: {p.name}")
                failed += 1
                continue

            if args.force_100:
                img = force_to_100(img)

            # Super-res (x4). If input is 100x100 -> output is 400x400.
            up = sr.upsample(img)

            # Enforce exact 400x400 (safety) in case inputs weren't exactly 100x100.
            if up.shape[0] != 400 or up.shape[1] != 400:
                up = cv2.resize(up, (400, 400), interpolation=cv2.INTER_CUBIC)

            save_image(out_path, up)
            done += 1
            if i % 25 == 0 or i == total:
                print(f"[{i}/{total}] done={done} skipped={skipped} failed={failed}")

        except Exception as e:
            print(f"[{i}/{total}] [fail] {p.name}: {e}")
            failed += 1

    print(f"Finished. wrote={done}, skipped={skipped}, failed={failed}")
    print(f"Output folder: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
