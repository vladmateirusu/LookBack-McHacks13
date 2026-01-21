from flask import Flask, request, jsonify
import os
import json
import hashlib
import numpy as np
import cv2

# Existing imports you already have
from Gemini import geminiSummarizer
from FaceProcessing.FindFace import identify_face  # BGR-based identification
import FaceProcessing.profileHelp as profileHelp
import SocialScraper.LinkedIn_profile_scraper as linkedinScraper


app = Flask(__name__)

# -----------------------------------------------------------------------------
# Consent-based / enrolled-only enrichment
# -----------------------------------------------------------------------------
# This mapping should ONLY contain people who explicitly consented to be enrolled.
# Keys are normalized names, values are LinkedIn URLs.
#
# Example enrolled_users.json:
# {
#   "jane doe": "https://www.linkedin.com/in/janedoe/",
#   "john smith": "https://www.linkedin.com/in/johnsmith/"
# }
ENROLLED_MAP_PATH = os.environ.get("ENROLLED_MAP_PATH", "enrolled_users.json")

# Optional: a cache dir where you store profile JSON *provided by the user / org*
# so /summary can work without scraping.
PROFILE_CACHE_DIR = os.environ.get("PROFILE_CACHE_DIR", "profile_cache")


def _load_enrolled_map(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
        # normalize keys to lowercase
        return {str(k).strip().lower(): str(v).strip() for k, v in data.items()}
    except FileNotFoundError:
        print(f"⚠️ Enrolled map not found at {path}. Returning empty map.")
        return {}
    except Exception as e:
        print(f"⚠️ Failed loading enrolled map: {e}")
        return {}


ENROLLED_LINKEDIN_BY_NAME = _load_enrolled_map(ENROLLED_MAP_PATH)


def lookup_linkedin_url_for_enrolled_name(name: str) -> str | None:
    if not name:
        return None
    return ENROLLED_LINKEDIN_BY_NAME.get(name.strip().lower())


def _profile_cache_path(linkedin_url: str) -> str:
    os.makedirs(PROFILE_CACHE_DIR, exist_ok=True)
    h = hashlib.sha256(linkedin_url.strip().encode("utf-8")).hexdigest()
    return os.path.join(PROFILE_CACHE_DIR, f"{h}.json")


def load_cached_profile_json(linkedin_url: str) -> dict | None:
    try:
        p = _profile_cache_path(linkedin_url)
        if not os.path.exists(p):
            return None
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception as e:
        print(f"⚠️ Failed reading cached profile: {e}")
        return None


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def decode_uploaded_image_bgr() -> np.ndarray | None:
    if "image" not in request.files:
        return None

    file = request.files["image"]
    image_bytes = file.read()
    nparr = np.frombuffer(image_bytes, np.uint8)
    bgr_img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if bgr_img is None:
        return None

    # rotate 90° counter-clockwise (kept from your existing pipeline)
    bgr_img = cv2.rotate(bgr_img, cv2.ROTATE_90_COUNTERCLOCKWISE)

    # optional debug image
    try:
        cv2.imwrite("last_received_face.jpg", bgr_img)
    except Exception:
        pass

    return bgr_img


# -----------------------------------------------------------------------------
# API #1: Identify (returns name + linkedin_url only)
# -----------------------------------------------------------------------------
@app.route("/identify", methods=["POST"])
def identify():
    bgr_img = decode_uploaded_image_bgr()
    if bgr_img is None:
        return jsonify({"error": "No or invalid image uploaded"}), 422

    #! USE PRE EMBEDDINGS
    name, confidence = identify_face(bgr_img, sim_threshold=0.45, use_pre_embeddings=True)

    print(f"GOT NAME: {name} (Conf: {confidence})")

    if name is None:
        return jsonify({
            "match": False,
            "name": None,
            "confidence": None,
            "linkedin_url": None
        }), 200

    # linkedin_url = lookup_linkedin_url_for_enrolled_name(name)
    linkedin_candidates = profileHelp.get_profile_url(name)  # may be list or string
    linkedin_url = _pick_single_linkedin_url(linkedin_candidates)
    
    print("RETURNING: ", name, linkedin_url)
    
    return jsonify({
        "match": True,
        "name": name,
        "confidence": float(confidence) if confidence is not None else None,
        "linkedin_url": linkedin_url
    }), 200


# -----------------------------------------------------------------------------
# API #2: Summary (takes linkedin_url -> returns summary)
#
# Safe approach:
# - Summarizes a cached profile JSON (server-side) OR a profile_json provided in body.
# - Does NOT scrape.
#
# Request JSON:
#   {
#     "linkedin_url": "https://www.linkedin.com/in/...",
#     "profile_json": {...}   // optional
#   }
# If profile_json is omitted, server tries cache at profile_cache/<sha256>.json
# -----------------------------------------------------------------------------
@app.route("/summary", methods=["POST"])
def summary():
    print("Called Summary")
    
    payload = request.get_json(silent=True) or {}
    linkedin_url = payload.get("linkedin_url", None)
    profile_json = payload.get("profile_json", None)

    if not linkedin_url or not isinstance(linkedin_url, str):
        return jsonify({"ok": False, "error": "linkedin_url is required"}), 400

    print("Received linkedin_url: ", linkedin_url)
    # # If profile_json is a string, attempt to parse it as JSON.
    # if isinstance(profile_json, str):
    #     try: 
    #         profile_json = json.loads(profile_json)
    #     except Exception:
    #         profile_json = None

    # print("Try server side cache")
    # if profile_json is None:
    #     # Try server-side cache
    #     profile_json = load_cached_profile_json(linkedin_url)
    
    print("Trying to scrape from url now...")
    profile_json = linkedinScraper.run(linkedin_url, headless=False)

    print("Got profile_json: ", profile_json)
    
    if profile_json is None:
        return jsonify({
            "ok": False,
            "linkedin_url": linkedin_url,
            "error": (
                "No profile_json provided and no cached profile found for this linkedin_url. "
                "Provide profile_json in the request body or pre-cache it server-side."
            )
        }), 404


    print("Summarizing profile...")
    try:
        summary_text = geminiSummarizer.summarize_profile(profile_json)
    except Exception as e:
        print("⚠️ Summarization failed:", e)
        return jsonify({
            "ok": False,
            "linkedin_url": linkedin_url,
            "error": "Summarization failed"
        }), 500

    print(f"Summary complete ({linkedin_url}): {summary_text}")

    return jsonify({
        "ok": True,
        "linkedin_url": linkedin_url,
        "summary": summary_text
    }), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"ok": True}), 200

def _pick_single_linkedin_url(v):
    # Accepts string or list[str]; returns a single canonical string or None
    if isinstance(v, str):
        u = v.strip()
        if not u:
            return None
        return u[:-1] if u.endswith("/") else u

    if isinstance(v, list):
        cleaned = []
        seen = set()
        for item in v:
            if not isinstance(item, str):
                continue
            u = item.strip()
            if not u:
                continue
            u = u[:-1] if u.endswith("/") else u
            if u not in seen:
                seen.add(u)
                cleaned.append(u)
        return cleaned[0] if cleaned else None

    return None

if __name__ == "__main__":
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=8000, debug=DEBUG)
