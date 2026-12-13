"""Clean, normalize, deduplicate, and optionally geocode scraped hospital records."""

from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Any

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"


def _clean_phone(val: Any) -> str | None:
    if not val or pd.isna(val):
        return None
    s = re.sub(r"[^\d\+\-\s]", "", str(val)).strip()
    return s if len(re.sub(r"\D", "", s)) >= 6 else None


def _geocode_nominatim(name: str, city: str, state: str) -> tuple[float | None, float | None]:
    """Geocode using OpenStreetMap Nominatim (respects 1 req/sec policy; never fabricates)."""
    headers = {"User-Agent": "HospitalNetworkAnalyticsDashboard/1.0"}
    for query in [f"{name}, {city}, {state}, India", f"{name}, {city}, India"]:
        try:
            resp = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": query, "format": "json", "limit": 1},
                headers=headers,
                timeout=8,
            )
            if resp.status_code == 200:
                results = resp.json()
                if results:
                    return float(results[0]["lat"]), float(results[0]["lon"])
        except Exception:
            pass
        time.sleep(1.05)
    return None, None


CITY_BOUNDS = {
    "Nagercoil": (8.05, 8.30, 77.30, 77.55),
    "Tirunelveli": (8.60, 8.85, 77.60, 77.85),
    "Thiruvananthapuram": (8.35, 8.65, 76.82, 77.10),
}


def _extract_pincode(addr: Any, existing: Any) -> str | None:
    if existing and not pd.isna(existing) and re.fullmatch(r"\d{6}", str(existing).strip()):
        return str(existing).strip()
    if addr and not pd.isna(addr):
        m = re.search(r"\b(6\d{5})\b", str(addr))
        if m:
            return m.group(1)
    return None


def clean_all() -> pd.DataFrame:
    """Load all raw JSON files, clean, deduplicate, validate coords, and save cleaned_hospitals.csv."""
    raw_files = [
        DATASET_DIR / "raw_nagercoil.json",
        DATASET_DIR / "raw_tirunelveli.json",
        DATASET_DIR / "raw_thiruvananthapuram.json",
        DATASET_DIR / "raw_osm_hospitals.json",
    ]
    rows: list[dict[str, Any]] = []
    for fp in raw_files:
        if fp.exists():
            data = json.loads(fp.read_text(encoding="utf-8"))
            rows.extend(data)

    if not rows:
        raise RuntimeError("No raw scraped records found in dataset/. Run scrapers first.")

    df = pd.DataFrame(rows)
    df["hospital_name"] = df["hospital_name"].astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
    df = df[df["hospital_name"].str.len() >= 3].copy()
    df["city"] = df["city"].astype(str).str.strip()
    df["state"] = df["state"].astype(str).str.strip()
    df["hospital_type"] = df["hospital_type"].where(df["hospital_type"].isin(["Government", "Private"]), "Private")
    df["contact_number"] = df["contact_number"].apply(_clean_phone)
    df["pincode"] = [
        _extract_pincode(r.get("address"), r.get("pincode")) for _, r in df.iterrows()
    ]

    # Sort so records with verified coordinates & phone numbers win deduplication
    df["_score"] = df["latitude"].notna().astype(int) * 2 + df["contact_number"].notna().astype(int)
    df["_dedup_key"] = df["hospital_name"].str.lower() + "||" + df["city"].str.lower()
    df = (
        df.sort_values("_score", ascending=False)
        .drop_duplicates(subset=["_dedup_key"])
        .drop(columns=["_dedup_key", "_score"])
        .reset_index(drop=True)
    )

    # Validate coordinates against each city's geographic bounding box
    for idx, r in df.iterrows():
        lat, lng = r.get("latitude"), r.get("longitude")
        if pd.notna(lat) and pd.notna(lng):
            bounds = CITY_BOUNDS.get(r["city"])
            if bounds and not (bounds[0] <= float(lat) <= bounds[1] and bounds[2] <= float(lng) <= bounds[3]):
                df.at[idx, "latitude"] = None
                df.at[idx, "longitude"] = None
                df.at[idx, "verification_status"] = "out_of_bounds_review"
            elif pd.isna(r.get("verification_status")):
                df.at[idx, "verification_status"] = "verified"
                if pd.isna(r.get("coord_source")):
                    df.at[idx, "coord_source"] = "OpenStreetMap Nominatim"
        else:
            df.at[idx, "verification_status"] = "missing_coordinates"

    out_csv = DATASET_DIR / "cleaned_hospitals.csv"
    df.to_csv(out_csv, index=False)
    out_json = DATASET_DIR / "cleaned_hospitals.json"
    df.to_json(out_json, orient="records", indent=2)
    print(f"[Clean] Saved {len(df)} unique hospital records -> {out_csv}")
    return df


if __name__ == "__main__":
    clean_all()
