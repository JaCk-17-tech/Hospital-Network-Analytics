"""Collect verified hospital records & coordinates from OpenStreetMap Overpass API (ODbL)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"

CITY_BBOXES = {
    "Nagercoil": ("Tamil Nadu", "8.11,77.36,8.24,77.49"),
    "Tirunelveli": ("Tamil Nadu", "8.65,77.65,8.79,77.80"),
    "Thiruvananthapuram": ("Kerala", "8.42,76.87,8.60,77.03"),
}

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


def _infer_type(name: str, tags: dict[str, str]) -> str:
    op = (tags.get("operator:type") or tags.get("operator") or "").lower()
    low = name.lower()
    if op in {"government", "public"} or any(
        k in low for k in ["govt", "government", "medical college", "taluk", "district", "general hospital", "phc", "chc", "uphc", "esi"]
    ):
        return "Government"
    return "Private"


def fetch_osm_hospitals() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    for city, (state, bbox) in CITY_BBOXES.items():
        query = f"""
        [out:json][timeout:30];
        (
          node["amenity"="hospital"]({bbox});
          way["amenity"="hospital"]({bbox});
          relation["amenity"="hospital"]({bbox});
        );
        out center tags;
        """
        data = None
        for endpoint in OVERPASS_ENDPOINTS:
            for attempt in range(2):
                try:
                    resp = requests.post(
                        endpoint,
                        data={"data": query},
                        headers={"User-Agent": "HospitalNetworkAnalyticsDashboard/1.0"},
                        timeout=40,
                    )
                    if resp.status_code == 200 and resp.text.strip().startswith("{"):
                        data = resp.json()
                        break
                except Exception:
                    pass
                time.sleep(3.0)
            if data:
                break

        if not data:
            print(f"[OSM] Failed to fetch {city}")
            continue

        city_count = 0
        for el in data.get("elements", []):
            tags = el.get("tags", {})
            name = (tags.get("name") or tags.get("name:en") or "").strip()
            if not name or len(name) < 3:
                continue

            lat = el.get("lat") or (el.get("center") or {}).get("lat")
            lon = el.get("lon") or (el.get("center") or {}).get("lon")
            if lat is None or lon is None:
                continue

            addr_parts = [
                tags.get("addr:housename"),
                tags.get("addr:street"),
                tags.get("addr:suburb") or tags.get("addr:locality"),
                tags.get("addr:city") or city,
                tags.get("addr:postcode"),
            ]
            addr = ", ".join(str(p).strip() for p in addr_parts if p and str(p).strip())
            if not addr:
                addr = tags.get("addr:full") or f"{city}, {state}"

            phone = tags.get("phone") or tags.get("contact:phone")
            email = tags.get("email") or tags.get("contact:email")
            website = tags.get("website") or tags.get("contact:website")
            emerg = 1 if (tags.get("emergency") or "").lower() == "yes" else None

            specs_raw = tags.get("healthcare:speciality") or tags.get("speciality") or "General Medicine"
            specs = [s.strip().title() for s in specs_raw.replace(";", ",").split(",") if s.strip()]

            facilities = []
            if emerg == 1:
                facilities.append("Emergency")
            if (tags.get("icu") or "").lower() == "yes":
                facilities.append("ICU")

            records.append({
                "hospital_name": name,
                "city": city,
                "state": state,
                "hospital_type": _infer_type(name, tags),
                "address": addr,
                "pincode": tags.get("addr:postcode"),
                "contact_number": phone,
                "email": email,
                "website": website,
                "latitude": round(float(lat), 7),
                "longitude": round(float(lon), 7),
                "coord_source": "OpenStreetMap Overpass API",
                "specialties": specs,
                "facilities": facilities,
                "rating": None,
                "review_count": None,
                "emergency_available": emerg,
                "icu_available": 1 if "ICU" in facilities else None,
                "pharmacy_available": None,
                "lab_available": None,
                "doctors_info": None,
                "source_url": "https://www.openstreetmap.org/",
                "scraped_at": scraped_at,
                "verification_status": "verified_osm",
            })
            city_count += 1

        print(f"[OSM] {city}: {city_count} hospitals with verified coordinates")
        time.sleep(4.0)

    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    out = DATASET_DIR / "raw_osm_hospitals.json"
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    return records


if __name__ == "__main__":
    fetch_osm_hospitals()
