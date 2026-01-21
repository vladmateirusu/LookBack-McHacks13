import argparse
import pandas as pd

# Scripts we made
from SocialScraper import linkedin_profile_scraper
from Gemini import geminiSummarizer

# TO RUN THIS SCRIPT:
#
# 1. Ensure you are in the project root directory (the folder containing Lookback.py)
#
#    Example:
#       cd LookBack
#
# 2. Confirm the following folder structure exists:
#
#    LookBack/
#    ├── Lookback.py
#    ├── profiles.csv
#    ├── SocialScraper/
#    │   ├── __init__.py
#    │   └── linkedin_profile_scraper.py
#    ├── Gemini/
#    │   ├── __init__.py
#    │   └── geminiSummarizer.py
#
#    NOTE:
#    - SocialScraper/ and Gemini/ MUST contain an __init__.py file
#
# 3. Install required dependencies (preferably in a virtual environment):
#
#       pip install pandas
#
#    (Plus any dependencies required by the scraper or Gemini summarizer.)
#
# 4. Prepare a CSV file with the following columns:
#
#       Name,Image_URL,Profile_URL
#
#    Example:
#       Riya Sharma,https://...,https://www.linkedin.com/in/...
#
# 5. Run the script from the project root:
#
#       python3 Lookback.py profiles.csv
#
# 6. Output:
#    - Each LinkedIn profile will be scraped
#    - The profile data will be summarized using Gemini
#    - Summaries are printed to the terminal
#
# COMMON ERRORS:
# - ModuleNotFoundError:
#   → You are not running from the project root
# - CSV column error:
#   → Ensure headers match exactly: Name, Image_URL, Profile_URL




def load_profiles(csv_path: str) -> pd.DataFrame:
    """
    Load LinkedIn profile data from a CSV file.

    Expected columns:
    - Name
    - Image_URL
    - Profile_URL
    """
    df = pd.read_csv(csv_path)

    # Basic sanity check
    expected_cols = {"Name", "Image_URL", "Profile_URL"}
    if not expected_cols.issubset(df.columns):
        raise ValueError(f"CSV must contain columns: {expected_cols}")

    return df


def main():
    parser = argparse.ArgumentParser(description="Look back at LinkedIn profiles and summarize them.")
    parser.add_argument("csv_path", type=str, help="Path to CSV file containing LinkedIn profile data.")
    args = parser.parse_args()

    profiles_df = load_profiles(args.csv_path)

    for idx, row in profiles_df.iterrows():
        name = row["Name"]
        profile_url = row["Profile_URL"]

        print(f"Processing {name} - {profile_url}")

        # Scrape LinkedIn profile
        profile_json = linkedin_profile_scraper.scrape_linkedin_profile(profile_url)

        if profile_json is None:
            print(f"Failed to scrape profile for {name}. Skipping.")
            continue

        # Summarize profile using Gemini
        summary = geminiSummarizer.summarize_profile(profile_json)

        print(f"Summary for {name}:\n{summary}\n")
    
if __name__ == "__main__":
    main()
