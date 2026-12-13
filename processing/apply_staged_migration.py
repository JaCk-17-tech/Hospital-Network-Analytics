"""Apply approved merge/upsert: backup, archive 5 vet rows, update 10 partial rows, insert 7 urban DHS rows."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
import mysql.connector

from processing.dry_run_migration import VET_KEYWORDS, _is_veterinary
from processing.enrich_data import _in_bbox
from processing.merge_and_upsert import (
    _find_match,
    _is_generic_address,
    _recompute_quality_scores,
    _upsert_facilities,
    _upsert_specialties,
)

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


def run() -> None:
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    # 1. Fresh backup before applying changes
    backup: dict[str, Any] = {}
    for t in [
        "cities", "hospitals", "specialties", "hospital_specialties",
        "facilities", "hospital_facilities", "hospital_sources",
        "hospital_ratings", "data_source_registry",
    ]:
        cur.execute(f"SELECT * FROM {t}")
        backup[t] = cur.fetchall()
    backup_path = DATASET_DIR / "backup_hospitals_pre_apply.json"
    backup_path.write_text(json.dumps(backup, indent=2, default=str), encoding="utf-8")
    print(f"BACKUP_SAVED: {backup_path.name} (hospitals={len(backup['hospitals'])})")

    cur.execute("SELECT city_id, city_name FROM cities")
    city_map = {r["city_name"]: r["city_id"] for r in cur.fetchall()}

    # 2. Archive the 5 veterinary records using is_archived = 1
    vet_ids = [r["hospital_id"] for r in backup["hospitals"] if _is_veterinary(r["hospital_name"])]
    raw_cur = conn.cursor()
    archived_cnt = 0
    if vet_ids:
        placeholders = ",".join(["%s"] * len(vet_ids))
        raw_cur.execute(f"UPDATE hospitals SET is_archived = 1 WHERE hospital_id IN ({placeholders})", tuple(vet_ids))
        archived_cnt = raw_cur.rowcount
    print(f"ARCHIVED_VETERINARY: {archived_cnt} (IDs={vet_ids})")

    existing_by_city: dict[int, list[dict[str, Any]]] = {cid: [] for cid in city_map.values()}
    for row in backup["hospitals"]:
        existing_by_city.setdefault(row["city_id"], []).append(row)

    # 3. Load staged_alternative_collection.json
    staged: dict[str, list[dict[str, Any]]] = json.loads(
        (DATASET_DIR / "staged_alternative_collection.json").read_text(encoding="utf-8")
    )

    updated_cnt = 0
    inserted_ids: list[int] = []
    staged_outer_28: list[dict[str, Any]] = []
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    for src_name, rows in staged.items():
        for rec in rows:
            city = rec.get("city", "")
            name = (rec.get("hospital_name") or "").strip()
            cid = city_map.get(city)
            if not cid or not name or _is_veterinary(name):
                continue

            rec_clean = dict(rec)
            lat, lng = rec_clean.get("latitude"), rec_clean.get("longitude")
            if lat is not None and lng is not None:
                if not _in_bbox(city, float(lat), float(lng)):
                    rec_clean["latitude"] = None
                    rec_clean["longitude"] = None
                    rec_clean["coord_source"] = None
                    rec_clean["coord_confidence"] = "out_of_urban_bbox"

            match = _find_match(rec_clean, existing_by_city.get(cid, []))
            if match:
                hid = match["hospital_id"]
                updates = []
                vals: list[Any] = []
                if _is_generic_address(match.get("address"), city) and not _is_generic_address(rec_clean.get("address"), city):
                    updates.append("address = %s")
                    vals.append(rec_clean["address"])
                    match["address"] = rec_clean["address"]
                for col in ("pincode", "contact_number", "email", "website"):
                    if rec_clean.get(col) and not match.get(col):
                        updates.append(f"{col} = %s")
                        vals.append(rec_clean[col])
                        match[col] = rec_clean[col]
                if rec_clean.get("latitude") is not None and rec_clean.get("longitude") is not None and (match.get("latitude") is None or match.get("longitude") is None):
                    updates.extend(["latitude = %s", "longitude = %s", "coord_source = %s", "coord_confidence = %s"])
                    vals.extend([
                        rec_clean["latitude"],
                        rec_clean["longitude"],
                        rec_clean.get("coord_source") or src_name,
                        rec_clean.get("coord_confidence") or "verified",
                    ])
                    match["latitude"], match["longitude"] = rec_clean["latitude"], rec_clean["longitude"]
                if updates:
                    vals.append(hid)
                    raw_cur.execute(f"UPDATE hospitals SET {', '.join(updates)} WHERE hospital_id = %s", tuple(vals))
                    updated_cnt += 1
                    if rec_clean.get("source_url"):
                        raw_cur.execute(
                            "INSERT IGNORE INTO hospital_sources (hospital_id, source_name, source_url, source_type, scraped_at) VALUES (%s, %s, %s, %s, %s)",
                            (hid, src_name, rec_clean["source_url"], "government_directory_pdf", rec_clean.get("verified_at") or now_str),
                        )
            elif src_name == "Kerala DHS 2024-25 PDF":
                # Only insert the verified urban-coordinate Kerala DHS records; stage the remaining 28
                if rec_clean.get("latitude") is not None and rec_clean.get("longitude") is not None:
                    raw_cur.execute(
                        """
                        INSERT INTO hospitals (
                            hospital_name, city_id, hospital_type, address, pincode,
                            contact_number, email, website, latitude, longitude,
                            coord_source, coord_confidence, source_url, scraped_at,
                            verification_status
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            name[:250],
                            cid,
                            "Government",
                            rec_clean.get("address") or f"{city}, Kerala",
                            rec_clean.get("pincode"),
                            rec_clean.get("contact_number")[:100] if rec_clean.get("contact_number") else None,
                            rec_clean.get("email")[:150] if rec_clean.get("email") else None,
                            None,
                            rec_clean["latitude"],
                            rec_clean["longitude"],
                            rec_clean.get("coord_source") or "Kerala DHS 2024-25 PDF",
                            rec_clean.get("coord_confidence") or "verified_official",
                            rec_clean.get("source_url"),
                            rec_clean.get("verified_at") or now_str,
                            "verified_directory",
                        ),
                    )
                    new_hid = raw_cur.lastrowid
                    inserted_ids.append(new_hid)
                    existing_by_city[cid].append({
                        "hospital_id": new_hid,
                        "hospital_name": name,
                        "city_id": cid,
                        "address": rec_clean.get("address"),
                        "pincode": rec_clean.get("pincode"),
                        "contact_number": rec_clean.get("contact_number"),
                        "email": rec_clean.get("email"),
                        "latitude": rec_clean["latitude"],
                        "longitude": rec_clean["longitude"],
                    })
                    raw_cur.execute(
                        "INSERT IGNORE INTO hospital_sources (hospital_id, source_name, source_url, source_type, scraped_at) VALUES (%s, %s, %s, %s, %s)",
                        (new_hid, src_name, rec_clean["source_url"], "government_directory_pdf", rec_clean.get("verified_at") or now_str),
                    )
                    _upsert_specialties(raw_cur, new_hid, rec_clean.get("specialties") or ["General Medicine"])
                    _upsert_facilities(raw_cur, new_hid, rec_clean.get("facilities") or [])
                else:
                    staged_outer_28.append(rec)

    (DATASET_DIR / "staged_outer_kerala_dhs_28.json").write_text(
        json.dumps(staged_outer_28, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    _recompute_quality_scores(raw_cur)
    conn.commit()

    # Final verification queries
    cur.execute("SELECT COUNT(*) AS total, SUM(is_archived=1) AS archived, SUM(is_archived=0) AS active_non_archived FROM hospitals")
    totals = cur.fetchone()
    if inserted_ids:
        ph = ",".join(["%s"] * len(inserted_ids))
        cur.execute(f"SELECT hospital_id, hospital_name, latitude, longitude FROM hospitals WHERE hospital_id IN ({ph})", tuple(inserted_ids))
        ins_rows = cur.fetchall()
    else:
        ins_rows = []

    print(f"UPDATED_PARTIAL: {updated_cnt}")
    print(f"INSERTED_URBAN_DHS: {len(inserted_ids)}")
    print(f"STAGED_OUTER_DHS_KEPT: {len(staged_outer_28)}")
    print(f"FINAL_MYSQL_COUNTS: {totals}")
    print("INSERTED_COORDS_CHECK:")
    for ir in ins_rows:
        print(" ", ir)

    raw_cur.close()
    cur.close()
    conn.close()


if __name__ == "__main__":
    run()
