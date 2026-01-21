from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import find_dotenv, load_dotenv
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
<<<<<<< HEAD
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException

DOTENV_PATH = find_dotenv()
load_dotenv(DOTENV_PATH)

# EMAIL    = os.getenv("LINKED_EMAIL")
# PASSWORD = os.getenv("LINKED_PASSWORD")
EMAIL = "frattytouse@gmail.com"
PASSWORD = "McHacks2026!"
=======
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import time
import json
import os

from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ── CREDENTIALS ──────────────────────────────────────────
EMAIL = os.getenv("LINKEDIN_EMAIL")
PASSWORD = os.getenv("LINKEDIN_PASSWORD")
>>>>>>> 9d993bb (fixed some shit)

OUT_PATH = Path("SocialScraper/linkedin_profile.json")
DEBUG_DIR = Path("SocialScraper/_debug")
DEBUG_DIR.mkdir(parents=True, exist_ok=True)


# =========================
# HELPERS
# =========================

def _require_credentials() -> tuple[str, str]:
    if not EMAIL or not PASSWORD:
        raise RuntimeError(
            "Missing LinkedIn credentials. Set LINKED_EMAIL + LINKED_PASSWORD (or LINKEDIN_EMAIL + LINKEDIN_PASSWORD) "
            f"in your environment/.env. (Loaded .env path: {DOTENV_PATH or 'NOT FOUND'})"
        )
    return EMAIL, PASSWORD


def _save_debug(driver: WebDriver, name: str) -> None:
    ts = time.strftime("%Y%m%d_%H%M%S")
    png = DEBUG_DIR / f"{ts}_{name}.png"
    html = DEBUG_DIR / f"{ts}_{name}.html"
    try:
        driver.save_screenshot(str(png))
    except Exception:
        pass
    try:
        html.write_text(driver.page_source, encoding="utf-8")
    except Exception:
        pass
    print(f"[debug] saved {png.name} and {html.name}")


def _wait(driver: WebDriver, seconds: int = 20) -> WebDriverWait:
    return WebDriverWait(driver, seconds)


def _safe_text_first(driver: WebDriver, selectors: List[str], within=None) -> str:
    root = within if within is not None else driver
    for sel in selectors:
        try:
            el = root.find_element(By.CSS_SELECTOR, sel)
            txt = (el.text or "").strip()
            if txt:
                return txt
        except Exception:
            continue
    return ""


def _is_challenge_or_block(driver: WebDriver) -> bool:
    """
    LinkedIn sometimes redirects to challenge/verification pages.
    We do NOT attempt to bypass these—just detect and fail cleanly.
    """
    url = (driver.current_url or "").lower()
    if any(x in url for x in ["checkpoint", "challenge", "captcha", "verify", "security", "auth", "verification"]):
        return True

    title = (driver.title or "").lower()
    if any(x in title for x in ["challenge", "verify", "security", "captcha"]):
        return True

    # Heuristic: login/challenge form fields (post-login context assumed)
    try:
        driver.find_element(By.CSS_SELECTOR, "input[name='session_key'], input#username, input[name='session_password'], input#password")
        return True
    except Exception:
        pass

    # CAPTCHA iframes/elements
    try:
        driver.find_element(By.CSS_SELECTOR, "iframe[src*='captcha'], iframe[title*='captcha'], iframe[src*='recaptcha'], div.g-recaptcha")
        return True
    except Exception:
        pass

    # Challenge texts in body
    try:
        body_text = driver.find_element(By.TAG_NAME, "body").text.lower()
        if any(x in body_text for x in ["security verification", "verify your identity", "quick security check", "please verify", "something went wrong"]):
            return True
    except Exception:
        pass

    return False


def _is_logged_in(driver: WebDriver) -> bool:
    """
    Rough check: presence of the global nav (varies).
    """
    try:
        driver.find_element(By.CSS_SELECTOR, "nav.global-nav, header.global-nav__nav, a[data-test-global-nav-link='profile']")
        return True
    except Exception:
        return False


def resolve_challenge(driver: WebDriver, headless: bool) -> None:
    if not _is_challenge_or_block(driver):
        return

    _save_debug(driver, "challenge")

    if headless:
        raise RuntimeError("Challenge detected in headless mode. Run with headless=False to solve manually.")

    print("Challenge/CAPTCHA detected. The browser is open—please solve it manually.")

    while _is_challenge_or_block(driver):
        input("Press Enter to check if resolved...")
        time.sleep(1)  # give time for redirect if any

    print("Challenge resolved. Continuing...")


# =========================
# BROWSER / LOGIN
# =========================

def start_browser(headless: bool = False) -> WebDriver:
    options = Options()
    if headless:
        options.add_argument("--headless=new")

    # Keep this minimal & stable (avoid “stealth” flags).
    options.add_argument("--window-size=1280,800")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")

    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(60)
    return driver


def login_if_needed(driver: WebDriver, headless: bool) -> None:
    email, password = _require_credentials()

    # Always go to the canonical login page (more reliable than “click Sign in” variants)
    driver.get("https://www.linkedin.com/login")

    while True:
        try:
            _wait(driver, 20).until(EC.presence_of_element_located((By.CSS_SELECTOR, "input#username")))
            break
        except TimeoutException:
            if _is_challenge_or_block(driver):
                resolve_challenge(driver, headless)
            else:
                _save_debug(driver, "login_page_not_loaded")
                raise RuntimeError("LinkedIn login page did not load (timeout).")

    # Fill login form
    try:
        u = driver.find_element(By.CSS_SELECTOR, "input#username")
        p = driver.find_element(By.CSS_SELECTOR, "input#password")
        u.clear()
        u.send_keys(email)
        p.clear()
        p.send_keys(password)

        btn = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
        btn.click()
    except Exception as e:
        _save_debug(driver, "login_form_error")
        raise RuntimeError(f"Login form interaction failed: {type(e).__name__}: {e}")

    # Wait for either logged-in nav OR a known post-login page OR another wall
    try:
        _wait(driver, 45).until(
            lambda d: _is_logged_in(d)
            or any(x in (d.current_url or "").lower() for x in ["feed", "/in/", "mynetwork", "notifications"])
            or _is_challenge_or_block(d)
        )
    except TimeoutException:
        _save_debug(driver, "login_submit_timeout")
        raise RuntimeError("Login submit timed out (possible block, slow network, or selectors changed).")

    if _is_challenge_or_block(driver):
        resolve_challenge(driver, headless)


def go_to_profile(driver: WebDriver, profile_url: str, headless: bool) -> None:
    # If you already have a valid session, this skips. Otherwise logs in.
    if not _is_logged_in(driver):
        print("Not logged in → logging in…")
        login_if_needed(driver, headless)
    else:
        print("Already logged in → skipping login")

    print(f"Navigating to profile → {profile_url}")
    driver.get(profile_url)

    try:
        _wait(driver, 25).until(
            lambda d: _is_challenge_or_block(d)
            or any(x in (d.current_url or "").lower() for x in ["/in/", "linkedin.com/in"])
        )
    except TimeoutException:
        _save_debug(driver, "profile_nav_timeout")
        raise RuntimeError("Timed out navigating to profile URL.")

    if _is_challenge_or_block(driver):
        resolve_challenge(driver, headless)

    # Wait for the profile header (varies by layout)
    try:
        _wait(driver, 20).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "h1"))
        )
    except TimeoutException:
        _save_debug(driver, "profile_header_missing")
        print("Warning: profile header not detected. Parsing may be partial.")

    # Scroll to trigger lazy load
    try:
        driver.execute_script("window.scrollTo(0, 1200);")
        time.sleep(1.0)
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1.5)
    except Exception:
        pass


# =========================
# PARSING
# =========================

def parse_profile_low_level(driver: WebDriver) -> Dict[str, Any]:
    print("Parsing profile sections…")

    data: Dict[str, Any] = {
        "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "url": driver.current_url,
        "name": "",
        "headline": "",
        "about": "",
        "experience": [],
        "education": [],
    }

    # Give lazy content a chance
    time.sleep(1.0)

    # NAME
    data["name"] = _safe_text_first(
        driver,
        selectors=[
            "h1.text-heading-xlarge",
            "h1.inline.t-24.break-words",
            "h1[class*='t-24']",
            "h1",
        ],
    )
    print("Name:", data["name"] or "(not found)")

    # HEADLINE
    data["headline"] = _safe_text_first(
        driver,
        selectors=[
            "div.text-body-medium.break-words",
            "div[class*='text-body-medium'][class*='break-words']",
        ],
    )
    print("Headline:", data["headline"] or "(not found)")

    # ABOUT
    try:
        about_anchor = _wait(driver, 8).until(EC.presence_of_element_located((By.ID, "about")))
        about_section = about_anchor.find_element(By.XPATH, "./ancestor::section[1]")

        # Expand About if there’s a “see more”
        try:
            btn = about_section.find_element(By.CSS_SELECTOR, "button.inline-show-more-text__button")
            driver.execute_script("arguments[0].click();", btn)
            time.sleep(0.2)
        except Exception:
            pass

        about_text_container = about_section.find_element(By.CSS_SELECTOR, "div[class*='inline-show-more-text']")
        about_txt = _safe_text_first(
            driver,
            selectors=[
                "span.visually-hidden",
                "span[aria-hidden='true']",
            ],
            within=about_text_container,
        )
        data["about"] = about_txt
        print("About:", (about_txt[:120] + "…") if len(about_txt) > 120 else (about_txt or "(empty)"))

    except Exception:
        print("About section not found or empty")

    # EXPERIENCE
    exp_items: List[Dict[str, str]] = []
    try:
        exp_anchor = _wait(driver, 8).until(EC.presence_of_element_located((By.ID, "experience")))
        exp_section = exp_anchor.find_element(By.XPATH, "./ancestor::section[1]")

        # Expand any “see more” inside experience cards
        for btn in exp_section.find_elements(By.CSS_SELECTOR, "button.inline-show-more-text__button[aria-expanded='false']"):
            try:
                driver.execute_script("arguments[0].click();", btn)
                time.sleep(0.1)
            except Exception:
                pass

        cards = exp_section.find_elements(By.CSS_SELECTOR, "div[data-view-name='profile-component-entity']")
        for card in cards:
            title = ""
            company = ""
            duration = ""

            # Title (a few variants)
            title = _safe_text_first(
                driver,
                selectors=[
                    "div.hoverable-link-text.t-bold span[aria-hidden='true']",
                    "span.mr1.t-bold span[aria-hidden='true']",
                    "span[aria-hidden='true']",
                ],
                within=card,
            )

            # Company line
            company_line = _safe_text_first(
                driver,
                selectors=[
                    "span.t-14.t-normal > span[aria-hidden='true']",
                    "span.t-14.t-normal span[aria-hidden='true']",
                ],
                within=card,
            )
            if company_line:
                company = company_line.split("·", 1)[0].strip()

            # Duration line
            duration = _safe_text_first(
                driver,
                selectors=[
                    "span.t-14.t-normal.t-black--light span[aria-hidden='true']",
                    "span.t-14.t-normal.t-black--light",
                ],
                within=card,
            )

            if title and company:
                exp_items.append({"title": title, "company": company, "duration": duration})

        # De-dup
        seen = set()
        uniq: List[Dict[str, str]] = []
        for e in exp_items:
            key = (e.get("title", ""), e.get("company", ""), e.get("duration", ""))
            if key not in seen:
                seen.add(key)
                uniq.append(e)

        data["experience"] = uniq
        print(f"Found {len(uniq)} experience entries")

    except Exception:
        print("Experience section not found")

    # EDUCATION
    edu_items: List[Dict[str, str]] = []
    try:
        edu_anchor = _wait(driver, 8).until(EC.presence_of_element_located((By.ID, "education")))
        edu_section = edu_anchor.find_element(By.XPATH, "./ancestor::section[1]")

        cards = edu_section.find_elements(By.CSS_SELECTOR, "div[data-view-name='profile-component-entity']")
        for card in cards:
            school = _safe_text_first(
                driver,
                selectors=[
                    "div.hoverable-link-text.t-bold span[aria-hidden='true']",
                    "span.mr1.t-bold span[aria-hidden='true']",
                ],
                within=card,
            )

            degree = _safe_text_first(
                driver,
                selectors=[
                    "span.t-14.t-normal > span[aria-hidden='true']",
                    "span.t-14.t-normal span[aria-hidden='true']",
                ],
                within=card,
            )

            years = _safe_text_first(
                driver,
                selectors=[
                    "span.t-14.t-normal.t-black--light span[aria-hidden='true']",
                    "span.t-14.t-normal.t-black--light",
                ],
                within=card,
            )

            if school:
                edu_items.append({"school": school, "degree": degree, "years": years})

        # De-dup
        seen = set()
        uniq: List[Dict[str, str]] = []
        for e in edu_items:
            key = (e.get("school", ""), e.get("degree", ""), e.get("years", ""))
            if key not in seen:
                seen.add(key)
                uniq.append(e)

        data["education"] = uniq
        print(f"Found {len(uniq)} education entries")

    except Exception:
        print("Education section not found")

    # SAVE
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Data saved to {OUT_PATH}")

    return data


# =========================
# PUBLIC API
# =========================

def run(profile_url: str, headless: bool = True) -> Dict[str, Any]:
    driver = start_browser(headless=headless)
    try:
        go_to_profile(driver, profile_url, headless)
        return parse_profile_low_level(driver)
    except Exception:
        # Always capture debug on failure
        try:
            _save_debug(driver, "fatal")
        except Exception:
            pass
        raise
    finally:
        try:
            driver.quit()
        except Exception:
            pass


def main() -> None:
    url = "https://www.linkedin.com/in/ryan-el-khoury/"
    data = run(url, headless=False)
    print("Parsed:", data.get("name", ""))


if __name__ == "__main__":
    main()