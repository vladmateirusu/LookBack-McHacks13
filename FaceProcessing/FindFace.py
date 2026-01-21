import os
import json
import cv2
import numpy as np
from insightface.app import FaceAnalysis

# ---------------------------
# Paths
# ---------------------------
DATA_DIR = "data/faces"  # original images (fallback path)
PREEMBED_DIR = "data/embeddings"
PREEMBED_DB = os.path.join(PREEMBED_DIR, "faces_400_embeds.npy")
PREEMBED_NAMES = os.path.join(PREEMBED_DIR, "faces_400_names.json")

# ---------------------------
# ArcFace engine (InsightFace)
# ---------------------------
print("Initializing FaceAnalysis (this may take a while)...")

# Use same model you used for pre-embedding
app = FaceAnalysis(name="buffalo_sc", providers=["CPUExecutionProvider"])
app.prepare(ctx_id=-1, det_size=(320, 320))

# ---------------------------
# Helpers
# ---------------------------
def ensure_min_size(bgr_img, min_side=320):
    """
    If the image is tiny (e.g., 100x100), upscale it to help detection.
    Keeps aspect ratio.
    """
    h, w = bgr_img.shape[:2]
    m = min(h, w)
    if m >= min_side:
        return bgr_img

    scale = float(min_side) / float(m)
    new_w = int(round(w * scale))
    new_h = int(round(h * scale))
    return cv2.resize(bgr_img, (new_w, new_h), interpolation=cv2.INTER_CUBIC)


def largest_face(faces):
    """Return the face with the largest bbox area."""
    if not faces:
        return None
    best = None
    best_area = -1
    for f in faces:
        x1, y1, x2, y2 = f.bbox  # float coords
        area = max(0.0, (x2 - x1)) * max(0.0, (y2 - y1))
        if area > best_area:
            best_area = area
            best = f
    return best


def get_embedding_from_bgr(bgr_img):
    """
    Returns (embedding, det_conf) or (None, None).
    Embedding is 512-D float32.
    """
    img = ensure_min_size(bgr_img, min_side=320)
    faces = app.get(img)  # expects BGR
    face = largest_face(faces)
    if face is None:
        return None, None
    emb = face.embedding  # np.ndarray shape (512,)
    det_conf = float(getattr(face, "det_score", 0.0))
    return emb.astype(np.float32), det_conf


def l2_normalize(v, eps=1e-12):
    n = np.linalg.norm(v)
    if n < eps:
        return v
    return v / n


# ---------------------------
# In-memory DBs
#   - _db_live / _names_live: built from DATA_DIR at import time (old behavior)
#   - _db_pre / _names_pre: loaded lazily from pre-embedded files
# ---------------------------

# --- Live (build from DATA_DIR) ---
_face_embeddings = []
_face_names = []

if os.path.isdir(DATA_DIR):
    for filename in os.listdir(DATA_DIR):
        if filename.lower().endswith((".jpg", ".jpeg", ".png")):
            filepath = os.path.join(DATA_DIR, filename)

            img = cv2.imread(filepath)  # BGR
            if img is None:
                continue

            emb, det_conf = get_embedding_from_bgr(img)
            if emb is None:
                continue

            emb = l2_normalize(emb)
            _face_embeddings.append(emb)

            name = os.path.splitext(filename)[0]
            _face_names.append(name)

if _face_embeddings:
    _db_live = np.vstack(_face_embeddings).astype(np.float32)  # (N,512)
else:
    _db_live = np.zeros((0, 512), dtype=np.float32)

_names_live = _face_names

# --- Pre-embedded (lazy load) ---
_db_pre = None          # np.ndarray (N,512)
_names_pre = None       # list[str]
_pre_load_error = None  # str or None


def _load_preembedded_if_needed():
    """
    Loads pre-embedded DB from:
      data/embeddings/faces_400_embeds.npy
      data/embeddings/faces_400_names.json
    into _db_pre and _names_pre exactly once.
    """
    global _db_pre, _names_pre, _pre_load_error

    if _db_pre is not None and _names_pre is not None:
        return True

    # Reset any prior error
    _pre_load_error = None

    if not os.path.exists(PREEMBED_DB) or not os.path.exists(PREEMBED_NAMES):
        _pre_load_error = (
            "Pre-embedded files not found. Expected:\n"
            f"  - {PREEMBED_DB}\n"
            f"  - {PREEMBED_NAMES}\n"
            "Run your pre-embedding script to generate them."
        )
        return False

    try:
        db = np.load(PREEMBED_DB).astype(np.float32)
        with open(PREEMBED_NAMES, "r") as f:
            names = json.load(f)

        if not isinstance(names, list):
            raise ValueError("names.json is not a list")

        if db.ndim != 2 or db.shape[1] != 512:
            raise ValueError(f"embeds.npy shape is invalid: {db.shape} (expected (N,512))")

        if db.shape[0] != len(names):
            raise ValueError(f"Row mismatch: embeds has {db.shape[0]} rows, names has {len(names)} entries")

        _db_pre = db
        _names_pre = names
        return True

    except Exception as e:
        _pre_load_error = f"Failed to load pre-embedded DB: {e}"
        _db_pre = np.zeros((0, 512), dtype=np.float32)
        _names_pre = []
        return False


def _select_db(use_pre_embeddings: bool):
    """
    Returns (db, names) according to requested mode.
    Falls back to live DB if pre-embedded load fails.
    """
    if use_pre_embeddings:
        ok = _load_preembedded_if_needed()
        if ok and _db_pre is not None and _names_pre is not None and _db_pre.shape[0] > 0:
            return _db_pre, _names_pre

        # Fallback
        # (You can print/log _pre_load_error if you want visibility)
        return _db_live, _names_live

    return _db_live, _names_live


# ---------------------------
# Public API
# ---------------------------
def identify_face(bgr_img, sim_threshold=0.45, use_pre_embeddings=False):
    """
    Identify the largest face in a given OpenCV BGR image.
    Returns (name, confidence) or (None, None).

    use_pre_embeddings:
      - False (default): uses embeddings built from DATA_DIR at import time.
      - True: uses precomputed embeddings from data/embeddings/* for speed.
              If pre-embedded files are missing/invalid, falls back to live DB.

    confidence = cosine similarity * 100.
    sim_threshold: higher => stricter. Typical starting range: 0.35-0.55.
    """
    db, names = _select_db(bool(use_pre_embeddings))

    if db is None or db.shape[0] == 0:
        return None, None

    emb, det_conf = get_embedding_from_bgr(bgr_img)
    if emb is None:
        return None, None

    emb = l2_normalize(emb).astype(np.float32)

    sims = db @ emb
    best_idx = int(np.argmax(sims))
    best_sim = float(sims[best_idx])

    if best_sim >= sim_threshold:
        confidence = round(best_sim * 100.0, 2)
        return names[best_idx], confidence

    return None, None


def identify_embedding(embedding, sim_threshold=0.45, use_pre_embeddings=False):
    """
    Identify a person from a 512-d embedding (float32), using cosine similarity.

    use_pre_embeddings:
      - False (default): uses embeddings built from DATA_DIR at import time.
      - True: uses precomputed embeddings from data/embeddings/* for speed.

    Returns (name, confidence_percent) or (None, None).
    """
    db, names = _select_db(bool(use_pre_embeddings))

    if db is None or db.shape[0] == 0:
        return None, None

    emb = np.asarray(embedding, dtype=np.float32)
    if emb.shape != (512,):
        return None, None

    emb = l2_normalize(emb).astype(np.float32)

    sims = db @ emb
    best_idx = int(np.argmax(sims))
    best_sim = float(sims[best_idx])

    if best_sim >= sim_threshold:
        confidence = round(best_sim * 100.0, 2)
        return names[best_idx], confidence

    return None, None


def preembedding_status():
    """
    Optional helper for debugging:
    Returns dict about whether pre-embeddings are loaded/available.
    """
    loaded = (_db_pre is not None and _names_pre is not None)
    count = int(_db_pre.shape[0]) if loaded and _db_pre is not None else 0
    return {
        "preembed_loaded": loaded,
        "preembed_count": count,
        "preembed_db_path": PREEMBED_DB,
        "preembed_names_path": PREEMBED_NAMES,
        "preembed_last_error": _pre_load_error,
        "live_count": int(_db_live.shape[0]),
        "data_dir": DATA_DIR,
    }
