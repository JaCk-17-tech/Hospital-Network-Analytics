"""Selenium scraper for TN-NHIS (https://www.tn-nhis.net/hospitals) by district."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import time
from typing import Any

from bs4 import BeautifulSoup
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from scraping.scraper_utils import DATASET_DIR, get_chrome_driver


def _extract_lat_lng_from_map_url(url: str | None) -> tuple[float | None, float | None]:
    if not url:
        return None, None
    m = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+)", url) or re.search(
        r"[?&](?:q|ll|query)=(-?\d+\.\d+),(-?\d+\.\d+)", url
    )
    if m:
        return float(m.group(1)), float(m.group(2))
    return None, None


def _parse_card_lines(card_el: Any, city: str, state: str, scraped_at: str) -> dict[str, Any] | None:
    lines = [
        " ".join(s.split())
        for s in card_el.get_text("\n", strip=True).splitlines()
        if s.strip()
    ]
    if not lines:
        return None

    # First non-empty line is English hospital name
    name = lines[0]
    if len(name) < 3 or name.lower().startswith("hospital results"):
        return None

    hosp_type = "Government" if any(l.lower() in {"government", "govt"} for l in lines[:6]) else "Private"
    if any(k in name.lower() for k in ["govt", "government", "medical college", "esi ", "taluk", "district"]):
        hosp_type = "Government"

    address_parts: list[str] = []
    pincode = None
    specialties: list[str] = []
    contact = None

    mode = None
    for line in lines[1:]:
        low = line.lower()
        if low == "address":
            mode = "addr"
            continue
        if low == "specialties":
            mode = "spec"
            continue
        if low == "contact":
            mode = "contact"
            continue
        if "view on map" in low or "opens in a new tab" in low:
            mode = None
            continue

        if mode == "addr":
            pin_m = re.search(r"PIN\s*(\d{3}\s*\d{3})", line, re.I)
            if pin_m:
                pincode = pin_m.group(1).replace(" ", "")
            elif not line.startswith("·") and re.search(r"[A-Za-z]", line):
                # Skip pure Tamil lines if English line already captured
                address_parts.append(line)
        elif mode == "spec":
            for sp in line.split(","):
                sp_clean = sp.strip()
                if sp_clean and sp_clean not in specialties:
                    specialties.append(sp_clean)
        elif mode == "contact":
            if re.search(r"\d{5,}", line.replace("-", "").replace(" ", "")):
                contact = line.strip(" ,|")

    map_a = card_el.find("a", href=True)
    map_url = map_a["href"] if map_a else None
    lat, lng = _extract_lat_lng_from_map_url(map_url)

    address = ", ".join(dict.fromkeys(address_parts))
    if not address:
        address = f"{city}, {state}"

    return {
        "hospital_name": name,
        "city": city,
        "state": state,
        "hospital_type": hosp_type,
        "address": address,
        "pincode": pincode,
        "contact_number": contact,
        "email": None,
        "website": None,
        "latitude": lat,
        "longitude": lng,
        "coord_source": "TN-NHIS Map Link" if lat is not None else None,
        "specialties": specialties or ["General Medicine"],
        "facilities": [],
        "emergency_available": False,
        "icu_available": False,
        "pharmacy_available": False,
        "lab_available": False,
        "source_name": "TN-NHIS Network Hospitals",
        "source_url": "https://www.tn-nhis.net/hospitals",
        "source_type": "government_insurance_directory",
        "scraped_at": scraped_at,
    }


def scrape_tn_nhis_district(
    district_option: str,
    target_city: str,
    target_state: str,
    max_pages: int = 20,
) -> list[dict[str, Any]]:
    """Scrape all pages of TN-NHIS network hospitals for a given district dropdown value."""
    driver = get_chrome_driver(headless=True)
    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    records: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    try:
        driver.get("https://www.tn-nhis.net/hospitals")
        WebDriverWait(driver, 25).until(
            lambda d: len(d.find_elements(By.CSS_SELECTOR, "select option")) > 5
        )
        time.sleep(1.5)
        sel = Select(driver.find_element(By.TAG_NAME, "select"))
        sel.select_by_visible_text(district_option)
        time.sleep(2.5)

        for _ in range(max_pages):
            soup = BeautifulSoup(driver.page_source, "html.parser")
            map_links = [
                a for a in soup.find_all("a", href=True)
                if "view on map" in a.get_text(" ", strip=True).lower()
            ]
            for a in map_links:
                card = a.parent
                while card and card.name not in {"article", "li", "body"}:
                    txt = card.get_text(" ", strip=True)
                    if "Address" in txt and ("Specialties" in txt or "Contact" in txt):
                        break
                    card = card.parent
                if not card or card.name == "body":
                    continue
                rec = _parse_card_lines(card, target_city, target_state, scraped_at)
                if rec:
                    key = f"{rec['hospital_name'].lower()}|{rec['pincode'] or ''}"
                    if key not in seen_keys:
                        seen_keys.add(key)
                        records.append(rec)

            # Click Next if enabled
            next_btns = [
                b for b in driver.find_elements(By.TAG_NAME, "button")
                if b.text.strip().lower() == "next" and b.is_enabled()
            ]
            if not next_btns:
                break
            next_btns[0].click()
            time.sleep(1.5)
    finally:
        driver.quit()

    return records


def main() -> None:
    targets = [
        ("Tirunelveli", "Tirunelveli", "Tamil Nadu", "raw_tn_nhis_tirunelveli.json"),
        ("Kanyakumari", "Nagercoil", "Tamil Nadu", "raw_tn_nhis_nagercoil.json"),
        ("Tiruvandrum", "Thiruvananthapuram", "Kerala", "raw_tn_nhis_thiruvananthapuram.json"),
    ]
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    for district_opt, city, state, fname in targets:
        rows = scrape_tn_nhis_district(district_opt, city, state)
        out = DATASET_DIR / fname
        out.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"TN-NHIS [{district_opt}] -> {len(rows)} records saved to {out.name}")


if __name__ == "__main__":
    main()
