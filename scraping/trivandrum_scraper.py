"""Selenium + HTML + Kerala DHS PDF scraper for Thiruvananthapuram, Kerala."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

from bs4 import BeautifulSoup
import pymupdf
import requests

from scraping.scraper_utils import (
    DATASET_DIR,
    save_raw_json,
    scrape_s3waas_hospitals,
)

TVM_GOVT_URL = "https://trivandrum.nic.in/en/public-utility-category/govt-hospitals/"
TVM_PRIV_URL = "https://trivandrum.nic.in/en/public-utility-category/private-hospitals/"
TVM_HEALTH_URL = "https://trivandrum.nic.in/en/health/"
DHS_PDF_PATH = DATASET_DIR / "kerala_dhs_2024_25.pdf"
DHS_PDF_URL = "https://dhs.kerala.gov.in/wp-content/uploads/2025/04/List-of-Modern-Medicine-Institutions-2024-25.pdf"


def _scrape_tvm_health_table(scraped_at: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    resp = requests.get(TVM_HEALTH_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    tables = soup.select("table")
    if not tables:
        return records
    for tr in tables[0].select("tr"):
        cols = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.select("td")]
        if len(cols) < 3 or not cols[0].isdigit():
            continue
        name = cols[1]
        beds = cols[2]
        local_body = cols[3] if len(cols) >= 4 else "Thiruvananthapuram"
        records.append({
            "hospital_name": name,
            "city": "Thiruvananthapuram",
            "state": "Kerala",
            "hospital_type": "Government",
            "address": f"{local_body}, Thiruvananthapuram, Kerala",
            "contact_number": None,
            "email": None,
            "website": None,
            "latitude": None,
            "longitude": None,
            "specialties": ["General Medicine"],
            "facilities": ["Emergency"] if int(beds) >= 100 else [],
            "emergency_available": 1 if int(beds) >= 100 else None,
            "doctors_info": f"Sanctioned Beds: {beds}",
            "source_name": "Thiruvananthapuram District Health",
            "source_url": TVM_HEALTH_URL,
            "source_type": "government_directory",
            "scraped_at": scraped_at,
        })
    return records


def _parse_kerala_dhs_pdf(scraped_at: str) -> list[dict[str, Any]]:
    if not DHS_PDF_PATH.exists():
        return []
    doc = pymupdf.open(DHS_PDF_PATH)
    records: list[dict[str, Any]] = []
    seen: set[str] = set()

    for page in doc:
        if "TVM" not in page.get_text("text"):
            continue
        tabs = page.find_tables()
        for tab in tabs.tables:
            for raw_row in tab.extract():
                row = [" ".join(c.split()) if c else "" for c in raw_row]
                if len(row) < 16 or row[1].upper() != "TVM":
                    continue
                category = row[2]
                name = row[3]
                addr = row[4]
                phone = row[5] if row[5] and row[5].upper() not in {"NIL", "NA", "-"} else None
                local_body = row[7]
                email = row[13] if len(row) > 13 and "@" in row[13] else None
                lat_str = row[14] if len(row) > 14 else ""
                lng_str = row[15] if len(row) > 15 else ""

                # Focus on Thiruvananthapuram Corporation & major hospitals (GH/DH/W&C/TH/CHC/Specialty)
                is_corp = "thiruvananthapuram" in (local_body + " " + addr).lower()
                is_major = any(k in category.upper() for k in ["GH", "DH", "W&C", "W & C", "TH", "SPECIAL", "MENTAL"])
                if not (is_corp or is_major):
                    continue

                try:
                    lat = float(lat_str)
                    lng = float(lng_str)
                    if not (8.1 <= lat <= 9.0 and 76.5 <= lng <= 77.4):
                        lat, lng = None, None
                except ValueError:
                    lat, lng = None, None

                pin_m = re.search(r"\b(695\d{3})\b", addr)
                pincode = pin_m.group(1) if pin_m else None

                key = name.lower()
                if key in seen or len(name) < 3:
                    continue
                seen.add(key)

                records.append({
                    "hospital_name": name,
                    "city": "Thiruvananthapuram",
                    "state": "Kerala",
                    "hospital_type": "Government",
                    "address": addr if len(addr) > 5 else f"{local_body}, Thiruvananthapuram, Kerala",
                    "pincode": pincode,
                    "contact_number": phone,
                    "email": email,
                    "website": None,
                    "latitude": lat,
                    "longitude": lng,
                    "coord_source": "Kerala DHS 2024-25 PDF" if lat is not None else None,
                    "specialties": ["General Medicine"],
                    "facilities": ["Emergency"] if is_major else [],
                    "emergency_available": 1 if is_major else None,
                    "source_name": "Kerala DHS Institutions 2024-25",
                    "source_url": DHS_PDF_URL,
                    "source_type": "government_directory_pdf",
                    "scraped_at": scraped_at,
                })
    return records


def run() -> int:
    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    records: list[dict[str, Any]] = []

    govt = scrape_s3waas_hospitals(TVM_GOVT_URL, "Thiruvananthapuram", "Kerala", max_pages=8)
    for r in govt:
        r["hospital_type"] = "Government"
        r["source_name"] = "Thiruvananthapuram District Govt Hospitals"
        r["source_type"] = "government_directory"
    records.extend(govt)

    priv = scrape_s3waas_hospitals(TVM_PRIV_URL, "Thiruvananthapuram", "Kerala", max_pages=8)
    for r in priv:
        r["hospital_type"] = "Private"
        r["source_name"] = "Thiruvananthapuram District Private Hospitals"
        r["source_type"] = "government_directory"
    records.extend(priv)

    records.extend(_scrape_tvm_health_table(scraped_at))
    records.extend(_parse_kerala_dhs_pdf(scraped_at))

    out = save_raw_json(records, "raw_thiruvananthapuram.json")
    print(f"[Thiruvananthapuram] Scraped {len(records)} records -> {out}")
    return len(records)


if __name__ == "__main__":
    run()
