import pandas as pd
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import random
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# --- CONFIG ---
EMAIL = os.getenv("LINKED_EMAIL")
PASSWORD = os.getenv("LINKED_PASSWORD")
INPUT_FILE = 'data/linkedin_profiles.csv'
OUTPUT_FILE = 'data/updated_linkedin_profiles.csv'
LOG_FILE = 'data/scraper.log'
SAVE_EVERY = 5
MAX_CONSECUTIVE_FAILURES = 3
MAX_RETRIES_PER_PROFILE = 2
MAX_TOTAL_RESETS = 5

# --- TIMEOUT SETTINGS ---
LONG_TIMEOUT_SECONDS = 20 * 60  # 20 minutes
BATCH_TIMEOUT_INTERVAL = 60    # Every 60 profiles

# Global counters
batch_results = []
consecutive_failures = 0
total_resets = 0

def log(message, level="INFO"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_message = f"[{timestamp}] [{level}] {message}"
    print(log_message)
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(log_message + '\n')
    except Exception as e:
        print(f"Failed to write to log file: {e}")

def human_delay(a=1.2, b=5.5): 
    time.sleep(random.uniform(a, b))

def long_timeout_pause(reason="scheduled break"):
    """Triggers a 20-minute pause in execution"""
    log(f"Starting {LONG_TIMEOUT_SECONDS // 60} minute timeout ({reason})...", "TIMEOUT")
    # Optional: break it into smaller chunks to allow for KeyboardInterrupt response
    for remaining in range(LONG_TIMEOUT_SECONDS, 0, -60):
        if remaining % 300 == 0: # Log every 5 mins
             log(f"Timeout status: {remaining // 60} minutes remaining.")
        time.sleep(min(60, remaining))
    log("Timeout finished. Resuming operations.", "SUCCESS")

def clean_up_ui(driver):
    scripts = [
        "document.querySelector('.msg-overlay-list-bubble--is-expanded')?.click();",
        "document.querySelector('#msg-overlay')?.remove();",
        "document.querySelector('button[aria-label=\"Dismiss\"]')?.click();",
        "document.querySelectorAll('.artdeco-modal-overlay').forEach(el => el.remove());"
    ]
    for script in scripts:
        try: driver.execute_script(script)
        except: pass

def save_batch(force=False):
    global batch_results
    if len(batch_results) == 0: return
    try:
        checkpoint_df = pd.DataFrame(batch_results)
        file_exists = os.path.isfile(OUTPUT_FILE)
        checkpoint_df.to_csv(OUTPUT_FILE, mode='a', index=False, header=not file_exists)
        log(f"Saved checkpoint: {len(batch_results)} records", "SUCCESS")
        batch_results = []
        return True
    except Exception as e:
        log(f"Failed to save batch: {e}", "ERROR")
        return False

def reset_driver(driver):
    global total_resets
    # Trigger timeout BEFORE resetting to let the IP/Account cool down
    long_timeout_pause(reason="driver reset/failure recovery")
    
    try:
        log("Resetting driver and re-logging in...", "WARNING")
        driver.quit()
    except: pass
    
    time.sleep(5)
    
    try:
        options = uc.ChromeOptions()
        options.add_argument("--disable-blink-features=AutomationControlled")
        new_driver = uc.Chrome(options=options, use_subprocess=True)
        new_driver.get("https://www.linkedin.com/login")
        wait = WebDriverWait(new_driver, 15)
        
        wait.until(EC.presence_of_element_located((By.ID, "username"))).send_keys(EMAIL)
        new_driver.find_element(By.ID, "password").send_keys(PASSWORD)
        new_driver.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
        
        time.sleep(5)
        clean_up_ui(new_driver)
        total_resets += 1
        log(f"Driver reset successful (Reset #{total_resets})", "SUCCESS")
        return new_driver
    except Exception as e:
        log(f"Failed to reset driver: {e}", "ERROR")
        raise

def scrape_profile_image(driver, wait, name, url, retry_count=0):
    global consecutive_failures
    try:
        log(f"Navigating to profile: {name}")
        driver.get(url)
        human_delay(3, 5)
        clean_up_ui(driver)
        
        scroll_amount = random.randint(200, 400)
        driver.execute_script(f"window.scrollBy(0, {scroll_amount});")
        
        img_element = wait.until(EC.presence_of_element_located((
            By.CSS_SELECTOR, 'img.pv-top-card-profile-picture__image--show, .pv-top-card--photo img'
        )))
        src = img_element.get_attribute('src')
        
        if not src or src == '': raise Exception("Empty image src attribute")
        
        log(f"Successfully scraped image for {name}", "SUCCESS")
        consecutive_failures = 0
        return src
    except Exception as e:
        log(f"Failed to scrape {name}: {e}", "ERROR")
        if retry_count < MAX_RETRIES_PER_PROFILE:
            log(f"Retrying {name} (attempt {retry_count + 1})", "WARNING")
            human_delay(2, 4)
            return scrape_profile_image(driver, wait, name, url, retry_count + 1)
        consecutive_failures += 1
        return 'Error'

# --- MAIN EXECUTION ---
if not os.path.exists(INPUT_FILE):
    log(f"Error: {INPUT_FILE} not found.", "ERROR")
    exit()

log("=== LinkedIn Scraper Started ===")
options = uc.ChromeOptions()
options.add_argument("--disable-blink-features=AutomationControlled")
driver = uc.Chrome(options=options, use_subprocess=True)

try:
    log("Starting initial login...")
    driver.get("https://www.linkedin.com/login")
    wait = WebDriverWait(driver, 15)
    wait.until(EC.presence_of_element_located((By.ID, "username"))).send_keys(EMAIL)
    driver.find_element(By.ID, "password").send_keys(PASSWORD)
    driver.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
    time.sleep(5)
    clean_up_ui(driver)
    
    df = pd.read_csv(INPUT_FILE)
    profiles = list(zip(df['Name'], df['Profile_URL']))
    
    for i, (name, url) in enumerate(profiles, 1):
        # 1. Check for scheduled 20-minute break
        if i > 1 and i % BATCH_TIMEOUT_INTERVAL == 0:
            save_batch(force=True)
            long_timeout_pause(reason=f"completed batch of {BATCH_TIMEOUT_INTERVAL}")

        # 2. Check for reset due to failures
        if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            if total_resets >= MAX_TOTAL_RESETS:
                log("Max resets reached. Stopping.", "ERROR")
                break
            save_batch(force=True)
            driver = reset_driver(driver)
            wait = WebDriverWait(driver, 15)
            consecutive_failures = 0
        
        # 3. Process Profile
        log(f"[{i}/{len(profiles)}] Processing: {name}")
        src = scrape_profile_image(driver, wait, name, url)
        batch_results.append({'Name': name, 'Image_URL': src, 'Profile_URL': url})
        
        if i % SAVE_EVERY == 0 or i == len(profiles):
            save_batch()
        
        human_delay(2, 4)

except KeyboardInterrupt:
    log("Script interrupted by user", "WARNING")
finally:
    if len(batch_results) > 0: save_batch(force=True)
    driver.quit()
    log("=== Scraper Finished ===")