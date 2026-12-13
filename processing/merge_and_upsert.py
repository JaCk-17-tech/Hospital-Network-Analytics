"""Deduplicate, merge, score, and safely upsert enriched hospital records into MySQL."""

from __future__ import annotations

from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import math
import os
from pathlib import Path
import re
from typing import Any

from dotenv import load_dotenv
import mysql.connector

from processing.enrich_data import enrich_from_website

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"


def get_connection():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "hospital_network"),
    )


def _norm_name(name: str) -> str:
    s = name.lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    repl = {
        "govt": "government",
        "hosp": "hospital",
        "med": "medical",
        "ctr": "centre",
        "center": "centre",
        "w&c": "women children",
        "tvm": "thiruvananthapuram",
        "tvpm": "thiruvananthapuram",
        "ngl": "nagercoil",
    }
    tokens = [repl.get(t, t) for t in s.split() if t not in {"the", "and", "of", "at"}]
    return " ".join(tokens)


def _norm_phone(phone: str | None) -> str:
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    return digits[-10:] if len(digits) >= 8 else ""


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _is_generic_address(addr: str | None, city: str) -> bool:
    if not addr or len(addr.strip()) < 6:
        return True
    low = addr.strip().lower()
    return low in {
        f"{city.lower()}, tamil nadu",
        f"{city.lower()}, kerala",
        city.lower(),
    }


def _find_match(rec: dict[str, Any], existing_rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    n_name = _norm_name(rec["hospital_name"])
    n_phone = _norm_phone(rec.get("contact_number"))
    lat, lng = rec.get("latitude"), rec.get("longitude")

    best_row = None
    best_score = 0.0

    for row in existing_rows:
        r_name = _norm_name(row["hospital_name"])
        if n_name == r_name:
            return row

        r_phone = _norm_phone(row.get("contact_number"))
        if n_phone and r_phone and n_phone == r_phone:
            return row

        sim = SequenceMatcher(None, n_name, r_name).ratio()
        if sim >= 0.88 and sim > best_score:
            best_score = sim
            best_row = row
        elif lat is not None and lng is not None and row.get("latitude") is not None and row.get("longitude") is not None:
            dist = _haversine_m(float(lat), float(lng), float(row["latitude"]), float(row["longitude"]))
            if dist <= 120 and sim >= 0.65 and sim > best_score:
                best_score = sim
                best_row = row

    return best_row


def _upsert_specialties(cur, hospital_id: int, specialties: list[str]) -> None:
    for sp in specialties:
        sp_clean = sp.strip()[:120]
        if not sp_clean:
            continue
        cur.execute("INSERT IGNORE INTO specialties (specialty_name) VALUES (%s)", (sp_clean,))
        cur.execute("SELECT specialty_id FROM specialties WHERE specialty_name = %s", (sp_clean,))
        row = cur.fetchone()
        if row:
            cur.execute(
                "INSERT IGNORE INTO hospital_specialties (hospital_id, specialty_id) VALUES (%s, %s)",
                (hospital_id, row[0]),
            )


def _upsert_facilities(cur, hospital_id: int, facilities: list[str]) -> None:
    for fac in facilities:
        fac_clean = fac.strip()[:120]
        if not fac_clean:
            continue
        cur.execute("INSERT IGNORE INTO facilities (facility_name) VALUES (%s)", (fac_clean,))
        cur.execute("SELECT facility_id FROM facilities WHERE facility_name = %s", (fac_clean,))
        row = cur.fetchone()
        if row:
            cur.execute(
                "INSERT IGNORE INTO hospital_facilities (hospital_id, facility_id) VALUES (%s, %s)",
                (hospital_id, row[0]),
            )


def _recompute_quality_scores(cur) -> None:
    cur.execute(
        """
        SELECT h.hospital_id, h.hospital_name, c.city_name, h.address, h.pincode,
               h.contact_number, h.email, h.website, h.latitude, h.longitude,
               h.emergency_available, h.icu_available, h.pharmacy_available, h.lab_available,
               (SELECT COUNT(*) FROM hospital_specialties hs WHERE hs.hospital_id = h.hospital_id) AS spec_cnt,
               (SELECT COUNT(*) FROM hospital_sources src WHERE src.hospital_id = h.hospital_id) AS src_cnt
        FROM hospitals h
        JOIN cities c ON h.city_id = c.city_id
        """
    )
    rows = cur.fetchall()
    for r in rows:
        (
            hid, name, city_name, addr, pin, phone, email, website,
            lat, lng, emerg, icu, pharm, lab, spec_cnt, src_cnt
        ) = r
        score = 0
        if name and len(name.strip()) >= 3:
            score += 10
        if not _is_generic_address(addr, city_name):
            score += 20
        if pin and str(pin).strip():
            score += 5
        if phone and str(phone).strip():
            score += 20
        if lat is not None and lng is not None:
            score += 20
        if spec_cnt and spec_cnt > 0:
            score += 10
        if (email and str(email).strip()) or (website and str(website).strip()):
            score += 5
        if any(v == 1 for v in (emerg, icu, pharm, lab)):
            score += 5
        if src_cnt and src_cnt >= 2:
            score += 5

        tier = "high" if score >= 75 else ("medium" if score >= 50 else "low")
        cur.execute(
            "UPDATE hospitals SET data_quality_score = %s, completeness_tier = %s WHERE hospital_id = %s",
            (score, tier, hid),
        )


def run() -> None:
    enriched_path = DATASET_DIR / "enriched_directory_records.json"
    records: list[dict[str, Any]] = json.loads(enriched_path.read_text(encoding="utf-8"))

    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT city_id, city_name FROM cities")
    city_map = {r["city_name"]: r["city_id"] for r in cur.fetchall()}

    # Load existing hospitals grouped by city_id
    cur.execute("SELECT * FROM hospitals")
    by_city: dict[int, list[dict[str, Any]]] = {cid: [] for cid in city_map.values()}
    for row in cur.fetchall():
        by_city.setdefault(row["city_id"], []).append(row)

    # 1. Best-effort enrich existing hospitals that have a website URL
    web_enriched = 0
    for cid, rows in by_city.items():
        for row in rows:
            if row.get("website") and not row.get("contact_number"):
                info = enrich_from_website(row["website"])
                if info:
                    updates = []
                    vals = []
                    for col in ("contact_number", "email", "emergency_available", "icu_available", "pharmacy_available", "lab_available"):
                        if info.get(col) and not row.get(col):
                            updates.append(f"{col} = %s")
                            vals.append(info[col])
                            row[col] = info[col]
                    if updates:
                        vals.append(row["hospital_id"])
                        cur.execute(f"UPDATE hospitals SET {', '.join(updates)} WHERE hospital_id = %s", tuple(vals))
                        web_enriched += 1

    # 2. Merge / insert enriched directory records
    merged_count = 0
    inserted_count = 0
    raw_cur = conn.cursor()

    for rec in records:
        cid = city_map.get(rec["city"])
        if not cid:
            continue
        match = _find_match(rec, by_city.get(cid, []))
        now_str = rec.get("scraped_at") or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        if match:
            hid = match["hospital_id"]
            updates = []
            vals = []
            if _is_generic_address(match.get("address"), rec["city"]) and not _is_generic_address(rec.get("address"), rec["city"]):
                updates.append("address = %s")
                vals.append(rec["address"])
                match["address"] = rec["address"]
            for col in ("pincode", "contact_number", "email", "website", "doctors_info"):
                if rec.get(col) and not match.get(col):
                    updates.append(f"{col} = %s")
                    vals.append(rec[col])
                    match[col] = rec[col]
            if rec.get("latitude") is not None and rec.get("longitude") is not None and (match.get("latitude") is None or match.get("longitude") is None):
                updates.extend(["latitude = %s", "longitude = %s", "coord_source = %s"])
                vals.extend([rec["latitude"], rec["longitude"], rec.get("coord_source") or "Directory/Geocoded"])
                match["latitude"], match["longitude"] = rec["latitude"], rec["longitude"]
            for flag in ("emergency_available", "icu_available", "pharmacy_available", "lab_available"):
                if rec.get(flag) in (1, True) and not match.get(flag):
                    updates.append(f"{flag} = %s")
                    vals.append(1)
                    match[flag] = 1
            if updates:
                vals.append(hid)
                raw_cur.execute(f"UPDATE hospitals SET {', '.join(updates)} WHERE hospital_id = %s", tuple(vals))
                merged_count += 1
        else:
            raw_cur.execute(
                """
                INSERT INTO hospitals (
                    hospital_name, city_id, hospital_type, address, pincode,
                    contact_number, email, website, latitude, longitude, coord_source,
                    emergency_available, icu_available, pharmacy_available, lab_available,
                    doctors_info, source_url, scraped_at, verification_status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    rec["hospital_name"][:250],
                    cid,
                    rec.get("hospital_type") or "Private",
                    rec.get("address") or f"{rec['city']}, {rec['state']}",
                    rec.get("pincode"),
                    rec.get("contact_number")[:100] if rec.get("contact_number") else None,
                    rec.get("email")[:150] if rec.get("email") else None,
                    rec.get("website")[:255] if rec.get("website") else None,
                    rec.get("latitude"),
                    rec.get("longitude"),
                    rec.get("coord_source"),
                    1 if rec.get("emergency_available") else None,
                    1 if rec.get("icu_available") else None,
                    1 if rec.get("pharmacy_available") else None,
                    1 if rec.get("lab_available") else None,
                    rec.get("doctors_info"),
                    rec.get("source_url"),
                    now_str,
                    "verified_directory",
                ),
            )
            hid = raw_cur.lastrowid
            inserted_count += 1
            by_city[cid].append({
                "hospital_id": hid,
                "hospital_name": rec["hospital_name"],
                "city_id": cid,
                "address": rec.get("address"),
                "pincode": rec.get("pincode"),
                "contact_number": rec.get("contact_number"),
                "email": rec.get("email"),
                "website": rec.get("website"),
                "latitude": rec.get("latitude"),
                "longitude": rec.get("longitude"),
            })

        # Provenance & relations
        if rec.get("source_url"):
            raw_cur.execute(
                """
                INSERT IGNORE INTO hospital_sources (hospital_id, source_name, source_url, source_type, scraped_at)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    hid,
                    rec.get("source_name") or "Approved Directory",
                    rec["source_url"],
                    rec.get("source_type") or "directory",
                    now_str,
                ),
            )
        _upsert_specialties(raw_cur, hid, rec.get("specialties") or [])
        _upsert_facilities(raw_cur, hid, rec.get("facilities") or [])

    _recompute_quality_scores(raw_cur)
    conn.commit()
    raw_cur.close()
    cur.close()
    conn.close()
    print(f"Upsert complete -> website_enriched={web_enriched}, merged_existing={merged_count}, inserted_new={inserted_count}")


if __name__ == "__main__":
    run()
