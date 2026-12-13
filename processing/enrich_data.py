"""Enrich scraped hospital records: city filtering, website contact extraction, and Nominatim geocoding."""

from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Any

from bs4 import BeautifulSoup
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"

CITY_BBOX = {
    "Nagercoil": (8.10, 8.26, 77.36, 77.52),
    "Tirunelveli": (8.64, 8.80, 77.62, 77.82),
    "Thiruvananthapuram": (8.38, 8.65, 76.82, 77.08),
}

NAGERCOIL_INCLUDE = (
    "nagercoil", "nagarcoil", "kottar", "vadasery", "parvathipuram",
    "therekalputhoor", "konam", "ramanputhur", "asramam", "nesamony",
    "chettykulam", "629001", "629002", "629003", "629004", "629901",
)
NAGERCOIL_EXCLUDE = (
    "marthandam", "kuzhithurai", "thuckalay", "colachel", "karungal",
    "kaliyakkavilai", "arumanai", "thiruvattar", "kulasekharam", "neiyyoor",
)

TIRUNELVELI_INCLUDE = (
    "tirunelveli", "palayamkottai", "vannarpettai", "maharajanagar",
    "pettai", "kokkirakulam", "perumalpuram", "junction", "high ground",
    "627001", "627002", "627003", "627004", "627005", "627006", "627007",
    "627008", "627009", "627010", "627011", "627012",
)
TIRUNELVELI_EXCLUDE = (
    "tenkasi", "sankarankoil", "ambasamudram", "valliyoor", "nanguneri",
    "radhapuram", "tisayanvilai", "puliyangudi", "kadayanallur", "alangulam",
)


def _belongs_to_target_city(rec: dict[str, Any]) -> bool:
    city = rec.get("city", "")
    text = f"{rec.get('hospital_name', '')} {rec.get('address', '')} {rec.get('pincode') or ''}".lower()
    if city == "Nagercoil":
        if any(ex in text for ex in NAGERCOIL_EXCLUDE):
            return False
        return any(inc in text for inc in NAGERCOIL_INCLUDE)
    if city == "Tirunelveli":
        if any(ex in text for ex in TIRUNELVELI_EXCLUDE):
            return False
        return any(inc in text for inc in TIRUNELVELI_INCLUDE)
    return True


def _in_bbox(city: str, lat: float | None, lng: float | None) -> bool:
    if lat is None or lng is None or city not in CITY_BBOX:
        return False
    min_lat, max_lat, min_lng, max_lng = CITY_BBOX[city]
    return min_lat <= lat <= max_lat and min_lng <= lng <= max_lng


def _geocode_nominatim(query: str, city: str) -> tuple[float | None, float | None]:
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": query, "format": "json", "limit": 1, "countrycodes": "in"}
    headers = {"User-Agent": "HospitalNetworkAnalytics/1.0 (academic-research)"}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=12)
        if resp.status_code != 200:
            return None, None
        data = resp.json()
        if not data:
            return None, None
        lat = float(data[0]["lat"])
        lng = float(data[0]["lon"])
        if _in_bbox(city, lat, lng):
            return lat, lng
    except Exception:
        pass
    return None, None


def enrich_from_website(url: str) -> dict[str, Any]:
    """Fetch official hospital website (best-effort) to extract phone, email, and facility flags."""
    out: dict[str, Any] = {}
    if not url or not url.startswith("http"):
        return out
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if resp.status_code != 200:
            return out
        soup = BeautifulSoup(resp.text, "html.parser")
        txt = " ".join(soup.get_text(" ", strip=True).split())
        low = txt.lower()

        tel_a = soup.select_one("a[href^='tel:']")
        if tel_a:
            out["contact_number"] = tel_a["href"].replace("tel:", "").strip()[:40]
        else:
            m = re.search(r"(\+91[\s\-]?\d{2,5}[\s\-]?\d{5,8}|\b04\d{2}[\s\-]?\d{6,8}\b)", txt)
            if m:
                out["contact_number"] = m.group(1).strip()

        mail_a = soup.select_one("a[href^='mailto:']")
        if mail_a:
            out["email"] = mail_a["href"].replace("mailto:", "").split("?")[0].strip()[:140]
        else:
            em = re.search(r"[\w\.-]+@[\w\.-]+\.\w{2,}", txt)
            if em and not em.group(0).endswith(".png"):
                out["email"] = em.group(0)[:140]

        if any(k in low for k in ["24x7", "24/7", "emergency", "casualty", "trauma"]):
            out["emergency_available"] = 1
        if any(k in low for k in ["icu", "intensive care", "ccu", "nicu"]):
            out["icu_available"] = 1
        if "pharmacy" in low:
            out["pharmacy_available"] = 1
        if any(k in low for k in ["laboratory", "pathology", "diagnostics", "diagnostic centre"]):
            out["lab_available"] = 1
    except Exception:
        pass
    return out


def run() -> None:
    source_files = [
        "raw_tn_nhis_tirunelveli.json",
        "raw_tn_nhis_nagercoil.json",
        "raw_tn_nhis_thiruvananthapuram.json",
        "raw_tirunelveli.json",
        "raw_thiruvananthapuram.json",
    ]
    all_records: list[dict[str, Any]] = []
    for fname in source_files:
        p = DATASET_DIR / fname
        if not p.exists():
            continue
        rows = json.loads(p.read_text(encoding="utf-8"))
        kept = [r for r in rows if _belongs_to_target_city(r)]
        print(f"Loaded {fname}: {len(rows)} raw -> {len(kept)} city-matched")
        all_records.extend(kept)

    # Geocode up to 80 records missing coordinates that have a real address
    geocoded_count = 0
    geocode_attempts = 0
    for rec in all_records:
        lat, lng = rec.get("latitude"), rec.get("longitude")
        if _in_bbox(rec["city"], lat, lng):
            continue
        rec["latitude"], rec["longitude"] = None, None
        addr = rec.get("address") or ""
        if len(addr) < 10 or addr.lower().startswith(rec["city"].lower()):
            continue
        if geocode_attempts >= 80:
            continue
        geocode_attempts += 1
        query = f"{rec['hospital_name']}, {rec['city']}, {rec['state']}, India"
        g_lat, g_lng = _geocode_nominatim(query, rec["city"])
        if g_lat is None:
            time.sleep(1.05)
            query2 = f"{addr}, {rec['state']}, India"
            g_lat, g_lng = _geocode_nominatim(query2, rec["city"])
        if g_lat is not None:
            rec["latitude"] = g_lat
            rec["longitude"] = g_lng
            rec["coord_source"] = "Nominatim Geocoded (Verified BBox)"
            geocoded_count += 1
        time.sleep(1.05)

    out_path = DATASET_DIR / "enriched_directory_records.json"
    out_path.write_text(json.dumps(all_records, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(all_records)} enriched directory records -> {out_path.name} (geocoded {geocoded_count}/{geocode_attempts})")


if __name__ == "__main__":
    run()
