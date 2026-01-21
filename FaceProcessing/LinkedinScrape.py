from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import undetected_chromedriver as uc
import time
import random
import csv
from dotenv import load_dotenv
import os
import urllib.parse

load_dotenv()

EMAIL    = os.getenv("LINKED_EMAIL")
PASSWORD = os.getenv("LINKED_PASSWORD")
TARGET_URL = "https://www.linkedin.com/search/results/people/?connectionOf=%5B%22ACoAADp3SWsBfCiEi72w6tuQB5jPvqInkIKGigs%22%5D&network=%5B%22F%22%2C%22S%22%5D&origin=MEMBER_PROFILE_CANNED_SEARCH&sid=eu%40"

options = uc.ChromeOptions()
options.add_argument("--disable-blink-features=AutomationControlled")
options.add_argument("--no-sandbox")

driver = uc.Chrome(options=options, use_subprocess=True)

if len(driver.window_handles) > 1:
    driver.switch_to.window(driver.window_handles[-1])
    
def human_delay(a=1.2, b=5.5): 
    time.sleep(random.uniform(a, b))

# Login
driver.get("https://www.linkedin.com/login")
human_delay(3,7)
driver.find_element(By.ID, "username").send_keys(EMAIL)
human_delay(1,4)
driver.find_element(By.ID, "password").send_keys(PASSWORD)
human_delay(1,4)
driver.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
human_delay(6,12)

driver.get(TARGET_URL)
human_delay(5,10)

seen = set()
# Changed: "w" → "a" (append mode), write header only if file is new/empty
file_exists = os.path.isfile("data/linkedin_profiles.csv") and os.path.getsize("data/linkedin_profiles.csv") > 0

with open("data/linkedin_profiles.csv", "a", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    
    if not file_exists:
        writer.writerow(["Name", "Image_URL", "Profile_URL"])
        f.flush()

    while True:
        human_delay(3,8)
        try:
            print("Page loaded, finding results")
            results = driver.find_elements(By.CSS_SELECTOR, "div[data-chameleon-result-urn^='urn:li:member:']")
            print(f"Found {len(results)} results on page")
            for result in results:
                try:
                    img = result.find_element(By.CSS_SELECTOR, "img.EntityPhoto-circle-3")
                    src = img.get_attribute("src") or ""
                    if "profile-displayphoto" not in src:
                        print("Skipped: No profile photo in src")
                        continue

                    name = img.get_attribute("alt") or "Unknown"

                    link_elem = result.find_element(By.CSS_SELECTOR, "a[data-test-app-aware-link]")
                    full_url = link_elem.get_attribute("href") or ""
                    parsed = urllib.parse.urlparse(full_url)
                    profile_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"

                    key = src
                    if src in seen:
                        print("Skipped: Duplicate src")
                        continue
                    seen.add(src)

                    print(f"{name} | {src} | {profile_url}")
                    writer.writerow([name, src, profile_url])
                    f.flush()
                except Exception as e:
                    print(f"Error processing result: {str(e)}")
                    continue
        except Exception as e:
            print(f"Error finding results: {str(e)}")

        try:
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            human_delay(3,5)
            next_btn = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button.artdeco-pagination__button--next"))
            )
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", next_btn)
            human_delay(2,5)
            next_btn.click()
            human_delay(6,13)
        except Exception as e:
            print(f"No more pages or button not found: {str(e)}")
            break

driver.quit()
print(f"Done. Collected {len(seen)} profiles.")
if len(seen) == 0:
    print("No profiles found - check selectors or page content")