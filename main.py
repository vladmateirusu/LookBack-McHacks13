#!/usr/bin/env python3
import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from typing import Optional, Tuple, List, Dict

import cv2
import numpy as np


# -----------------------------
# Data models
# -----------------------------
@dataclass
class OverlayProfile:
    name: str
    bullets: List[str]

@dataclass
class Config:
    video_path: str
    profile_path: str
    out_path: str

    rotate: str = "none"          # none|ccw|cw|auto
    max_width: int = 1280
    detect_every: int = 5
    smooth_alpha: float = 0.35
    pad_frac: float = 0.08
    panel_frac: float = 0.40

    preview: bool = False
    realtime_preview: bool = True
    headless: bool = False


# -----------------------------
# Face detection (InsightFace if available, else Haar)
# -----------------------------
class FaceDetector:
    def __init__(self):
        self.mode = "haar"
        self.haar = None
        self.if_app = None

        try:
            from insightface.app import FaceAnalysis
            app = FaceAnalysis(name="buffalo_sc", providers=["CPUExecutionProvider"])
            app.prepare(ctx_id=-1, det_size=(320, 320))
            self.if_app = app
            self.mode = "insightface"
            return
        except Exception:
            pass

        haar_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        haar = cv2.CascadeClassifier(haar_path)
        if haar.empty():
            raise RuntimeError("No face detector available (InsightFace import failed; Haar failed).")
        self.haar = haar
        self.mode = "haar"

    def detect(self, bgr: np.ndarray) -> List[Dict]:
        if self.mode == "insightface":
            faces = self.if_app.get(bgr)
            out = []
            for f in faces:
                x1, y1, x2, y2 = [int(v) for v in f.bbox]
                score = float(getattr(f, "det_score", 1.0))
                out.append({"bbox": (x1, y1, x2, y2), "score": score})
            return out

        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        boxes = self.haar.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=4,
            minSize=(28, 28),
            flags=cv2.CASCADE_SCALE_IMAGE
        )
        out = []
        for (x, y, w, h) in boxes:
            out.append({"bbox": (int(x), int(y), int(x + w), int(y + h)), "score": 1.0})
        return out


# -----------------------------
# Profile loading (multi)
# -----------------------------
def load_profiles(path: str) -> List[OverlayProfile]:
    """
    Accepts:
      - JSON list: [ {name, bullets}, ... ]
      - or: { "profiles": [ ... ] }
    """
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict) and "profiles" in data:
        data = data["profiles"]

    if not isinstance(data, list):
        raise ValueError("profile.json must be a list, or an object with a 'profiles' list.")

    profiles: List[OverlayProfile] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "SUBJECT")).strip()
        bullets = item.get("bullets", [])
        if not isinstance(bullets, list):
            bullets = []
        bullets = [str(x).strip() for x in bullets if str(x).strip()]
        profiles.append(OverlayProfile(name=name, bullets=bullets))

    if not profiles:
        profiles = [OverlayProfile(name="SUBJECT", bullets=[])]
    return profiles


# -----------------------------
# Text + render helpers
# -----------------------------
def ascii_safe(s: str) -> str:
    """
    OpenCV default fonts are not Unicode-safe.
    This prevents weird glyph fallback (often displayed as ???).
    """
    s = s.replace("\t", " ").replace("\n", " ")
    # Normalize some common unicode punctuation to ascii
    s = s.replace("’", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    # Keep printable ASCII only
    return "".join(ch for ch in s if 32 <= ord(ch) <= 126)

def resize_max_width(bgr: np.ndarray, max_width: int) -> np.ndarray:
    if max_width <= 0:
        return bgr
    h, w = bgr.shape[:2]
    if w <= max_width:
        return bgr
    scale = max_width / float(w)
    nh = int(round(h * scale))
    return cv2.resize(bgr, (max_width, nh), interpolation=cv2.INTER_AREA)

def rotate_frame(bgr: np.ndarray, mode: str) -> np.ndarray:
    if mode == "ccw":
        return cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if mode == "cw":
        return cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
    return bgr

def bbox_center_x(bbox: Tuple[int,int,int,int]) -> float:
    x1, _, x2, _ = bbox
    return 0.5 * (x1 + x2)

def expand_bbox(bbox: Tuple[int,int,int,int], pad_frac: float, W: int, H: int) -> Tuple[int,int,int,int]:
    x1, y1, x2, y2 = bbox
    bw = max(1, x2 - x1)
    bh = max(1, y2 - y1)
    pad = int(round(max(bw, bh) * pad_frac))
    nx1 = max(0, x1 - pad)
    ny1 = max(0, y1 - pad)
    nx2 = min(W, x2 + pad)
    ny2 = min(H, y2 + pad)
    return nx1, ny1, nx2, ny2

def ema(prev: Optional[np.ndarray], new: Optional[np.ndarray], alpha: float) -> Optional[np.ndarray]:
    if new is None:
        return prev
    if prev is None:
        return new
    return (1.0 - alpha) * prev + alpha * new

def clamp_bbox(b: np.ndarray, W: int, H: int) -> np.ndarray:
    b[0] = np.clip(b[0], 0, W - 1)
    b[1] = np.clip(b[1], 0, H - 1)
    b[2] = np.clip(b[2], 1, W)
    b[3] = np.clip(b[3], 1, H)
    if b[2] <= b[0] + 1:
        b[2] = min(W, b[0] + 2)
    if b[3] <= b[1] + 1:
        b[3] = min(H, b[1] + 2)
    return b

def alpha_rect(img: np.ndarray, x1: int, y1: int, x2: int, y2: int, bgr: Tuple[int,int,int], alpha: float):
    overlay = img.copy()
    cv2.rectangle(overlay, (x1, y1), (x2, y2), bgr, -1)
    cv2.addWeighted(overlay, alpha, img, 1.0 - alpha, 0, img)

def shadow_text(img, text, org, font, scale, color, thickness, shadow=(0,0,0), soff=(1,1)):
    x, y = org
    cv2.putText(img, text, (x + soff[0], y + soff[1]), font, scale, shadow, thickness + 1, cv2.LINE_AA)
    cv2.putText(img, text, (x, y), font, scale, color, thickness, cv2.LINE_AA)

def wrap_text(text: str, max_px: int, font, scale, thickness) -> List[str]:
    text = ascii_safe(text)
    words = text.split()
    lines, cur = [], []
    for w in words:
        trial = (" ".join(cur + [w])).strip()
        (tw, _), _ = cv2.getTextSize(trial, font, scale, thickness)
        if tw <= max_px or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines

def draw_label(vis: np.ndarray, x: int, y: int, text: str, green=(0,255,0)):
    text = ascii_safe(text)
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.82
    thickness = 2

    (tw, th), _ = cv2.getTextSize(text, font, scale, thickness)
    pad_x, pad_y = 12, 9

    x1 = max(0, x)
    y1 = max(0, y - th - pad_y - 2)
    x2 = min(vis.shape[1] - 1, x + tw + pad_x * 2)
    y2 = min(vis.shape[0] - 1, y + pad_y)

    # label slab
    alpha_rect(vis, x1, y1, x2, y2, (0, 0, 0), 0.55)
    # top accent line
    cv2.line(vis, (x1, y1), (x2, y1), green, 1, cv2.LINE_AA)
    shadow_text(vis, text, (x1 + pad_x, y - 4), font, scale, green, thickness)

def draw_box(vis: np.ndarray, bbox: Tuple[int,int,int,int], name: Optional[str]):
    x1, y1, x2, y2 = bbox
    green = (0, 255, 0)

    # thin main rectangle
    cv2.rectangle(vis, (x1, y1), (x2, y2), green, 2, cv2.LINE_AA)

    # corner ticks (clean)
    tick = max(10, int(0.055 * min(max(1, x2 - x1), max(1, y2 - y1))))
    # TL
    cv2.line(vis, (x1, y1), (x1 + tick, y1), green, 2, cv2.LINE_AA)
    cv2.line(vis, (x1, y1), (x1, y1 + tick), green, 2, cv2.LINE_AA)
    # TR
    cv2.line(vis, (x2, y1), (x2 - tick, y1), green, 2, cv2.LINE_AA)
    cv2.line(vis, (x2, y1), (x2, y1 + tick), green, 2, cv2.LINE_AA)
    # BL
    cv2.line(vis, (x1, y2), (x1 + tick, y2), green, 2, cv2.LINE_AA)
    cv2.line(vis, (x1, y2), (x1, y2 - tick), green, 2, cv2.LINE_AA)
    # BR
    cv2.line(vis, (x2, y2), (x2 - tick, y2), green, 2, cv2.LINE_AA)
    cv2.line(vis, (x2, y2), (x2, y2 - tick), green, 2, cv2.LINE_AA)

    if name:
        draw_label(vis, x1, y1, name, green=green)

def draw_header(vis: np.ndarray, left_text: str, right_text: Optional[str] = None):
    green = (0, 255, 0)
    font = cv2.FONT_HERSHEY_SIMPLEX

    left_text = ascii_safe(left_text)
    if right_text is not None:
        right_text = ascii_safe(right_text)

    # Header slab
    alpha_rect(vis, 14, 14, 430, 64, (0, 0, 0), 0.45)
    shadow_text(vis, left_text, (26, 48), font, 0.78, green, 2)

    if right_text:
        shadow_text(vis, right_text, (240, 48), font, 0.70, green, 2)

def draw_right_panel(vis: np.ndarray, title: str, bullets: List[str], panel_frac: float):
    H, W = vis.shape[:2]
    panel_w = int(W * panel_frac)
    x0 = W - panel_w

    green = (0, 255, 0)
    font = cv2.FONT_HERSHEY_SIMPLEX

    # background slab
    alpha_rect(vis, x0, 0, W, H, (0, 0, 0), 0.52)
    # border line
    cv2.line(vis, (x0, 0), (x0, H), green, 1, cv2.LINE_AA)

    margin = 24
    x = x0 + margin
    y = 46

    # title
    title = ascii_safe(title)
    shadow_text(vis, title, (x, y), font, 0.90, green, 2)
    y += 14
    cv2.line(vis, (x, y), (W - margin, y), green, 1, cv2.LINE_AA)
    y += 36

    # bullets (NO unicode bullet char; draw a small dot)
    scale = 0.72
    thickness = 2

    # dynamic dot size for resolution
    dot_r = max(3, int(round(W * 0.002)))
    line_h = int(round(26 * (W / 1280.0)))
    line_h = max(22, min(30, line_h))

    max_text_w = (W - margin) - (x + 32)

    safe_bullets = [ascii_safe(b) for b in bullets if ascii_safe(b)]
    if not safe_bullets:
        safe_bullets = ["No profile data"]

    for b in safe_bullets:
        # dot
        cv2.circle(vis, (x + 4, y - 6), dot_r, green, -1, cv2.LINE_AA)

        lines = wrap_text(b, max_text_w, font, scale, thickness)
        for line in lines:
            shadow_text(vis, line, (x + 20, y), font, scale, green, thickness)
            y += line_h

        y += 10
        if y > H - 24:
            break


# -----------------------------
# Rotation chooser for multi-face
# -----------------------------
def auto_rotate_best_multi(detector: FaceDetector, frame: np.ndarray):
    """
    Choose rotation that yields best multi-face result.
    Key = (num_faces, total_area_weighted)
    """
    best_frame = frame
    best_mode = "none"
    best_dets: List[Dict] = []
    best_key = (-1, -1.0)

    for mode in ("none", "ccw", "cw"):
        fr = rotate_frame(frame, mode)
        dets = detector.detect(fr)

        num = len(dets)
        tot = 0.0
        for d in dets:
            x1, y1, x2, y2 = d["bbox"]
            area = max(0, x2 - x1) * max(0, y2 - y1)
            tot += float(area) * float(d.get("score", 1.0))

        key = (num, tot)
        if key > best_key:
            best_key = key
            best_frame = fr
            best_mode = mode
            best_dets = dets

    return best_frame, best_mode, best_dets


# -----------------------------
# Video writing
# -----------------------------
def make_writer(out_path: str, fps: float, frame_w: int, frame_h: int):
    ext = os.path.splitext(out_path.lower())[1]
    if ext in (".mp4", ".m4v", ".mov"):
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    else:
        fourcc = cv2.VideoWriter_fourcc(*"XVID")

    writer = cv2.VideoWriter(out_path, fourcc, fps, (frame_w, frame_h))
    if not writer.isOpened():
        raise RuntimeError(f"Failed to open VideoWriter for {out_path}")
    return writer


# -----------------------------
# Main loop
# -----------------------------
def run(cfg: Config):
    profiles = load_profiles(cfg.profile_path)
    detector = FaceDetector()

    cap = cv2.VideoCapture(cfg.video_path)
    if not cap.isOpened():
        print("ERR: could not open video")
        sys.exit(2)

    fps = cap.get(cv2.CAP_PROP_FPS)
    fps = float(fps) if fps and fps > 1 else 30.0
    frame_period = 1.0 / fps

    writer = None

    # smoothed bboxes by slot index (left->right)
    smoothed_slots: List[Optional[np.ndarray]] = []

    # preview timing
    next_frame_time = time.perf_counter()

    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame_idx += 1

        frame = resize_max_width(frame, cfg.max_width)

        # rotation + detections
        if cfg.rotate == "auto":
            frame_det, rot_used, dets = auto_rotate_best_multi(detector, frame)
        else:
            frame_det = rotate_frame(frame, cfg.rotate)
            dets = detector.detect(frame_det)
            rot_used = cfg.rotate

        H, W = frame_det.shape[:2]

        # detect update cadence
        do_update = (cfg.detect_every <= 1) or (frame_idx % cfg.detect_every == 0)

        if do_update:
            dets_sorted = sorted(dets, key=lambda d: bbox_center_x(d["bbox"]))
            new_slots = []
            for d in dets_sorted:
                bx = expand_bbox(d["bbox"], cfg.pad_frac, W, H)
                new_slots.append(np.array([bx[0], bx[1], bx[2], bx[3]], dtype=np.float32))

            # resize smoothing list
            if len(smoothed_slots) != len(new_slots):
                resized = []
                for i in range(len(new_slots)):
                    resized.append(smoothed_slots[i] if i < len(smoothed_slots) else None)
                smoothed_slots = resized

            # smooth per slot
            for i in range(len(new_slots)):
                smoothed_slots[i] = ema(smoothed_slots[i], new_slots[i], cfg.smooth_alpha)

        # clamp to ints
        clamped_slots: List[Tuple[int,int,int,int]] = []
        for b in smoothed_slots:
            if b is None:
                continue
            b = clamp_bbox(b, W, H)
            x1, y1, x2, y2 = [int(round(v)) for v in b.tolist()]
            clamped_slots.append((x1, y1, x2, y2))

        vis = frame_det.copy()

        # right panel = ONLY rightmost face profile
        right_profile: Optional[OverlayProfile] = None
        if len(clamped_slots) > 0:
            right_idx = len(clamped_slots) - 1
            if right_idx < len(profiles):
                right_profile = profiles[right_idx]

        if right_profile is None:
            draw_right_panel(vis, "PROFILE :: NO TARGET", ["No face assigned"], cfg.panel_frac)
        else:
            draw_right_panel(vis, f"PROFILE :: {right_profile.name}", right_profile.bullets, cfg.panel_frac)

        # draw boxes + names per slot
        for i, bbox in enumerate(clamped_slots):
            name = profiles[i].name if i < len(profiles) else None
            draw_box(vis, bbox, name)

        # header
        draw_header(vis, "ANDURIL//GREEN", f"rot={rot_used}  fps={fps:.1f}")

        # init writer once with render dimensions
        if writer is None:
            out_h, out_w = vis.shape[:2]
            writer = make_writer(cfg.out_path, fps, out_w, out_h)

        writer.write(vis)

        # optional preview
        if cfg.preview and (not cfg.headless):
            cv2.imshow("anduril_hud", vis)
            if (cv2.waitKey(1) & 0xFF) == ord("q"):
                break

            if cfg.realtime_preview:
                next_frame_time += frame_period
                now = time.perf_counter()
                sleep_s = next_frame_time - now
                if sleep_s > 0:
                    time.sleep(sleep_s)
                else:
                    next_frame_time = now

    cap.release()
    if writer is not None:
        writer.release()
    if cfg.preview and (not cfg.headless):
        cv2.destroyAllWindows()

    print(f"Saved: {cfg.out_path}")
    print("Note: output is silent (no audio track).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", help="path to .mov/.mp4")
    ap.add_argument("--profile", required=True, help="path to profile.json (list of profiles)")
    ap.add_argument("--out", default="output.mp4", help="output video path (default output.mp4)")
    ap.add_argument("--rotate", choices=["none", "ccw", "cw", "auto"], default="none")
    ap.add_argument("--max-width", type=int, default=1280)
    ap.add_argument("--detect-every", type=int, default=5)
    ap.add_argument("--smooth-alpha", type=float, default=0.35)
    ap.add_argument("--pad-frac", type=float, default=0.08)
    ap.add_argument("--panel-frac", type=float, default=0.40)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--no-realtime-preview", action="store_true")
    ap.add_argument("--headless", action="store_true")
    args = ap.parse_args()

    cfg = Config(
        video_path=args.video,
        profile_path=args.profile,
        out_path=args.out,
        rotate=args.rotate,
        max_width=max(0, args.max_width),
        detect_every=max(1, args.detect_every),
        smooth_alpha=float(args.smooth_alpha),
        pad_frac=float(args.pad_frac),
        panel_frac=float(args.panel_frac),
        preview=bool(args.preview),
        realtime_preview=(not args.no_realtime_preview),
        headless=bool(args.headless),
    )

    run(cfg)


if __name__ == "__main__":
    main()
