"""
test_serpapi.py — Test SerpAPI connection before running app.py

Run:  python scripts/test_serpapi.py

This will show you:
  - Is your API key working?
  - What platforms are returning jobs (Indeed / LinkedIn / Glassdoor)?
  - Sample job titles and companies found
"""

import os
import sys
import requests

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

try:
    from resumeai.config import SERPAPI_KEY
except ImportError:
    SERPAPI_KEY = os.getenv(
        "SERPAPI_KEY",
        "2b20f1196cb5307438d3cf57985c63e4138042acc6729d0c42f8979fa6892880",
    )

print("=" * 60)
print("  SerpAPI Google Jobs — Connection Test")
print("=" * 60)

params = {
    "engine":   "google_jobs",
    "q":        "python developer",
    "location": "Pakistan",
    "hl":       "en",
    "num":      5,
    "api_key":  SERPAPI_KEY,
}

print(f"\nSearching: '{params['q']}' in '{params['location']}'...")

try:
    resp = requests.get("https://serpapi.com/search", params=params, timeout=20)
    print(f"HTTP Status: {resp.status_code}")

    if resp.status_code == 200:
        data  = resp.json()
        jobs  = data.get("jobs_results", [])
        print(f"✔ Jobs found: {len(jobs)}")
        print()

        for i, job in enumerate(jobs, 1):
            title   = job.get("title", "N/A")
            company = job.get("company_name", "N/A")
            loc     = job.get("location", "N/A")
            via     = job.get("via", "N/A")
            print(f"  {i}. {title}")
            print(f"     Company : {company}")
            print(f"     Location: {loc}")
            print(f"     Via     : {via}")
            print()

        if jobs:
            print("✅ SerpAPI is working! Your app.py will fetch real jobs.")
        else:
            print("⚠ API responded but 0 jobs returned.")
            print("  → Try changing location or query.")

    elif resp.status_code == 401:
        print("❌ ERROR 401 — Invalid API key!")
        print("   → Check SERPAPI_KEY in resumeai/config.py or .env")
        print("   → Get free key at: https://serpapi.com")

    elif resp.status_code == 429:
        print("❌ ERROR 429 — Rate limit exceeded!")
        print("   → Free plan: 100 searches/month")
        print("   → Wait or upgrade at serpapi.com")

    else:
        print(f"❌ Unexpected status: {resp.status_code}")
        print(f"   Response: {resp.text[:300]}")

except Exception as e:
    print(f"❌ Error: {e}")
    print("   → Check internet connection")

print("=" * 60)
