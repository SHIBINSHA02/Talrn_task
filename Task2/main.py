# Task2/main.py
import time
import csv
import random
from urllib.parse import quote_plus, urlparse, parse_qs, unquote
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options # Import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException

# --- IMPORTANT WARNING ---
# Respect websites' Terms of Service and robots.txt when scraping.
# Use this script for educational purposes and at your own risk.

# --- Configuration ---
# 1. PATH TO CHROME DRIVER (chromedriver.exe)
#    - If you are getting a 'WebDriverException: Message: 'chromedriver' executable needs to be in PATH' error,
#      uncomment this line and set it to the correct path for your downloaded chromedriver.exe.
DRIVER_PATH = '' # Leave empty if chromedriver is in system PATH, or set to 'C:/path/to/your/chromedriver.exe'

# 2. PATH TO CHROME BROWSER BINARY (chrome.exe)
#    - This is the path you provided. It helps Selenium locate the Chrome browser.
CHROME_BINARY_PATH = "C:/Program Files/Google/Chrome/Application/chrome.exe"

# Query tuned for remote/contract software development jobs in India from job boards / ATS
SEARCH_QUERY = (
    '"software developer" OR "software engineer" remote contract India "5 years"'
    'site:boards.greenhouse.io OR site:greenhouse.io OR site:lever.co OR site:jobs.lever.co OR site:myworkdayjobs.com OR site:workdayjobs.com OR site:jobs.workable.com OR site:wellfound.com OR site:angel.co OR site:ashbyhq.com OR site:jobs.ashbyhq.com OR site:join.com OR site:smartrecruiters.com OR site:mailto: -site:linkedin.com'
)
OUTPUT_FILE = "remote_contract_jobs_india.csv"
RESULTS_TARGET = 1000
RESULTS_PER_PAGE = 10 # Typical organic results per page
MARKET_PARAMS = "&setmkt=en-IN&setlang=en&cc=IN&ensearch=1"
# Base is for Bing only; Google URLs are composed inside build_search_url
BASE_SEARCH_URL = "https://www.bing.com/search?q={query}&first={first}" + MARKET_PARAMS
SEARCH_ENGINE = "google" # Options: "bing" or "google"

# --- Default Selectors (Bing); Google selectors are chosen dynamically ---
LIST_ITEM_SELECTOR = 'li.b_algo'
TITLE_LINK_SELECTOR = 'h2 a'
SNIPPET_SELECTOR = 'div.b_caption p'

# Allowed job/ATS hosts where company can be reliably inferred
ALLOWED_JOB_HOST_SUFFIXES = [
    "boards.greenhouse.io",
    "greenhouse.io",
    "lever.co",
    "jobs.lever.co",
    "myworkdayjobs.com",
    "workdayjobs.com",
    "jobs.workable.com",
    "wellfound.com",
    "angel.co",
    "ashbyhq.com",
    "jobs.ashbyhq.com",
    "join.com",
    "smartrecruiters.com",
]

# Basic Unicode ranges to filter out CJK-heavy texts
CJK_RANGES = [
    (0x4E00, 0x9FFF),
    (0x3400, 0x4DBF),
    (0x3040, 0x309F),
    (0x30A0, 0x30FF),
    (0xAC00, 0xD7AF),
]

def is_mostly_cjk(text: str, threshold: float = 0.2) -> bool:
    if not text:
        return False
    total = len(text)
    if total == 0:
        return False
    cjk = 0
    for ch in text:
        code = ord(ch)
        for start, end in CJK_RANGES:
            if start <= code <= end:
                cjk += 1
                break
    return (cjk / total) >= threshold

def initialize_driver():
    """Initializes and returns the Chrome WebDriver with robust options."""
    try:
        # Configure Chrome options for robustness
        options = Options()
        # Add common arguments to fix execution issues
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--start-maximized")
        # Set a user agent to mimic a regular browser
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36")
        options.add_argument("--lang=en-US")
        options.add_argument("--accept-language=en-IN,en;q=0.9")
        
        # Set the location of the Chrome browser binary using the path you provided
        if CHROME_BINARY_PATH:
            options.binary_location = CHROME_BINARY_PATH

        # --- PATH HANDLING FOR CHROMEDRIVER ---
        # If DRIVER_PATH (for chromedriver.exe) is specified, use the Service method.
        if DRIVER_PATH:
            service = Service(DRIVER_PATH)
            driver = webdriver.Chrome(service=service, options=options)
        else:
            # Assumes ChromeDriver is in PATH or automatically managed
            driver = webdriver.Chrome(options=options)
        # -----------------------------------
        
        return driver
    except Exception as e:
        print(f"Error initializing WebDriver: {e}")
        print("Please ensure you have Chrome installed and ChromeDriver is accessible.")
        print("If the error persists, you need to set the DRIVER_PATH variable to the absolute path of your downloaded chromedriver.exe.")
        return None

def build_search_url(query: str, page_index: int) -> str:
    """Builds a search URL for the configured engine and page index."""
    if SEARCH_ENGINE == "google":
        # Google uses 'start' as zero-based index of first result
        start_param = page_index * RESULTS_PER_PAGE
        base = "https://www.google.com/search?q={query}&start={start}&hl=en&gl=IN&pws=0"
        return base.format(query=quote_plus(query), start=start_param)
    # Default: Bing uses 'first' as 1-based index of first result
    first_param = page_index * RESULTS_PER_PAGE + 1
    return BASE_SEARCH_URL.format(query=quote_plus(query), first=first_param)

def get_host(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return ""

def is_allowed_job_host(url: str) -> bool:
    host = get_host(url)
    for suffix in ALLOWED_JOB_HOST_SUFFIXES:
        if host.endswith(suffix):
            return True
    return False

def decode_bing_redirect(url: str) -> str:
    """If the URL is a Bing redirect (bing.com/ck/a), extract the real target from 'u=' param."""
    try:
        parsed = urlparse(url)
        if "bing.com" in parsed.netloc and (parsed.path.startswith("/ck/") or parsed.path.startswith("/ck/a")):
            params = parse_qs(parsed.query)
            if "u" in params and params["u"]:
                return unquote(params["u"][0])
        # Some redirects go via r.msn.com with 'r' parameter containing target URL
        if parsed.netloc.lower().endswith("r.msn.com"):
            params = parse_qs(parsed.query)
            if "r" in params and params["r"]:
                return unquote(params["r"][0])
        return url
    except Exception:
        return url

def decode_google_redirect(url: str) -> str:
    """If the URL is a Google redirect (/url?q=target), extract 'q' param."""
    try:
        parsed = urlparse(url)
        if parsed.netloc.startswith("www.google.") and parsed.path == "/url":
            params = parse_qs(parsed.query)
            if "q" in params and params["q"]:
                return unquote(params["q"][0])
        return url
    except Exception:
        return url

def handle_google_consent(driver):
    """Attempt to accept Google consent screen if present."""
    try:
        # Common consent buttons
        possible_selectors = [
            'button[aria-label="Accept all"]',
            '#L2AGLb',
            'button:contains("I agree")',
        ]
        for sel in possible_selectors:
            try:
                btns = driver.find_elements(By.CSS_SELECTOR, sel)
                if btns:
                    btns[0].click()
                    time.sleep(0.5)
                    return
            except Exception:
                continue
        # Fallback: click any button containing accept text
        buttons = driver.find_elements(By.TAG_NAME, 'button')
        for b in buttons:
            try:
                t = b.text.strip().lower()
                if t in ("agree", "accept all", "i agree", "accept"):
                    b.click()
                    time.sleep(0.5)
                    return
            except Exception:
                continue
    except Exception:
        return

def normalize_company_name(name: str) -> str:
    return ''.join(ch for ch in name.lower().strip() if ch.isalnum() or ch.isspace()).strip()

def extract_company_from_greenhouse(url: str) -> str:
    # boards.greenhouse.io/<company>/jobs/<id>
    try:
        p = urlparse(url)
        parts = [seg for seg in p.path.split('/') if seg]
        if len(parts) >= 1:
            if parts[0] == 'job':
                return ""
            return parts[0].replace('-', ' ')
    except Exception:
        pass
    return ""

def extract_company_from_lever(url: str) -> str:
    # jobs.lever.co/<company>/<role>
    try:
        p = urlparse(url)
        parts = [seg for seg in p.path.split('/') if seg]
        if len(parts) >= 1:
            return parts[0].replace('-', ' ')
    except Exception:
        pass
    return ""

def extract_company_from_workday(url: str) -> str:
    # <company>.myworkdayjobs.com or <company>.workdayjobs.com
    try:
        host = get_host(url)
        if host.endswith("myworkdayjobs.com"):
            sub = host.replace('.myworkdayjobs.com', '')
            return sub.replace('-', ' ').replace('.', ' ')
        if host.endswith("workdayjobs.com"):
            sub = host.replace('.workdayjobs.com', '')
            return sub.replace('-', ' ').replace('.', ' ')
    except Exception:
        pass
    return ""

def extract_company_from_workable(url: str) -> str:
    # jobs.workable.com/<company>/...
    try:
        p = urlparse(url)
        parts = [seg for seg in p.path.split('/') if seg]
        if parts:
            return parts[0].replace('-', ' ')
    except Exception:
        pass
    return ""

def extract_company_from_ashby(url: str) -> str:
    # jobs.ashbyhq.com/<company>/...
    try:
        p = urlparse(url)
        parts = [seg for seg in p.path.split('/') if seg]
        if parts:
            return parts[0].replace('-', ' ')
    except Exception:
        pass
    return ""

def extract_company_from_smartrecruiters(url: str) -> str:
    # jobs.smartrecruiters.com/<CompanyName>/...
    try:
        p = urlparse(url)
        parts = [seg for seg in p.path.split('/') if seg]
        if parts:
            return parts[0].replace('-', ' ')
    except Exception:
        pass
    return ""

def extract_company_from_host_and_title(url: str, title: str) -> str:
    host = get_host(url)
    if host.endswith('boards.greenhouse.io') or host.endswith('greenhouse.io'):
        c = extract_company_from_greenhouse(url)
        if c:
            return c
    if host.endswith('jobs.lever.co') or host.endswith('lever.co'):
        c = extract_company_from_lever(url)
        if c:
            return c
    if host.endswith('myworkdayjobs.com') or host.endswith('workdayjobs.com'):
        c = extract_company_from_workday(url)
        if c:
            return c
    if host.endswith('jobs.workable.com'):
        c = extract_company_from_workable(url)
        if c:
            return c
    if host.endswith('jobs.ashbyhq.com') or host.endswith('ashbyhq.com'):
        c = extract_company_from_ashby(url)
        if c:
            return c
    if host.endswith('smartrecruiters.com'):
        c = extract_company_from_smartrecruiters(url)
        if c:
            return c
    # Fallback heuristics from title like "Company - Software Engineer ..."
    try:
        t = title.strip()
        # Split on common separators
        for sep in [" | ", " – ", " - "]:
            if sep in t:
                left = t.split(sep)[0]
                if len(left.split()) <= 5 and not any(w.lower() in left.lower() for w in ["software", "engineer", "developer", "remote", "contract", "india"]):
                    return left
    except Exception:
        pass
    return ""

def contains_remote_contract_keywords(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    has_remote = any(k in t for k in ["remote", "work from home", "wfh"])
    has_contract = any(k in t for k in ["contract", "contractor", "temporary", "temp", "freelance"])
    return has_remote and has_contract

def contains_india(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return any(k in t for k in ["india", "in", "bengaluru", "bangalore", "mumbai", "pune", "hyderabad", "gurgaon", "gurugram", "noida", "delhi", "chennai"]) 

def contains_experience_preference(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return any(k in t for k in ["3+ years", "3 years", "3-5 years", "3 to 5 years", "3 yrs", "three years"]) 

BLACKLIST_HOST_SUFFIXES = [
    "zhihu.com",
    "baidu.com",
    "weibo.cn",
    "weixin.qq.com",
    "jianshu.com",
    "csdn.net",
]

def is_blacklisted_host(url: str) -> bool:
    try:
        host = urlparse(url).netloc.lower()
        for suffix in BLACKLIST_HOST_SUFFIXES:
            if host.endswith(suffix):
                return True
        return False
    except Exception:
        return False

def contains_mumbai_hint(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return ("mumbai" in t) or ("maharashtra" in t) or ("bombay" in t)

def scrape_bing_search(driver):
    """
    Navigates to Bing search results, scrapes data, and returns a list of dictionaries.
    """
    print("Navigating to search results (engine: {} )...".format(SEARCH_ENGINE))
    scraped_data = []
    seen_urls = set()

    # Resume support: read existing CSV URLs to avoid duplicates
    def load_existing_urls_from_csv(filename: str) -> set:
        existing = set()
        try:
            with open(filename, 'r', encoding='utf-8', newline='') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    url = row.get("URL")
                    if url:
                        existing.add(url)
        except FileNotFoundError:
            pass
        except Exception:
            pass
        return existing

    seen_urls |= load_existing_urls_from_csv(OUTPUT_FILE)

    # Prepare CSV for live append; ensure header if file doesn't exist
    def ensure_csv_header(filename: str, fieldnames):
        try:
            with open(filename, 'r', encoding='utf-8') as _:
                return
        except FileNotFoundError:
            with open(filename, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()

    fieldnames = ["Title", "Snippet", "URL", "Company", "SourceHost", "RemoteContractHint", "IndiaHint", "ExperienceHint"]
    ensure_csv_header(OUTPUT_FILE, fieldnames)

    # Keep paginating until target reached or no new results
    page_index = 0
    empty_page_streak = 0
    # Allow more empty pages before giving up to avoid early exit
    while len(scraped_data) < RESULTS_TARGET and empty_page_streak < 1000:
        page_url = build_search_url(SEARCH_QUERY, page_index)
        print(f"Loading page {page_index + 1}: {page_url}")
        driver.get(page_url)

        try:
            if SEARCH_ENGINE == "google":
                handle_google_consent(driver)
                # Wait for at least one organic result title to appear
                WebDriverWait(driver, 20).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, 'div#search h3'))
                )
            else:
                WebDriverWait(driver, 20).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, LIST_ITEM_SELECTOR))
                )
        except TimeoutException:
            print("Timed out waiting for results. Continuing to next page.")
            empty_page_streak += 1
            page_index += 1
            time.sleep(random.uniform(1.0, 2.0))
            continue

        # Choose selectors per engine
        if SEARCH_ENGINE == "google":
            # Modern Google results
            list_selector = 'div.MjjYud, div.g'
            title_selector = 'h3'
            link_selector = 'a'
            snippet_selector = 'div.VwiC3b, div.IsZvec'
        else:
            list_selector = LIST_ITEM_SELECTOR
            title_selector = TITLE_LINK_SELECTOR
            link_selector = TITLE_LINK_SELECTOR
            snippet_selector = SNIPPET_SELECTOR

        list_items = driver.find_elements(By.CSS_SELECTOR, list_selector)
        print(f"Found {len(list_items)} results on page {page_index + 1}.")

        new_items_this_page = 0
        seen_companies = set()
        # Resume support: also avoid duplicate companies already in CSV
        def load_existing_companies_from_csv(filename: str) -> set:
            existing = set()
            try:
                with open(filename, 'r', encoding='utf-8', newline='') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        comp = row.get("Company")
                        if comp:
                            existing.add(normalize_company_name(comp))
            except FileNotFoundError:
                pass
            except Exception:
                pass
            return existing

        seen_companies |= load_existing_companies_from_csv(OUTPUT_FILE)
        for i, item in enumerate(list_items):
            try:
                # Title and link
                if SEARCH_ENGINE == "google":
                    # Prefer anchor that wraps the H3; fall back safely
                    link_candidates = item.find_elements(By.XPATH, './/a[h3]')
                    if not link_candidates:
                        link_candidates = item.find_elements(By.CSS_SELECTOR, 'a')
                    title_candidates = item.find_elements(By.CSS_SELECTOR, title_selector)
                    if not link_candidates or not title_candidates:
                        continue
                    link_el = link_candidates[0]
                    title_el = title_candidates[0]
                    title_text = title_el.text.strip()
                    if not title_text:
                        continue
                    url = link_el.get_attribute('href')
                    if not url:
                        continue
                    url = decode_google_redirect(url)
                else:
                    title_elements = item.find_elements(By.CSS_SELECTOR, title_selector)
                    if not title_elements:
                        continue
                    title_element = title_elements[0]
                    title_text = title_element.text.strip()
                    if not title_text:
                        continue
                    url = title_element.get_attribute('href')
                    if not url:
                        continue
                    url = decode_bing_redirect(url)

                if not url or url in seen_urls:
                    continue

                try:
                    snippet_elements = item.find_elements(By.CSS_SELECTOR, snippet_selector)
                    snippet_text = snippet_elements[0].text.strip() if snippet_elements else ""
                except NoSuchElementException:
                    snippet_text = ""

                # Skip known unwanted hosts first
                if is_blacklisted_host(url):
                    continue
                # Only allow known job/ATS hosts where we can infer company reliably
                if not is_allowed_job_host(url):
                    continue
                # Keyword and language filters
                if is_mostly_cjk(title_text) or is_mostly_cjk(snippet_text):
                    continue
                # Prefer remote+contract and India hints
                rc_hint = contains_remote_contract_keywords(title_text + " " + snippet_text)
                in_hint = contains_india(title_text + " " + snippet_text)
                exp_hint = contains_experience_preference(title_text + " " + snippet_text)
                if not (rc_hint and in_hint):
                    # If hints not in snippet/title, try URL path hints
                    url_lower = url.lower()
                    rc_hint = rc_hint or any(k in url_lower for k in ["contract", "remote"])
                    in_hint = in_hint or any(k in url_lower for k in ["in", "india"])  # best effort

                # Extract company and dedupe by company
                company = extract_company_from_host_and_title(url, title_text)
                if not company:
                    continue
                normalized_company = normalize_company_name(company)
                if not normalized_company or normalized_company in seen_companies:
                    continue

                row = {
                    "Title": title_text,
                    "Snippet": snippet_text,
                    "URL": url,
                    "Company": company,
                    "SourceHost": get_host(url),
                    "RemoteContractHint": "yes" if rc_hint else "no",
                    "IndiaHint": "yes" if in_hint else "no",
                    "ExperienceHint": "yes" if exp_hint else "no",
                }
                # Live append to CSV
                with open(OUTPUT_FILE, 'a', encoding='utf-8', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writerow(row)
                scraped_data.append(row)
                seen_urls.add(url)
                seen_companies.add(normalized_company)
                new_items_this_page += 1

                if len(scraped_data) >= RESULTS_TARGET:
                    print(f"Reached target of {RESULTS_TARGET} results.")
                    return scraped_data

            except StaleElementReferenceException:
                print(f"Skipping a result due to Stale Element.")
                continue
            except Exception as e:
                print(f"An unexpected error occurred processing a result: {e}")
                continue

        if new_items_this_page == 0:
            empty_page_streak += 1
        else:
            empty_page_streak = 0

        # Gentle randomized rate limit between pages
        time.sleep(random.uniform(1.2, 2.6))
        page_index += 1

    return scraped_data

def save_to_csv(data, filename):
    """Saves the extracted data to a CSV file."""
    if not data:
        print("No data to save.")
        return

    keys = data[0].keys()
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        dict_writer = csv.DictWriter(f, fieldnames=keys)
        dict_writer.writeheader()
        dict_writer.writerows(data)
    print(f"\nSuccessfully saved {len(data)} records to {filename}")

if __name__ == "__main__":
    driver = initialize_driver()
    if driver:
        try:
            extracted_data = scrape_bing_search(driver)
            save_to_csv(extracted_data, OUTPUT_FILE)
        finally:
            print("\nClosing browser...")
            driver.quit()
