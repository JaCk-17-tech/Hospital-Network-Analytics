"""Shared Selenium WebDriver utilities and S3WaaS public-utility parser."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from typing import Any

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"


def get_chrome_driver(headless: bool = True) -> webdriver.Chrome:
    """Create a configured Selenium Chrome WebDriver."""
    opts = Options()
    if headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1440,900")
    return webdriver.Chrome(options=opts)


def _infer_hospital_type(name: str) -> str:
    low = name.lower()
    gov_keywords = ["govt", "government", "medical college", "taluk", "district", "phc", "uphc", "chc", "general hospital", "esi", "tb "]
    return "Government" if any(k in low for k in gov_keywords) else "Private"


def scrape_s3waas_hospitals(
    base_url: str,
    city: str,
    state: str,
    max_pages: int = 10,
    delay_sec: float = 1.2,
) -> list[dict[str, Any]]:
    """Scrape paginated S3WaaS district public-utility hospital listings using Selenium."""
    driver = get_chrome_driver(headless=True)
    records: list[dict[str, Any]] = []
    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    try:
        for page in range(1, max_pages + 1):
            url = base_url if page == 1 else f"{base_url.rstrip('/')}/page/{page}/"
            driver.get(url)
            time.sleep(delay_sec)

            if "page not found" in driver.title.lower() or "404" in driver.title.lower():
                break

            soup = BeautifulSoup(driver.page_source, "html.parser")
            # S3WaaS utility cards typically use li.public-utlty-catg, .service-box, .utility-item, or div containing h2/h3
            cards = soup.select("li.public-utlty-catg, .service-box, .utility-box, .col-md-4 .card, .col-sm-6, article")
            if not cards:
                # Fallback: find parent containers of h2/h3 inside main
                main = soup.select_one("main, #main, .main-content") or soup
                cards = [h.parent for h in main.select("h2, h3") if h.get_text(strip=True) and "useful links" not in h.get_text(strip=True).lower()]

            page_hits = 0
            for card in cards:
                heading = card.select_one("h2, h3, .service-title, .card-title")
                if not heading:
                    continue
                name = " ".join(heading.get_text(" ", strip=True).split())
                if not name or "useful links" in name.lower():
                    continue

                full_text = " ".join(card.get_text(" ", strip=True).split())
                # Extract phone numbers
                phone_match = re.search(r"(\+?\d[\d\s\-]{7,15}\d)", full_text)
                phone = phone_match.group(1).strip() if phone_match else None

                # Extract email
                email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", full_text)
                email = email_match.group(0) if email_match else None

                # Extract website link if present
                link_el = card.select_one("a[href^='http']")
                website = link_el["href"] if link_el and "nic.in" not in link_el["href"] else None

                # Extract address (text after removing name & phone)
                addr = full_text.replace(name, "").strip()
                if phone:
                    addr = addr.replace(phone, "").strip()
                addr = re.sub(r"\s{2,}", " ", addr).strip(" ,|-")

                records.append({
                    "hospital_name": name,
                    "city": city,
                    "state": state,
                    "hospital_type": _infer_hospital_type(name),
                    "address": addr if len(addr) > 5 else f"{city}, {state}",
                    "contact_number": phone,
                    "email": email,
                    "website": website,
                    "latitude": None,
                    "longitude": None,
                    "specialties": ["General Medicine"],
                    "facilities": ["Emergency"] if "medical college" in name.lower() or "hospital" in name.lower() else [],
                    "rating": None,
                    "review_count": None,
                    "emergency_available": 1 if ("medical college" in name.lower() or "general hospital" in name.lower()) else None,
                    "icu_available": None,
                    "pharmacy_available": None,
                    "lab_available": None,
                    "doctors_info": None,
                    "source_url": url,
                    "scraped_at": scraped_at,
                })
                page_hits += 1

            if page_hits == 0:
                break
    finally:
        driver.quit()

    return records


def save_raw_json(records: list[dict[str, Any]], filename: str) -> Path:
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    out = DATASET_DIR / filename
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
