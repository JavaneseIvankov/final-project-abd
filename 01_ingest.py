# 01_ingest.py - Data Ingestion: CSV -> MongoDB
# Reads the scraped job listings CSV and inserts them into MongoDB collection `abd.jobs`.

import csv
import sys
from pathlib import Path

from pymongo import MongoClient

# Configuration
MONGO_URI = "mongodb://localhost:27017"
DB_NAME = "abd"
COLLECTION_NAME = "jobs"

# Path to the scraped CSV (produced by 00_scrape.py)
CSV_PATH = Path(__file__).parent / "data" / "jobs.csv"


def load_csv(csv_path: Path) -> list[dict]:
    # Read CSV file and return list of dicts.
    if not csv_path.exists():
        print(f"[ERROR] CSV file not found: {csv_path}")
        sys.exit(1)

    documents = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Clean up whitespace and empty strings
            doc = {}
            for key, value in row.items():
                key = key.strip()
                if value:
                    value = value.strip()
                    # Replace \r\n with \n for cleaner storage
                    value = value.replace("\r\n", "\n").replace("\r", "\n")
                doc[key] = value if value else None
            documents.append(doc)

    return documents


def ingest_to_mongodb(documents: list[dict]):
    # Insert documents into MongoDB.
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    collection = db[COLLECTION_NAME]

    # Drop existing collection to ensure idempotency
    collection.drop()
    print(f"Dropped existing collection '{COLLECTION_NAME}'.")

    # Insert all documents
    if documents:
        result = collection.insert_many(documents)
        print(f"Inserted {len(result.inserted_ids)} documents into {DB_NAME}.{COLLECTION_NAME}")
    else:
        print("[WARN] No documents to insert.")

    print(f"Total documents: {collection.count_documents({})}")
    client.close()


def main():
    print(f"Reading CSV from: {CSV_PATH}")
    documents = load_csv(CSV_PATH)
    print(f"Loaded {len(documents)} rows from CSV.")
    ingest_to_mongodb(documents)
    print("Ingestion complete.")


if __name__ == "__main__":
    main()
