import csv
import os
import re
import requests

CSV_PATH = "data/linkedin_profiles.csv"          # change if needed
OUTPUT_DIR = "data/faces"
TIMEOUT = 15

os.makedirs(OUTPUT_DIR, exist_ok=True)

def sanitize_name(name: str) -> str:
    name = name.strip().lower()
    name = re.sub(r"[^a-z\s-]", "", name)   # remove weird chars
    name = re.sub(r"\s+", "-", name)
    return name

seen_urls = set()  # NEW

with open(CSV_PATH, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        name = row["Name"]
        url = row["Image_URL"]

        # NEW: skip duplicate URLs
        if url in seen_urls:
            print(f"Skipped duplicate URL for {name}")
            continue
        seen_urls.add(url)

        filename_base = sanitize_name(name)

        # NEW: skip if we already saved this name (jpg or jpeg)
        filepath_jpg = os.path.join(OUTPUT_DIR, f"{filename_base}.jpg")
        filepath_jpeg = os.path.join(OUTPUT_DIR, f"{filename_base}.jpeg")
        if os.path.exists(filepath_jpg) or os.path.exists(filepath_jpeg):
            print(f"Skipped existing: {filename_base}")
            continue

        try:
            resp = requests.get(url, timeout=TIMEOUT, stream=True)
            resp.raise_for_status()

            content_type = resp.headers.get("Content-Type", "").lower()
            ext = "jpeg" if "jpeg" in content_type else "jpg"

            filepath = os.path.join(OUTPUT_DIR, f"{filename_base}.{ext}")

            with open(filepath, "wb") as img:
                for chunk in resp.iter_content(chunk_size=8192):
                    img.write(chunk)

            print(f"Saved: {filepath}")

        except Exception as e:
            print(f"Failed for {name}: {e}")
