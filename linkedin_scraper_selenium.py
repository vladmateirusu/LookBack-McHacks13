from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import undetected_chromedriver as uc  # Better for avoiding detection
from time import sleep

def find_linkedin_url(first_name, last_name, extra_keyword="McGill"):
    query = f'"{first_name} {last_name}" {extra_keyword} LinkedIn'
    
    options = uc.ChromeOptions()  # or webdriver.ChromeOptions()
    options.add_argument("--headless")           # Run without UI (good for demo/server)
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    driver = uc.Chrome(options=options)  # or webdriver.Chrome(...)
    
    try:
        driver.get("https://www.google.com")
        search_box = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.NAME, "q"))
        )
        search_box.send_keys(query)
        search_box.submit()
        
        
        # Wait for results and find first linkedin link
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div.g"))
        )
        sleep(2)  # Be nice to Google
        
        results = driver.find_elements(By.CSS_SELECTOR, "div.g a")
        for link in results[:5]:  # Check top 5
            href = link.get_attribute("href")
            if href and "linkedin.com/in/" in href:
                return href  # Return the first clean profile URL
        
        return None  # No LinkedIn found
    
    except Exception as e:
        print(f"Error in Google search: {e}")
        return None
    
    finally:
        driver.quit()

def main():
    first_name = "Ryan"
    last_name = "El Khoury"
    linkedin_url = find_linkedin_url(first_name, last_name)

    print(f"LinkedIn URL for {first_name} {last_name}: {linkedin_url}")

