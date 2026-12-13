# Hospital Network Analytics & Interactive Map Dashboard

Interactive healthcare intelligence platform covering **Nagercoil (Tamil Nadu)**, **Tirunelveli (Tamil Nadu)**, and **Thiruvananthapuram (Kerala)** using **Selenium**, **Pandas**, **MySQL**, **Streamlit**, **Plotly**, and **Google Maps JavaScript API**.

## Setup & Pipeline

```bash
cd hospital_network
pip install -r requirements.txt

# 1. Configure .env (copy from .env.example) with MySQL & Google Maps API keys

# 2. Run Selenium Scrapers
python -m scraping.nagercoil_scraper
python -m scraping.tirunelveli_scraper
python -m scraping.trivandrum_scraper

# 3. Clean, Validate & Store in MySQL
python -m processing.clean_data
python -m processing.validate_data
python -m database.queries

# 4. Launch Dashboard
streamlit run app.py
```

## AWS EC2 (Ubuntu) Deployment

1. Launch an Ubuntu 22.04/24.04 EC2 instance and open TCP port `8501` in the Security Group.
2. Install Python 3.12, Chrome/Chromium (for Selenium), and MySQL/RDS client.
3. Configure `.env` with RDS/MySQL credentials and restricted `GOOGLE_MAPS_API_KEY` (HTTP referrer restricted to your EC2/domain).
4. Run Streamlit as a `systemd` service:
   ```bash
   streamlit run app.py --server.port 8501 --server.address 0.0.0.0 --server.headless true
   ```
