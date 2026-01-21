import json
import os
import sys
import time
from dotenv import load_dotenv

os.environ["GRPC_VERBOSITY"] = "NONE"
os.environ["GLOG_minloglevel"] = "3"

import google.generativeai as genai

# Load environment variables from .env file
load_dotenv()

# =========================
# CONFIG
# =========================
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

MODEL_NAME = "gemini-3-flash-preview"


def load_json(path: str) -> dict:
    """Load profile JSON from file."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def summarize_profile(profile_json: dict) -> str:
    """
    Uses Gemini to convert a LinkedIn-style JSON profile
    into concise, high-signal bullet points.
    """

    prompt = f"""
You are an expert technical recruiter.

Given the following LinkedIn profile data in JSON format,
summarize the person into SHARP bullet points.

Rules:
- Use concise bullets
- Focus on skills, trajectory, and credibility
- No fluff
- No emojis
- Write in third person
- Avoid repeating raw durations unless meaningful
- Assume this is for rapid evaluation

Return ONLY bullet points.

JSON:
{json.dumps(profile_json, indent=2)}
"""

    model = genai.GenerativeModel(MODEL_NAME)

    response = model.generate_content(
        prompt,
        generation_config={
            "temperature": 0.2,
            "max_output_tokens": 1000,
        }
    )

    return response.text.strip()


def main():
    if len(sys.argv) != 2:
        print("Usage: python summarize_profile.py <profile.json>")
        sys.exit(1)

    json_path = sys.argv[1]
    profile = load_json(json_path)

    summary = summarize_profile(profile)
    print(summary)
    time.sleep(0.2)


if __name__ == "__main__":
    main()
