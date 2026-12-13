"""Data validation checks for cleaned hospital records."""

from __future__ import annotations

from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN_CSV = BASE_DIR / "dataset" / "cleaned_hospitals.csv"


def validate() -> dict[str, int]:
    df = pd.read_csv(CLEAN_CSV)
    total = int(len(df))
    missing_names = int(df["hospital_name"].isna().sum())
    missing_coords = int(df["latitude"].isna().sum())
    dups = int(df.duplicated(subset=["hospital_name", "city"]).sum())
    by_city = df["city"].value_counts().to_dict()
    report = {
        "total_records": total,
        "missing_names": missing_names,
        "missing_coords": missing_coords,
        "duplicates": dups,
        "by_city": by_city,
    }
    print("[Validate]", report)
    return report


if __name__ == "__main__":
    validate()
