"""Idempotent schema migration for data provenance, ratings, and quality scoring."""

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


def run_migration() -> None:
    conn = get_connection()
    cur = conn.cursor()

    # 1. Add quality columns to hospitals if missing
    cur.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hospitals'
        """
    )
    existing_cols = {r[0] for r in cur.fetchall()}

    if "data_quality_score" not in existing_cols:
        cur.execute(
            "ALTER TABLE hospitals ADD COLUMN data_quality_score TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER verification_status"
        )
    if "completeness_tier" not in existing_cols:
        cur.execute(
            "ALTER TABLE hospitals ADD COLUMN completeness_tier VARCHAR(20) NOT NULL DEFAULT 'low' AFTER data_quality_score"
        )

    # 2. Create hospital_sources table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS hospital_sources (
            id INT AUTO_INCREMENT PRIMARY KEY,
            hospital_id INT NOT NULL,
            source_name VARCHAR(120) NOT NULL,
            source_url VARCHAR(500) NOT NULL,
            source_type VARCHAR(60) NOT NULL DEFAULT 'directory',
            scraped_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_hosp_source (hospital_id, source_url(255)),
            CONSTRAINT fk_hs_src_hospital FOREIGN KEY (hospital_id)
                REFERENCES hospitals(hospital_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )

    # 3. Create hospital_ratings table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS hospital_ratings (
            id INT AUTO_INCREMENT PRIMARY KEY,
            hospital_id INT NOT NULL,
            rating DECIMAL(3,2) NULL,
            review_count INT NULL,
            rating_source VARCHAR(120) NOT NULL,
            collected_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_hosp_rating (hospital_id, rating_source),
            CONSTRAINT fk_hr_hospital FOREIGN KEY (hospital_id)
                REFERENCES hospitals(hospital_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )

    # 4. Seed hospital_sources from existing hospitals.source_url
    cur.execute(
        """
        INSERT IGNORE INTO hospital_sources (hospital_id, source_name, source_url, source_type, scraped_at)
        SELECT
            hospital_id,
            CASE
                WHEN source_url LIKE '%openstreetmap%' THEN 'OpenStreetMap'
                WHEN source_url LIKE '%kanniyakumari.nic.in%' THEN 'Kanniyakumari District Directory'
                WHEN source_url LIKE '%tirunelveli.nic.in%' THEN 'Tirunelveli District Directory'
                WHEN source_url LIKE '%trivandrum.nic.in%' THEN 'Thiruvananthapuram District Directory'
                ELSE 'Official/Directory'
            END,
            source_url,
            CASE
                WHEN source_url LIKE '%openstreetmap%' THEN 'osm'
                ELSE 'government_directory'
            END,
            COALESCE(scraped_at, NOW())
        FROM hospitals
        WHERE source_url IS NOT NULL AND TRIM(source_url) <> ''
        """
    )

    conn.commit()
    cur.execute("SHOW TABLES")
    tables = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT COUNT(*) FROM hospital_sources")
    src_count = cur.fetchone()[0]
    cur.close()
    conn.close()
    print(f"Migration complete. Tables: {tables} | Seeded hospital_sources: {src_count}")


if __name__ == "__main__":
    run_migration()
