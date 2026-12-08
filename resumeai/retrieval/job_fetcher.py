"""
job_fetcher.py [v11 — FAST: single query, parallel locations, one page]
------------------------------------------------------------------------
Speed fix:
  Before: 2 locations x 2 pages x 3 queries = 12 API calls = 3+ minutes
  After:  2 locations x 1 page  x 1 query   =  2 API calls = 15 seconds
"""
import re, hashlib, requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from resumeai import config
from resumeai.retrieval.query_builder import build_search_queries

_EXCLUDE = set(config.JOB_EXCLUDE_KEYWORDS)

def _ok(title, desc):
    t = (title+" "+desc[:200]).lower()
    return not any(e in t for e in _EXCLUDE)

def _fp(title, company):
    return hashlib.md5(f"{title.lower()}|{company.lower()}".encode()).hexdigest()

def _get_link(raw):
    opts = raw.get("apply_options") or []
    for pref in ["indeed","linkedin","glassdoor","monster","zip"]:
        for o in opts:
            if pref in o.get("title","").lower() and o.get("link","#") != "#":
                return o["link"], o["title"].replace("Apply on ","").replace("Apply via ","").strip()
    for o in opts:
        if o.get("link","#") != "#":
            return o["link"], o.get("title","")
    return raw.get("share_link","#"), ""

def _fetch(query, location):
    """One SerpAPI call — one query, one location, one page."""
    try:
        r = requests.get("https://serpapi.com/search", params={
            "engine": "google_jobs", "q": query,
            "location": location, "hl": "en",
            "api_key": config.SERPAPI_KEY,
        }, timeout=20)
        if r.status_code == 200:
            jobs = r.json().get("jobs_results", [])
            print(f"[jobs] '{query}' | {location} → {len(jobs)} results")
            return jobs
        print(f"[jobs] HTTP {r.status_code} for {location}")
        return []
    except Exception as e:
        print(f"[jobs] Error ({location}): {e}")
        return []

def _parse(raw, location):
    title = (raw.get("title") or "").strip()
    company = (raw.get("company_name") or "Unknown").strip()
    desc = (raw.get("description") or "").strip()
    if not title or not _ok(title, desc):
        return None
    link, platform = _get_link(raw)
    ext = raw.get("detected_extensions", {})
    sal = ext.get("salary", "")
    return {
        "title": title, "company": company,
        "location": (raw.get("location") or location).strip(),
        "country": location, "platform": platform,
        "description": desc, "apply_url": link,
        "salary_display": sal, "salary_min": None, "salary_max": None,
        "required_years": 0.0, "contract_type": ext.get("schedule_type",""),
        "requirements": "", "qualifications": "", "responsibilities": "",
        "_fingerprint": _fp(title, company),
    }

def get_jobs_for_resume(skills=None, experience_years=0,
                        resume_text="", semantic_queries=None, countries=None):
    """
    FAST: pick best query → fetch all locations in parallel → done.
    Total API calls = len(SERPAPI_LOCATIONS) = 2 calls = ~15 seconds.
    """
    # Pick ONE best query
    if semantic_queries:
        query = semantic_queries[0]
    elif skills:
        query = build_search_queries(skills or [], experience_years, resume_text)[0]
    else:
        query = "software developer"

    locs = countries if countries else config.SERPAPI_LOCATIONS
    print(f"[jobs] Query: '{query}' | Locations: {locs}")

    # Fetch all locations in parallel
    all_raw = []
    with ThreadPoolExecutor(max_workers=len(locs)) as pool:
        futures = {pool.submit(_fetch, query, loc): loc
                   for loc in locs}
        for f in as_completed(futures):
            loc = futures[f]
            for r in (f.result() or []):
                all_raw.append((r, loc))

    # Parse + deduplicate
    seen, jobs = set(), []
    for raw, loc in all_raw:
        p = _parse(raw, loc)
        if p and p["_fingerprint"] not in seen:
            seen.add(p["_fingerprint"])
            jobs.append(p)

    print(f"[jobs] Total: {len(jobs)} unique jobs")
    return jobs
