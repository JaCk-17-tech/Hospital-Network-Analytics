"""Read-only validation and dry-run audit before merging staged_alternative_collection.json into MySQL."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Any

from dotenv import load_dotenv
import mysql.connector

from processing.enrich_data import CITY_BBOX, _in_bbox
from processing.merge_and_upsert import _find_match, _is_generic_address, _norm_name

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"

VET_KEYWORDS = ("veterinary", "pets clinic", "pet clinic", "animal hospital", "vet clinic")


def get_connection():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "hospital_network"),
    )


def _is_veterinary(name: str) -> bool:
    low = (name or "").lower()
    return any(k in low for k in VET_KEYWORDS)


def run_dry_run() -> None:
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    # 1. Create fresh backup on disk
    backup: dict[str, Any] = {}
    for t in [
        "cities", "hospitals", "specialties", "hospital_specialties",
        "facilities", "hospital_facilities", "hospital_sources",
        "hospital_ratings", "data_source_registry",
    ]:
        cur.execute(f"SELECT * FROM {t}")
        backup[t] = cur.fetchall()
    backup_path = DATASET_DIR / "backup_hospitals_pre_upsert.json"
    backup_path.write_text(json.dumps(backup, indent=2, default=str), encoding="utf-8")
    print(f"BACKUP_CREATED: {backup_path.name} ({ {k: len(v) for k, v in backup.items()} })")

    cur.execute("SELECT city_id, city_name FROM cities")
    city_map = {r["city_name"]: r["city_id"] for r in cur.fetchall()}
    id_to_city = {v: k for k, v in city_map.items()}

    existing_by_city: dict[int, list[dict[str, Any]]] = {cid: [] for cid in city_map.values()}
    existing_out_of_bbox = []
    existing_vets = []
    for row in backup["hospitals"]:
        cid = row["city_id"]
        cname = id_to_city.get(cid, "")
        existing_by_city.setdefault(cid, []).append(row)
        if row.get("latitude") is not None and row.get("longitude") is not None:
            lat, lng = float(row["latitude"]), float(row["longitude"])
            if not _in_bbox(cname, lat, lng):
                existing_out_of_bbox.append((row["hospital_id"], row["hospital_name"], cname, lat, lng))
        if _is_veterinary(row["hospital_name"]):
            existing_vets.append((row["hospital_id"], row["hospital_name"], cname))

    print(f"\nEXISTING_DB_OUT_OF_BBOX ({len(existing_out_of_bbox)}):")
    for x in existing_out_of_bbox[:15]:
        print(" ", x)
    print(f"EXISTING_DB_VETERINARY ({len(existing_vets)}):", existing_vets)

    # 2. Inspect staged_alternative_collection.json
    staged: dict[str, list[dict[str, Any]]] = json.loads(
        (DATASET_DIR / "staged_alternative_collection.json").read_text(encoding="utf-8")
    )

    staged_out_of_bbox = []
    staged_vets = []
    staged_dups_internal = []
    seen_staged: dict[tuple[str, str], str] = {}

    to_insert = []
    to_update = []
    to_unchanged = []
    kerala_dhs_new = []

    for src_name, rows in staged.items():
        for rec in rows:
            city = rec.get("city", "")
            name = rec.get("hospital_name", "").strip()
            cid = city_map.get(city)
            if not cid or not name:
                continue

            if _is_veterinary(name):
                staged_vets.append((src_name, city, name))
                continue

            lat, lng = rec.get("latitude"), rec.get("longitude")
            if lat is not None and lng is not None:
                if not _in_bbox(city, float(lat), float(lng)):
                    staged_out_of_bbox.append((src_name, city, name, lat, lng))
                    # In dry run, simulate clearing invalid coords
                    rec = dict(rec)
                    rec["latitude"] = None
                    rec["longitude"] = None

            norm_key = (city, _norm_name(name))
            if norm_key in seen_staged:
                staged_dups_internal.append((city, name, seen_staged[norm_key], src_name))
            else:
                seen_staged[norm_key] = src_name

            match = _find_match(rec, existing_by_city.get(cid, []))
            if match:
                changed_fields = []
                if _is_generic_address(match.get("address"), city) and not _is_generic_address(rec.get("address"), city):
                    changed_fields.append("address")
                for col in ("pincode", "contact_number", "email", "website"):
                    if rec.get(col) and not match.get(col):
                        changed_fields.append(col)
                if rec.get("latitude") is not None and rec.get("longitude") is not None and (match.get("latitude") is None or match.get("longitude") is None):
                    changed_fields.append("coordinates")
                if changed_fields:
                    to_update.append((src_name, city, name, match["hospital_id"], changed_fields))
                else:
                    to_unchanged.append((src_name, city, name))
            else:
                to_insert.append((src_name, city, name, rec.get("latitude") is not None, bool(rec.get("contact_number")), rec.get("source_url")))
                if src_name == "Kerala DHS 2024-25 PDF":
                    kerala_dhs_new.append(rec)

    print(f"\nSTAGED_OUT_OF_BBOX ({len(staged_out_of_bbox)}):")
    for x in staged_out_of_bbox[:15]:
        print(" ", x)
    print(f"\nSTAGED_VETERINARY_EXCLUDED ({len(staged_vets)}):", staged_vets)
    print(f"\nSTAGED_INTERNAL_DUPLICATES ({len(staged_dups_internal)}):")
    for d in staged_dups_internal[:10]:
        print(" ", d)

    print("\n=== DRY-RUN SUMMARY ===")
    print(f"Total staged records inspected: {sum(len(v) for v in staged.values())}")
    print(f"Excluded (veterinary only): {len(staged_vets)} staged + {len(existing_vets)} existing")
    print(f"Existing DB records to UPDATE (missing fields only): {len(to_update)}")
    for u in to_update[:10]:
        print("  UPDATE:", u)
    print(f"New records to INSERT: {len(to_insert)}")
    for ins in to_insert[:10]:
        print("  INSERT:", ins[:5])
    print(f"Already matched & complete (unchanged): {len(to_unchanged)}")

    dhs_with_coords = sum(1 for r in kerala_dhs_new if r.get("latitude") is not None and r.get("longitude") is not None)
    dhs_with_phone = sum(1 for r in kerala_dhs_new if r.get("contact_number"))
    dhs_with_src = sum(1 for r in kerala_dhs_new if r.get("source_url"))
    print(f"\nKERALA_DHS_NEW_TVM ({len(kerala_dhs_new)}): valid_names={len(kerala_dhs_new)}, valid_coords={dhs_with_coords}, valid_phone={dhs_with_phone}, valid_source={dhs_with_src}")
    for r in kerala_dhs_new[:5]:
        print("  DHS_SAMPLE:", r["hospital_name"], "| coords:", (r["latitude"], r["longitude"]), "| phone:", r["contact_number"])

    cur.close()
    conn.close()


if __name__ == "__main__":
    run_dry_run()
