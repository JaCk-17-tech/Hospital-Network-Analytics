"""Selenium scraper for Nagercoil (Kanyakumari District, Tamil Nadu)."""

from __future__ import annotations

from scraping.scraper_utils import save_raw_json, scrape_s3waas_hospitals

NAGERCOIL_URL = "https://kanniyakumari.nic.in/public-utility-category/hospitals/"


def run() -> int:
    records = scrape_s3waas_hospitals(
        base_url=NAGERCOIL_URL,
        city="Nagercoil",
        state="Tamil Nadu",
        max_pages=10,
    )
    out = save_raw_json(records, "raw_nagercoil.json")
    print(f"[Nagercoil] Scraped {len(records)} records -> {out}")
    return len(records)


if __name__ == "__main__":
    run()
