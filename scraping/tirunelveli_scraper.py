"""Selenium + HTML scraper for Tirunelveli, Tamil Nadu."""

from __future__ import annotations

from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

from scraping.scraper_utils import _infer_hospital_type, save_raw_json, scrape_s3waas_hospitals

TIRUNELVELI_UTILITY_URL = "https://tirunelveli.nic.in/public-utility-category/hospitals/"
TIRUNELVELI_HEALTH_URL = "https://tirunelveli.nic.in/health/"


def _scrape_health_table() -> list[dict]:
    records: list[dict] = []
    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    resp = requests.get(TIRUNELVELI_HEALTH_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    for tr in soup.select("table tr"):
        cols = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.select("td")]
        if len(cols) < 2:
            continue
        name = cols[1] if cols[0].rstrip(".").isdigit() and len(cols) >= 2 else cols[0]
        place = cols[2] if len(cols) >= 3 else "Tirunelveli"
        if not name or "name of" in name.lower():
            continue
        # Only keep Tirunelveli / Palayamkottai records for Tirunelveli city
        if not any(k in (name + " " + place).lower() for k in ["tirunelveli", "palayamkottai"]):
            continue
        records.append({
            "hospital_name": name,
            "city": "Tirunelveli",
            "state": "Tamil Nadu",
            "hospital_type": _infer_hospital_type(name),
            "address": f"{place}, Tirunelveli, Tamil Nadu",
            "contact_number": None,
            "email": None,
            "website": None,
            "latitude": None,
            "longitude": None,
            "specialties": ["General Medicine", "Blood Bank"],
            "facilities": ["Blood Bank"],
            "emergency_available": 1 if "medical college" in name.lower() else None,
            "source_name": "Tirunelveli District Health Directory",
            "source_url": TIRUNELVELI_HEALTH_URL,
            "source_type": "government_directory",
            "scraped_at": scraped_at,
        })
    return records


def run() -> int:
    records = scrape_s3waas_hospitals(
        base_url=TIRUNELVELI_UTILITY_URL,
        city="Tirunelveli",
        state="Tamil Nadu",
        max_pages=10,
    )
    for r in records:
        r["source_name"] = "Tirunelveli District Public Utility"
        r["source_type"] = "government_directory"

    health_records = _scrape_health_table()
    records.extend(health_records)

    out = save_raw_json(records, "raw_tirunelveli.json")
    print(f"[Tirunelveli] Scraped {len(records)} records -> {out}")
    return len(records)


if __name__ == "__main__":
    run()
