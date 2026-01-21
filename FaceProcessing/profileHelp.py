import csv
import re

CSV_PATH = "data/linkedin_profiles.csv"

def norm_name(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"\s+", " ", s)          # collapse whitespace
    s = re.sub(r"[^\w\s-]", "", s)      # drop punctuation (keeps letters/numbers/_/space/-)
    s = re.sub(r"\s", "-", s)            # spaces to dash
    return s

def load_profile_lookup(csv_path: str) -> dict[str, list[str]]:
    lookup: dict[str, list[str]] = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = norm_name(row.get("Name", ""))
            url = (row.get("Profile_URL") or "").strip()
            if not name or not url:
                continue
            lookup.setdefault(name, [])
            if url not in lookup[name]:          # avoid duplicates
                lookup[name].append(url)
    return lookup

profiles = load_profile_lookup(CSV_PATH)

def get_profile_url(name: str):
    """Returns a single URL if unique, list if multiple, or None if not found."""
    name = norm_name(name)
    print("TRYING LINKEDIN for ", name)
    urls = profiles.get(norm_name(name))
    print("Got: ", urls)
    if not urls:
        return None
    return urls[0] if len(urls) == 1 else urls

# --- quick interactive test ---
if __name__ == "__main__":
    while True:
        q = input("Name (blank to quit): ").strip()
        if not q:
            break
        res = get_profile_url(q)
        print(res if res is not None else "NOT FOUND")
