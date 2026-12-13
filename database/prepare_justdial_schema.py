"""Non-destructive schema preparation for Justdial ratings, review counts, listing URLs, and coordinates."""

from __future__ import annotations

import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()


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
    cur = conn.cursor()

    # 1. Inspect existing columns on hospitals
    cur.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hospitals'
        """
    )
    h_cols = {r[0] for r in cur.fetchall()}

    if "locality" not in h_cols:
        cur.execute("ALTER TABLE hospitals ADD COLUMN locality VARCHAR(150) NULL AFTER address")
    if "listing_url" not in h_cols:
        cur.execute("ALTER TABLE hospitals ADD COLUMN listing_url VARCHAR(500) NULL AFTER source_url")
    if "coord_confidence" not in h_cols:
        cur.execute("ALTER TABLE hospitals ADD COLUMN coord_confidence VARCHAR(30) NULL AFTER coord_source")
    if "is_archived" not in h_cols:
        cur.execute("ALTER TABLE hospitals ADD COLUMN is_archived TINYINT(1) NOT NULL DEFAULT 0 AFTER completeness_tier")

    # 2. Ensure hospital_ratings supports listing_url
    cur.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hospital_ratings'
        """
    )
    hr_cols = {r[0] for r in cur.fetchall()}
    if "listing_url" not in hr_cols:
        cur.execute("ALTER TABLE hospital_ratings ADD COLUMN listing_url VARCHAR(500) NULL AFTER rating_source")

    # 3. Create data_source_registry to track intended primary Justdial sources & authorization status
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS data_source_registry (
            source_id INT AUTO_INCREMENT PRIMARY KEY,
            source_name VARCHAR(120) NOT NULL,
            city_name VARCHAR(80) NOT NULL,
            directory_url VARCHAR(500) NOT NULL,
            is_primary TINYINT(1) NOT NULL DEFAULT 0,
            authorization_status VARCHAR(50) NOT NULL DEFAULT 'pending_authorization',
            access_method VARCHAR(80) NOT NULL DEFAULT 'awaiting_written_permission_or_feed',
            notes TEXT NULL,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_source_city_url (city_name, directory_url(255))
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )

    intended_sources = [
        (
            "Justdial",
            "Nagercoil",
            "https://www.justdial.com/Nagercoil/Hospitals/nct-10253670",
            1,
            "pending_authorization",
            "awaiting_written_permission_or_feed",
            "Intended primary source; automated scraping paused pending authorization.",
        ),
        (
            "Justdial",
            "Tirunelveli",
            "https://www.justdial.com/Tirunelveli/Hospitals/nct-10253670",
            1,
            "pending_authorization",
            "awaiting_written_permission_or_feed",
            "Intended primary source; automated scraping paused pending authorization.",
        ),
        (
            "Justdial",
            "Thiruvananthapuram",
            "https://www.justdial.com/Thiruvananthapuram/Hospitals/nct-10253670",
            1,
            "pending_authorization",
            "awaiting_written_permission_or_feed",
            "Intended primary source; automated scraping paused pending authorization.",
        ),
    ]
    cur.executemany(
        """
        INSERT IGNORE INTO data_source_registry (
            source_name, city_name, directory_url, is_primary,
            authorization_status, access_method, notes
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        intended_sources,
    )

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM hospitals")
    hosp_count = cur.fetchone()[0]
    cur.execute("SELECT city_name, directory_url, authorization_status FROM data_source_registry ORDER BY source_id")
    reg_rows = cur.fetchall()
    cur.close()
    conn.close()
    print(f"Schema prepared. Existing hospitals preserved: {hosp_count}")
    for r in reg_rows:
        print("  REGISTRY:", r)


if __name__ == "__main__":
    run()
