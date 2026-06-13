# 00_scrape.py - Stage 0: Web Scraping
# Scrapes tech job listings from JobStreet Indonesia


import csv
import json
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import urllib.request
from bs4 import BeautifulSoup

# Configuration
BASE_URL = "https://id.jobstreet.com/id"
DATA_DIR = Path(__file__).parent / "data"

SEARCH_KEYWORDS = [
    "developer",
    "programmer",
    "software-engineer",
    "data-analyst",
    "data-engineer",
    "IT",
    "devops",
    "UI-UX",
]

DEFAULT_MAX_JOBS = 100
MAX_PAGES_PER_KEYWORD = 5
JOBS_PER_PAGE = 32

DELAY_MIN = 1
DELAY_MAX = 2

CSV_COLUMNS = [
    "job_title",
    "company_name",
    "location",
    "job_type",
    "experience_level",
    "education_req",
    "salary_range",
    "job_requirements",
    "job_responsibilities",
    "posted_date",
    "source_platform",
]


# Data Fetcher

def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:143.0) Gecko/20100101 Firefox/143.0"
    })
    with urllib.request.urlopen(req, timeout=15) as response:
        return response.read().decode("utf-8")


# Data Extraction Helpers

def extract_redux_data(page_source: str) -> dict | None:
    """Extract SEEK_REDUX_DATA JSON from JobStreet page source."""
    pattern = r"window\.SEEK_REDUX_DATA\s*=\s*(\{.*?\});\s*(?:window\.|$)"
    match = re.search(pattern, page_source, re.DOTALL)
    if not match:
        return None

    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        alt_pattern = r"window\.SEEK_REDUX_DATA\s*=\s*(\{.+?\});\s*window\."
        alt_match = re.search(alt_pattern, page_source, re.DOTALL)
        if alt_match:
            try:
                return json.loads(alt_match.group(1))
            except json.JSONDecodeError:
                return None
        return None


def polite_delay():
    """Random delay to be respectful to the server."""
    delay = random.uniform(DELAY_MIN, DELAY_MAX)
    time.sleep(delay)


# Phase 1: Search Results

def parse_search_job(job_data: dict) -> dict:
    """Parse a single job from search results JSON."""
    job = {}

    job["job_id"] = job_data.get("id", "")
    job["job_title"] = job_data.get("title", "")
    job["company_name"] = job_data.get("companyName", "")

    locations = job_data.get("locations", [])
    if locations:
        job["location"] = locations[0].get("label", "")
    else:
        job["location"] = ""

    work_types = job_data.get("workTypes", [])
    job["job_type"] = ", ".join(work_types) if work_types else ""

    job["salary_range"] = job_data.get("salaryLabel", "")

    listing_date = job_data.get("listingDate", "")
    if listing_date:
        try:
            dt = datetime.fromisoformat(listing_date.replace("Z", "+00:00"))
            job["posted_date"] = dt.strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            job["posted_date"] = listing_date
    else:
        job["posted_date"] = ""

    job["experience_level"] = ""
    job["education_req"] = ""
    job["job_requirements"] = ""
    job["job_responsibilities"] = ""
    job["source_platform"] = "JobStreet"

    return job


def scrape_search_results(max_jobs: int) -> dict:
    """Phase 1: Collect job listings from search pages."""
    all_jobs = {}

    for keyword in SEARCH_KEYWORDS:
        if len(all_jobs) >= max_jobs:
            print(f"\n  Reached {max_jobs} jobs target. Stopping search.")
            break

        print(f"\n{'=' * 60}")
        print(f"Searching: '{keyword}'")
        print(f"{'=' * 60}")

        for page in range(1, MAX_PAGES_PER_KEYWORD + 1):
            if len(all_jobs) >= max_jobs:
                break

            if page == 1:
                url = f"{BASE_URL}/{keyword}-jobs"
            else:
                url = f"{BASE_URL}/{keyword}-jobs?page={page}"

            print(f"  Page {page}: {url}")

            try:
                html = fetch_html(url)
                polite_delay()

                redux_data = extract_redux_data(html)
                if not redux_data:
                    print("    [WARN] Could not extract SEEK_REDUX_DATA. Skipping.")
                    continue

                results = redux_data.get("results", {})
                results_inner = results.get("results", {})
                jobs_list = results_inner.get("jobs", [])

                if not jobs_list:
                    print("    No jobs found on this page. Moving to next keyword.")
                    break

                new_count = 0
                for job_raw in jobs_list:
                    job = parse_search_job(job_raw)
                    job_id = job["job_id"]

                    if job_id and job_id not in all_jobs:
                        all_jobs[job_id] = job
                        new_count += 1

                print(
                    f"    Found {len(jobs_list)} jobs, {new_count} new. "
                    f"Total unique: {len(all_jobs)}"
                )

                if len(jobs_list) < JOBS_PER_PAGE:
                    print(f"    Last page reached for '{keyword}'.")
                    break

            except Exception as e:
                print(f"    [ERROR] Failed to scrape page: {e}")
                continue

    return all_jobs


# Phase 2: Job Details

def parse_job_description(html_content: str) -> dict:
    if not html_content:
        return {
            "job_requirements": "",
            "job_responsibilities": "",
            "experience_level": "",
            "education_req": "",
        }

    soup = BeautifulSoup(html_content, "html.parser")
    full_text = soup.get_text(separator="\n", strip=True)

    # Extract experience level
    experience_level = ""
    exp_patterns = [
        "(\\d+\\s*[-\\u2013]\\s*\\d+\\s*tahun\\s*(?:pengalaman)?)",
        "(\\d+\\+?\\s*tahun\\s*(?:pengalaman)?)",
        "(\\d+\\s*[-\\u2013]\\s*\\d+\\s*years?\\s*(?:of\\s*)?(?:experience)?)",
        r"(\d+\+?\s*years?\s*(?:of\s*)?(?:experience)?)",
        r"(fresh\s*graduate)",
        r"(entry[\s-]*level)",
        r"(junior[\s-]*level)",
        r"(mid[\s-]*level)",
        r"(senior[\s-]*level)",
    ]
    for pat in exp_patterns:
        match = re.search(pat, full_text, re.IGNORECASE)
        if match:
            experience_level = match.group(1).strip()
            break

    # Extract education requirement
    education_req = ""
    edu_patterns = [
        r"(S[123][\s/]*(?:Teknik|Informatika|Komputer|Sistem Informasi|Ilmu Komputer|semua jurusan|segala jurusan|[A-Za-z\s]+)?)",
        r"(D[34][\s/]*(?:Teknik|Informatika|Komputer|[A-Za-z\s]+)?)",
        r"(Sarjana\s*(?:Teknik|Informatika|Komputer|[A-Za-z\s]+)?)",
        r"(Diploma\s*(?:3|4|III|IV)?)",
        r"(Bachelor(?:'s)?\s*(?:degree)?\s*(?:in\s*[A-Za-z\s,]+)?)",
        r"(Master(?:'s)?\s*(?:degree)?\s*(?:in\s*[A-Za-z\s,]+)?)",
        r"(PhD|Doctorate)",
        r"(?:Minimal|Minimum|Min\.?)\s*(?:pendidikan\s*)?(S[123]|D[34])",
    ]
    for pat in edu_patterns:
        match = re.search(pat, full_text, re.IGNORECASE)
        if match:
            education_req = match.group(0).strip()
            if len(education_req) > 100:
                education_req = education_req[:100].rsplit(" ", 1)[0]
            break

    # Extract requirements and responsibilities sections
    section_patterns = [
        (
            r"(?:Requirements?|Kualifikasi|Qualifications?|Persyaratan|Keahlian yang Dibutuhkan|Skills?\s*(?:Required|Needed)?|What (?:we|you) (?:need|are looking for)|Kriteria)\s*[:\-]?\s*",
            "requirements",
        ),
        (
            r"(?:Responsibilit(?:y|ies)|Tanggung\s*Jawab|Job\s*Description|Deskripsi\s*Pekerjaan|Tugas|Duties|What you(?:'ll| will) do|Key\s*Responsibilities|Scope of Work)\s*[:\-]?\s*",
            "responsibilities",
        ),
    ]

    requirements_text = ""
    responsibilities_text = ""

    for pattern, section_type in section_patterns:
        match = re.search(pattern, full_text, re.IGNORECASE)
        if match:
            start = match.end()
            next_section = re.search(
                r"\n(?:Requirements?|Kualifikasi|Qualifications?|Persyaratan|Responsibilit(?:y|ies)|Tanggung\s*Jawab|Job\s*Description|Deskripsi\s*Pekerjaan|Benefits?|Manfaat|Fasilitas|About (?:Us|the Company)|Tentang|How to Apply|Cara Melamar|Kompensasi|Salary|Gaji)\s*[:\-]?",
                full_text[start:],
                re.IGNORECASE,
            )
            end = start + next_section.start() if next_section else len(full_text)
            section_text = full_text[start:end].strip()

            if len(section_text) > 1500:
                section_text = section_text[:1500] + "..."

            if section_type == "requirements":
                requirements_text = section_text
            elif section_type == "responsibilities":
                responsibilities_text = section_text

    if not requirements_text and not responsibilities_text:
        if len(full_text) > 1500:
            requirements_text = full_text[:1500] + "..."
        else:
            requirements_text = full_text

    return {
        "job_requirements": requirements_text,
        "job_responsibilities": responsibilities_text,
        "experience_level": experience_level,
        "education_req": education_req,
    }


def scrape_job_details(jobs: dict) -> dict:
    """Phase 2: Enrich jobs with detailed descriptions."""
    job_ids = list(jobs.keys())
    total = len(job_ids)

    print(f"\n{'=' * 60}")
    print(f"Phase 2: Scraping {total} job detail pages")
    print(f"{'=' * 60}")

    for idx, job_id in enumerate(job_ids, 1):
        url = f"{BASE_URL}/job/{job_id}"
        print(f"  [{idx}/{total}] Job {job_id}: {jobs[job_id]['job_title'][:50]}...")

        try:
            html = fetch_html(url)
            polite_delay()

            redux_data = extract_redux_data(html)
            if not redux_data:
                print("    [WARN] Could not extract SEEK_REDUX_DATA. Skipping detail.")
                continue

            job_details = redux_data.get("jobdetails", {})
            result = job_details.get("result", {})
            job_obj = result.get("job", {})

            content_html = job_obj.get("content", "")
            parsed = parse_job_description(content_html)

            jobs[job_id]["job_requirements"] = parsed["job_requirements"]
            jobs[job_id]["job_responsibilities"] = parsed["job_responsibilities"]
            jobs[job_id]["experience_level"] = parsed["experience_level"]
            jobs[job_id]["education_req"] = parsed["education_req"]

            if not jobs[job_id]["salary_range"]:
                salary_obj = job_obj.get("salary", {})
                if salary_obj:
                    jobs[job_id]["salary_range"] = salary_obj.get("label", "") or ""

            work_types = job_obj.get("workTypes", {})
            if work_types and isinstance(work_types, dict):
                label = work_types.get("label", "")
                if label:
                    jobs[job_id]["job_type"] = label

            print(
                f"    OK - exp: '{parsed['experience_level'][:30]}', "
                f"edu: '{parsed['education_req'][:30]}'"
            )

        except Exception as e:
            print(f"    [ERROR] Failed to scrape detail: {e}")
            continue

    return jobs


# Output

def save_to_csv(jobs: dict, filename: Path):
    """Save jobs to CSV file."""
    job_list = list(jobs.values())

    filename.parent.mkdir(parents=True, exist_ok=True)
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for job in job_list:
            writer.writerow(job)

    print(f"\nSaved {len(job_list)} jobs to {filename}")


# Main

def main():
    max_jobs = DEFAULT_MAX_JOBS
    skip_details = False
    output_file = DATA_DIR / "jobs.csv"

    # Quick manual CLI argument handling
    if len(sys.argv) > 1:
        try:
            max_jobs = int(sys.argv[1])
        except ValueError:
            pass

    print("Running Web Scraping - JobStreet Indonesia")
    print(f"Target: {max_jobs} jobs")
    print(f"Output: {output_file}")
    print()

    jobs = {}
    try:
        # Phase 1
        print("Starting Phase 1 (Search results)...")
        jobs = scrape_search_results(max_jobs)
        print(f"Phase 1 complete: {len(jobs)} jobs collected.")

        if not jobs:
            print("No jobs found.")
            return

        # Phase 2
        if not skip_details:
            print("Starting Phase 2 (Details enrichment)...")
            jobs = scrape_job_details(jobs)
            print("Phase 2 complete.")

        # Save
        save_to_csv(jobs, output_file)

        # Summary
        print(f"\nScraping complete. Total jobs: {len(jobs)}")
        print(f"Output: {output_file}")

    except KeyboardInterrupt:
        print("\nSaving collected data...")
        if jobs:
            save_to_csv(jobs, output_file)
    except Exception as e:
        print(f"\nError occurred: {e}")
        raise


if __name__ == "__main__":
    main()
