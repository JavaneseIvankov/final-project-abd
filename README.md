# 📊 Job Market Big Data Analytics (Final Project ABD)

This project is a big data analytics pipeline for analyzing the Indonesian tech job market. It collects job listings from JobStreet, stores them in MongoDB, cleans and processes them with Apache Spark (PySpark), and displays the results in an interactive Streamlit dashboard.

## Pipeline Architecture
- **Web Scraping:** `00_scrape.py` extracts job listings from JobStreet using Selenium (Firefox).
- **Data Ingestion:** `01_ingest.py` reads the scraped CSV and imports it into MongoDB.
- **Spark Processing:** `02_spark_process.py` cleans locations, parses salaries, categorizes experience levels, and aggregates metrics.
- **Streamlit Dashboard:** `03_dashboard.py` displays charts and job exploration tables.

## Quick Start

### 1. Run MongoDB
Start the Mongo database container:
```bash
docker compose up -d
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Run Pipeline Stages
You can skip scraping and use the pre-included `data/jobs.csv` if Firefox/Selenium is not set up.

```bash
# Optional: scrape fresh jobs
python 00_scrape.py

# Ingest into Mongo
python 01_ingest.py

# Process data with Spark (if Java > 17, use bundled JDK in .java/)
python 02_spark_process.py

# Run Streamlit dashboard
streamlit run 03_dashboard.py
```

## System Requirements
- Python 3.10+
- Docker (for MongoDB)
- Java 11 or 17 (needed by Spark)
