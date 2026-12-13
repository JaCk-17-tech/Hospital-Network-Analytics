"""MySQL connection helper and schema initializer for hospital_network."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv
import mysql.connector

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def get_connection():
    """Return an active MySQL connection to the hospital_network database."""
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "hospital_network"),
    )


def init_schema() -> None:
    """Execute schema.sql statements safely without overwriting existing tables."""
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    sql_text = schema_path.read_text(encoding="utf-8")
    conn = get_connection()
    try:
        cur = conn.cursor()
        for stmt in [s.strip() for s in sql_text.split(";") if s.strip()]:
            cur.execute(stmt)
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_schema()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SHOW TABLES")
    print("Tables in hospital_network:", [r[0] for r in cur.fetchall()])
    conn.close()
