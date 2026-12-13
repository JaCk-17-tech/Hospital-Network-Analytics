"""Normalized MySQL read/write queries for hospital_network."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pandas as pd

from database.db_connection import get_connection, init_schema

BASE_DIR = Path(__file__).resolve().parent.parent


def _parse_list_col(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if not val or pd.isna(val):
        return []
    s = str(val).strip()
    if s.startswith("["):
        try:
            parsed = ast.literal_eval(s)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass
    return [x.strip() for x in s.split(",") if x.strip()]


def upsert_hospitals_from_csv(csv_path: Path | None = None) -> int:
    """Load cleaned_hospitals.csv into MySQL without creating duplicates."""
    init_schema()
    path = csv_path or (BASE_DIR / "dataset" / "cleaned_hospitals.csv")
    df = pd.read_csv(path)

    conn = get_connection()
    inserted = 0
    try:
        cur = conn.cursor()
        cur.execute("SELECT city_name, city_id FROM cities")
        city_map = {name: cid for name, cid in cur.fetchall()}

        for _, r in df.iterrows():
            city_name = str(r["city"]).strip()
            city_id = city_map.get(city_name)
            if not city_id:
                cur.execute(
                    "INSERT INTO cities (city_name, state) VALUES (%s, %s)",
                    (city_name, str(r["state"]).strip()),
                )
                city_id = cur.lastrowid
                city_map[city_name] = city_id

            def _none(v):
                return None if pd.isna(v) else v

            cur.execute(
                """
                INSERT INTO hospitals (
                    hospital_name, city_id, hospital_type, address, pincode, contact_number,
                    email, website, latitude, longitude, coord_source, rating, review_count,
                    emergency_available, icu_available, pharmacy_available, lab_available,
                    doctors_info, source_url, scraped_at, verification_status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    hospital_type = VALUES(hospital_type),
                    address = COALESCE(VALUES(address), address),
                    pincode = COALESCE(VALUES(pincode), pincode),
                    contact_number = COALESCE(VALUES(contact_number), contact_number),
                    email = COALESCE(VALUES(email), email),
                    website = COALESCE(VALUES(website), website),
                    latitude = COALESCE(VALUES(latitude), latitude),
                    longitude = COALESCE(VALUES(longitude), longitude),
                    coord_source = COALESCE(VALUES(coord_source), coord_source),
                    source_url = VALUES(source_url),
                    scraped_at = VALUES(scraped_at),
                    verification_status = COALESCE(VALUES(verification_status), verification_status)
                """,
                (
                    str(r["hospital_name"]).strip(),
                    city_id,
                    str(r["hospital_type"]),
                    _none(r.get("address")),
                    _none(r.get("pincode")),
                    _none(r.get("contact_number")),
                    _none(r.get("email")),
                    _none(r.get("website")),
                    _none(r.get("latitude")),
                    _none(r.get("longitude")),
                    _none(r.get("coord_source")),
                    _none(r.get("rating")),
                    _none(r.get("review_count")),
                    _none(r.get("emergency_available")),
                    _none(r.get("icu_available")),
                    _none(r.get("pharmacy_available")),
                    _none(r.get("lab_available")),
                    _none(r.get("doctors_info")),
                    _none(r.get("source_url")),
                    _none(r.get("scraped_at")),
                    _none(r.get("verification_status")),
                ),
            )
            cur.execute(
                "SELECT hospital_id FROM hospitals WHERE hospital_name = %s AND city_id = %s",
                (str(r["hospital_name"]).strip(), city_id),
            )
            hosp_id = cur.fetchone()[0]

            for sp in _parse_list_col(r.get("specialties")):
                cur.execute("INSERT IGNORE INTO specialties (specialty_name) VALUES (%s)", (sp,))
                cur.execute("SELECT specialty_id FROM specialties WHERE specialty_name = %s", (sp,))
                sp_id = cur.fetchone()[0]
                cur.execute(
                    "INSERT IGNORE INTO hospital_specialties (hospital_id, specialty_id) VALUES (%s, %s)",
                    (hosp_id, sp_id),
                )

            for fac in _parse_list_col(r.get("facilities")):
                cur.execute("INSERT IGNORE INTO facilities (facility_name) VALUES (%s)", (fac,))
                cur.execute("SELECT facility_id FROM facilities WHERE facility_name = %s", (fac,))
                fac_id = cur.fetchone()[0]
                cur.execute(
                    "INSERT IGNORE INTO hospital_facilities (hospital_id, facility_id) VALUES (%s, %s)",
                    (hosp_id, fac_id),
                )
            inserted += 1

        conn.commit()
    finally:
        conn.close()
    print(f"[MySQL] Upserted {inserted} hospital records into hospital_network.")
    return inserted


def fetch_hospitals(
    city: str | None = None,
    hospital_type: str | None = None,
    specialty: str | None = None,
    min_rating: float | None = None,
    emergency_only: bool = False,
    search: str | None = None,
    valid_coords_only: bool = False,
) -> pd.DataFrame:
    """Query hospitals with joined city, specialties, and facilities from MySQL."""
    conn = get_connection()
    try:
        sql = """
            SELECT
                h.hospital_id,
                h.hospital_name,
                c.city_name AS city,
                c.state,
                h.hospital_type,
                h.address,
                h.pincode,
                h.contact_number,
                h.email,
                h.website,
                h.latitude,
                h.longitude,
                h.coord_source,
                h.rating,
                h.review_count,
                h.emergency_available,
                h.icu_available,
                h.pharmacy_available,
                h.lab_available,
                h.source_url,
                h.scraped_at,
                h.verification_status,
                h.data_quality_score,
                h.completeness_tier,
                GROUP_CONCAT(DISTINCT s.specialty_name ORDER BY s.specialty_name SEPARATOR ', ') AS specialties,
                GROUP_CONCAT(DISTINCT f.facility_name ORDER BY f.facility_name SEPARATOR ', ') AS facilities
            FROM hospitals h
            JOIN cities c ON h.city_id = c.city_id
            LEFT JOIN hospital_specialties hs ON h.hospital_id = hs.hospital_id
            LEFT JOIN specialties s ON hs.specialty_id = s.specialty_id
            LEFT JOIN hospital_facilities hf ON h.hospital_id = hf.hospital_id
            LEFT JOIN facilities f ON hf.facility_id = f.facility_id
            WHERE COALESCE(h.is_archived, 0) = 0
        """
        params: list[Any] = []
        if city and city != "All Cities":
            sql += " AND c.city_name = %s"
            params.append(city)
        if hospital_type and hospital_type != "All Types":
            sql += " AND h.hospital_type = %s"
            params.append(hospital_type)
        if min_rating and min_rating > 0:
            sql += " AND h.rating >= %s"
            params.append(min_rating)
        if emergency_only:
            sql += " AND h.emergency_available = 1"
        if valid_coords_only:
            sql += (
                " AND h.latitude IS NOT NULL AND h.longitude IS NOT NULL"
                " AND h.latitude BETWEEN -90 AND 90 AND h.longitude BETWEEN -180 AND 180"
                " AND NOT (h.latitude = 0 AND h.longitude = 0)"
            )
        if search and search.strip():
            sql += " AND (h.hospital_name LIKE %s OR h.address LIKE %s)"
            like_q = f"%{search.strip()}%"
            params.extend([like_q, like_q])

        sql += " GROUP BY h.hospital_id ORDER BY c.city_name, h.data_quality_score DESC, h.hospital_name"
        cur = conn.cursor()
        cur.execute(sql, tuple(params))
        rows = cur.fetchall()
        cols = [desc[0] for desc in cur.description]
        df = pd.DataFrame(rows, columns=cols)
    finally:
        conn.close()

    if specialty and specialty != "All Specialities" and len(df) > 0:
        df = df[df["specialties"].fillna("").str.contains(specialty, case=False, na=False)].copy()
    return df


def filter_valid_coordinates(df: pd.DataFrame) -> pd.DataFrame:
    """Return only rows with valid non-zero latitude and longitude coordinates."""
    if len(df) == 0:
        return df.copy()
    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lng = pd.to_numeric(df["longitude"], errors="coerce")
    mask = (
        lat.notna()
        & lng.notna()
        & lat.between(-90.0, 90.0)
        & lng.between(-180.0, 180.0)
        & ~((lat == 0.0) & (lng == 0.0))
    )
    out = df[mask].copy()
    out["latitude"] = lat[mask].astype(float)
    out["longitude"] = lng[mask].astype(float)
    return out


def search_hospital_suggestions(df: pd.DataFrame, query: str, limit: int = 8) -> pd.DataFrame:
    """Rank dynamic autocomplete suggestions across name, locality, city, specialty, and type."""
    q = (query or "").strip().lower()
    if len(q) < 2 or len(df) == 0:
        return df.iloc[0:0].copy()

    scores: list[float] = []
    for _, r in df.iterrows():
        name = str(r.get("hospital_name") or "").lower()
        addr = str(r.get("address") or "").lower()
        city = str(r.get("city") or "").lower()
        spec = str(r.get("specialties") or "").lower()
        htype = str(r.get("hospital_type") or "").lower()

        score = 0.0
        if name.startswith(q):
            score = 4.0
        elif f" {q}" in name:
            score = 3.2
        elif q in name:
            score = 2.5
        elif q in spec:
            score = 2.0
        elif q in city:
            score = 1.6
        elif q in addr:
            score = 1.3
        elif q in htype:
            score = 1.0
        scores.append(score)

    work = df.copy()
    work["_match_score"] = scores
    matched = work[work["_match_score"] > 0].copy()
    if len(matched) == 0:
        return matched
    matched["_rating_sort"] = pd.to_numeric(matched["rating"], errors="coerce").fillna(-1.0)
    matched = matched.sort_values(
        by=["_match_score", "_rating_sort", "hospital_name"],
        ascending=[False, False, True],
    )
    return matched.head(limit).drop(columns=["_match_score", "_rating_sort"])


if __name__ == "__main__":
    upsert_hospitals_from_csv()
