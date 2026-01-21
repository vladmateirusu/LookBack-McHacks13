# data/preembed_faces.py
# Pre-embed all images in data/faces_400 using InsightFace (ArcFace in buffalo_sc),
# and save a fast-to-load embedding database for quick cosine-sim matching later.

import os
import json
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from insightface.app import FaceAnalysis

# ---------------------------
# Config
# ---------------------------
IN_DIR = Path("data/faces")
OUT_DIR = Path("data/embeddings")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Output files
DB_NPY = OUT_DIR / "faces_400_embeds.npy"        # float32 matrix (N, 512)
NAMES_JSON = OUT_DIR / "faces_400_names.json"    # list[str] aligned with rows
META_JSON = OUT_DIR / "faces_400_meta.json"      # det scores, timestamps, etc.

MODEL_NAME = "buffalo_sc"
DET_SIZE = (320, 320)          # keep consistent with your runtime
PROVIDERS = ["CPUExecutionProvider"]

IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


# ---------------------------
# InsightFace setup
# ---------------------------
print("Initializing FaceAnalysis (this may take a while)...")
app = FaceAnalysis(name=MODEL_NAME, providers=PROVIDERS)
app.prepare(ctx_id=-1, det_size=DET_SIZE)  # ctx_id=-1 => CPU

# ---------------------------
# Helpers (same logic as you use)
# ---------------------------
def ensure_min_size(bgr_img: np.ndarray, min_side: int = 320) -> np.ndarray:
    h, w = bgr_img.shape[:2]
    m = min(h, w)
    if m >= min_side:
        return bgr_img
    scale = float(min_side) / float(m)
    new_w = int(round(w * scale))
    new_h = int(round(h * scale))
    return cv2.resize(bgr_img, (new_w, new_h), interpolation=cv2.INTER_CUBIC)


def largest_face(faces) -> Optional[object]:
    if not faces:
        return None
    best = None
    best_area = -1.0
    for f in faces:
        x1, y1, x2, y2 = f.bbox
        area = max(0.0, (x2 - x1)) * max(0.0, (y2 - y1))
        if area > best_area:
            best_area = area
            best = f
    return best


def l2_normalize(v: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < eps:
        return v
    return v / n


def get_embedding_from_bgr(bgr_img: np.ndarray) -> Tuple[Optional[np.ndarray], Optional[float]]:
    img = ensure_min_size(bgr_img, min_side=320)
    faces = app.get(img)  # expects BGR
    face = largest_face(faces)
    if face is None:
        return None, None
    emb = face.embedding  # (512,)
    det_conf = float(getattr(face, "det_score", 0.0))
    return emb.astype(np.float32), det_conf


# ---------------------------
# Main
# ---------------------------
def main():
    if not IN_DIR.exists():
        raise SystemExit(f"Input directory does not exist: {IN_DIR.resolve()}")

    files = sorted([p for p in IN_DIR.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS])
    if not files:
        raise SystemExit(f"No images found in: {IN_DIR.resolve()}")

    print(f"Found {len(files)} images in {IN_DIR}")

    embeds: List[np.ndarray] = []
    names: List[str] = []
    meta: List[Dict] = []

    t0 = time.time()
    ok = 0
    fail = 0

    for i, p in enumerate(files, 1):
        img = cv2.imread(str(p), cv2.IMREAD_COLOR)
        if img is None:
            fail += 1
            meta.append({"file": p.name, "ok": False, "reason": "imread_failed"})
            continue

        emb, det_conf = get_embedding_from_bgr(img)
        if emb is None:
            fail += 1
            meta.append({"file": p.name, "ok": False, "reason": "no_face_detected"})
            continue

        emb = l2_normalize(emb).astype(np.float32)

        embeds.append(emb)
        names.append(p.stem)  # filename without extension, e.g. "first-last"
        meta.append({
            "file": p.name,
            "ok": True,
            "det_conf": det_conf,
            "shape": [int(img.shape[0]), int(img.shape[1])],
        })
        ok += 1

        if i % 50 == 0 or i == len(files):
            print(f"[{i}/{len(files)}] ok={ok} fail={fail}")

    if not embeds:
        raise SystemExit("No embeddings produced (all failed detection).")

    db = np.vstack(embeds).astype(np.float32)  # (N, 512)

    # Save
    np.save(DB_NPY, db)
    NAMES_JSON.write_text(json.dumps(names, indent=2))
    META_JSON.write_text(json.dumps({
        "created_unix": time.time(),
        "model_name": MODEL_NAME,
        "det_size": list(DET_SIZE),
        "providers": PROVIDERS,
        "input_dir": str(IN_DIR),
        "count_total_files": len(files),
        "count_ok": ok,
        "count_fail": fail,
        "rows": meta,
    }, indent=2))

    dt = time.time() - t0
    print("\nSaved embedding DB:")
    print(f" - {DB_NPY}   (shape={db.shape}, dtype={db.dtype})")
    print(f" - {NAMES_JSON} (len={len(names)})")
    print(f" - {META_JSON}")
    print(f"Done in {dt:.2f}s")


if __name__ == "__main__":
    main()
