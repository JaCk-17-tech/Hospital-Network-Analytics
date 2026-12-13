"""Stage and preview the alternative authorized hospital collection pipeline without modifying MySQL."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from typing import Any

import pymupdf

from processing.enrich_data import _belongs_to_target_city, _geocode_nominatim, _in_bbox

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"
DHS_PDF_PATH = DATASET_DIR / "kerala_dhs_2024_25.pdf"
DHS_PDF_URL = "https://dhs.kerala.gov.in/wp-content/uploads/2025/04/List-of-Modern-Medicine-Institutions-2024-25.pdf"


def extract_all_kerala_dhs_tvm(geocode_limit: int = 25) -> list[dict[str, Any]]:
    """Extract all 190 TVM institutions from the official Kerala DHS 2024-25 PDF."""
    if not DHS_PDF_PATH.exists():
        return []
    doc = pymupdf.open(DHS_PDF_PATH)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    geocoded = 0
    attempts = 0

    for page in doc:
        if "TVM" not in page.get_text("text"):
            continue
        for tab in page.find_tables().tables:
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

                key = f"{name.lower()}|{addr.lower()[:30]}"
                if key in seen or len(name) < 3:
                    continue
                seen.add(key)

                lat, lng, coord_src, conf = None, None, None, "missing"
                try:
                    p_lat, p_lng = float(row[14]), float(row[15])
                    if 8.1 <= p_lat <= 8.95 and 76.6 <= p_lng <= 77.35:
                        lat, lng = p_lat, p_lng
                        coord_src = "Kerala DHS 2024-25 PDF"
                        conf = "verified_official"
                except (ValueError, IndexError):
                    pass

                # Nominatim lookup for Thiruvananthapuram Corporation / major hospitals missing PDF coords
                if lat is None and attempts < geocode_limit and "thiruvananthapuram" in (local_body + " " + addr).lower():
                    attempts += 1
                    g_lat, g_lng = _geocode_nominatim(f"{name}, Thiruvananthapuram, Kerala, India", "Thiruvananthapuram")
                    if g_lat is not None and g_lng is not None:
                        lat, lng = g_lat, g_lng
                        coord_src = "Nominatim (BBox Verified)"
                        conf = "geocoded_bbox_verified"
                        geocoded += 1
                    time.sleep(1.05)

                pin_m = re.search(r"\b(695\d{3})\b", addr)
                pincode = pin_m.group(1) if pin_m else None
                is_major = any(k in category.upper() for k in ["GH", "DH", "W&C", "W & C", "TH", "SPECIAL", "MENTAL"])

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
                    "coord_source": coord_src,
                    "coord_confidence": conf,
                    "specialties": ["General Medicine"],
                    "facilities": ["Emergency"] if is_major else [],
                    "rating": None,
                    "review_count": None,
                    "source_name": "Kerala DHS 2024-25 PDF",
                    "source_url": DHS_PDF_URL,
                    "verified_at": now_str,
                })
    print(f"Kerala DHS TVM extracted: {len(records)} (Nominatim geocoded: {geocoded}/{attempts})")
    return records


def run() -> None:
    staged_sources: dict[str, list[dict[str, Any]]] = {}

    # 1. Kerala DHS (fresh full extraction)
    staged_sources["Kerala DHS 2024-25 PDF"] = extract_all_kerala_dhs_tvm(geocode_limit=25)

    # 2. TN-NHIS (already collected from tn-nhis.net)
    tn_nhis_rows: list[dict[str, Any]] = []
    for fn in ["raw_tn_nhis_nagercoil.json", "raw_tn_nhis_tirunelveli.json", "raw_tn_nhis_thiruvananthapuram.json"]:
        p = DATASET_DIR / fn
        if p.exists():
            tn_nhis_rows.extend([r for r in json.loads(p.read_text(encoding="utf-8")) if _belongs_to_target_city(r)])
    staged_sources["TN-NHIS Network Hospitals"] = tn_nhis_rows

    # 3. NIC District Directories
    nic_rows: list[dict[str, Any]] = []
    for fn in ["raw_nagercoil.json", "raw_tirunelveli.json", "raw_thiruvananthapuram.json"]:
        p = DATASET_DIR / fn
        if p.exists():
            for r in json.loads(p.read_text(encoding="utf-8")):
                if "dhs.kerala.gov.in" in str(r.get("source_url") or ""):
                    continue
                if _belongs_to_target_city(r):
                    nic_rows.append(r)
    staged_sources["District NIC Directories"] = nic_rows

    # 4. OpenStreetMap
    osm_path = DATASET_DIR / "raw_osm_hospitals.json"
    if osm_path.exists():
        staged_sources["OpenStreetMap"] = json.loads(osm_path.read_text(encoding="utf-8"))

    # Print source-wise coverage summary
    print("\n=== SOURCE-WISE COVERAGE ===")
    for src_name, rows in staged_sources.items():
        has_addr = sum(1 for r in rows if r.get("address") and len(str(r["address"]).strip()) > 8)
        has_phone = sum(1 for r in rows if r.get("contact_number"))
        has_coords = sum(1 for r in rows if r.get("latitude") is not None and r.get("longitude") is not None)
        has_specs = sum(1 for r in rows if r.get("specialties"))
        by_city = {}
        for r in rows:
            by_city[r.get("city", "?")] = by_city.get(r.get("city", "?"), 0) + 1
        print(f"{src_name}: total={len(rows)}, addr={has_addr}, phone={has_phone}, coords={has_coords}, specs={has_specs}, cities={by_city}")

    # Save staged preview file (no MySQL changes)
    out = DATASET_DIR / "staged_alternative_collection.json"
    out.write_text(json.dumps(staged_sources, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved staged preview -> {out}")


if __name__ == "__main__":
    run()
