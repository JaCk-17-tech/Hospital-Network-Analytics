"""Geocode hospitals missing coordinates in MySQL using Google Geocoding API."""

from __future__ import annotations

import os
from pathlib import Path
import sys

from dotenv import load_dotenv
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

load_dotenv(BASE_DIR / ".env")
from database.db_connection import get_connection


def geocode_missing() -> int:
    api_key = (os.getenv("GOOGLE_PLACES_API_KEY") or os.getenv("GOOGLE_MAPS_API_KEY") or "").strip()
    if not api_key:
        print("Error: GOOGLE_MAPS_API_KEY / GOOGLE_PLACES_API_KEY is not set in .env.")
        return 0

    conn = get_connection()
    updated = 0
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT h.hospital_id, h.hospital_name, c.city_name, c.state
            FROM hospitals h
            JOIN cities c ON h.city_id = c.city_id
            WHERE h.latitude IS NULL OR h.longitude IS NULL
            """
        )
        rows = cur.fetchall()
        for hid, name, city, state in rows:
            resp = requests.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"address": f"{name}, {city}, {state}, India", "key": api_key},
                timeout=8,
            )
            data = resp.json()
            if data.get("status") == "OK" and data.get("results"):
                loc = data["results"][0]["geometry"]["location"]
                cur.execute(
                    "UPDATE hospitals SET latitude = %s, longitude = %s WHERE hospital_id = %s",
                    (float(loc["lat"]), float(loc["lng"]), hid),
                )
                updated += 1
        conn.commit()
    finally:
        conn.close()
    print(f"[Geocode] Updated {updated} hospitals with verified Google coordinates.")
    return updated


if __name__ == "__main__":
    geocode_missing()
