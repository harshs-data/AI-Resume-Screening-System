"""
experience_extractor.py [v12 — ACCURATE]
-----------------------------------------
BUGS FIXED:
  1. Fresh CV (0 exp) → 100% match — FIXED
     Cause: exp_score default was 1.0 even when job needs 4 years
     Fix: if resume=0 and job requires >0 → score = 0.0 (not 1.0)

  2. Education dates counted as work experience — FIXED
     Only dates in EXPERIENCE section are counted

  3. "Senior Secondary" → 5 years false positive — FIXED
     Senior title check only in work context
"""

import re
from datetime import datetime

# ── Word → number map ─────────────────────────────────────────
_W2N = {
    "zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,
    "seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,
    "thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,
    "eighteen":18,"nineteen":19,"twenty":20,"half":0.5,
}
_FRACS = {"and a half":0.5,"and half":0.5,"point five":0.5}

# ── Month names ───────────────────────────────────────────────
_MON = {
    "jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,
    "jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12,
    "january":1,"february":2,"march":3,"april":4,"june":6,"july":7,
    "august":8,"september":9,"october":10,"november":11,"december":12,
}
_PRESENT = {"present","now","current","till date","to date","ongoing","today"}

# ── Senior work titles (multi-word only to avoid false positives) ─
_SENIOR_TITLES = {
    "senior developer":5,"senior engineer":5,"senior software engineer":5,
    "lead developer":5,"lead engineer":5,"technical lead":5,
    "principal engineer":7,"principal developer":7,
    "engineering manager":6,"software architect":7,
    "solutions architect":7,"chief technology officer":10,
    "head of engineering":8,"director of engineering":8,
}

# ── Education context words — if date is near these, skip it ──
_EDU_WORDS = {
    "school","college","university","institute","degree","bachelor","master",
    "phd","diploma","fsc","bsc","msc","btech","matriculation","intermediate",
    "cgpa","gpa","board","faculty","semester","class","grade","education",
}

# ── Fresh graduate signals ────────────────────────────────────
_FRESH_SIGNALS = [
    "fresh graduate","fresher","entry level","entry-level","no experience",
    "recent graduate","just graduated","looking for first job","newly graduated",
    "seeking first","no work experience",
]


# ──────────────────────────────────────────────────────────────
# Section splitter
# ──────────────────────────────────────────────────────────────

def _get_exp_section(text: str) -> str:
    """Extract only the work experience section from resume."""
    lines = text.split("\n")
    in_exp, in_edu, exp_lines = False, False, []

    exp_hdr = re.compile(
        r"^\s*(work\s+experience|professional\s+experience|employment|"
        r"career|work\s+history|experience)\s*[:\-]?\s*$", re.I)
    edu_hdr = re.compile(
        r"^\s*(education|academic|qualification|degree|university|college|"
        r"school|certif)\s*[:\-]?\s*$", re.I)

    for line in lines:
        s = line.strip()
        if exp_hdr.match(s) and len(s) < 40:
            in_exp = True; in_edu = False; continue
        if edu_hdr.match(s) and len(s) < 40:
            in_edu = True; in_exp = False; continue
        if in_exp and not in_edu:
            exp_lines.append(line)

    return "\n".join(exp_lines)


# ──────────────────────────────────────────────────────────────
# Parsers
# ──────────────────────────────────────────────────────────────

def _parse_numeric(text: str) -> list:
    """Extract numeric year expressions: 3 years, 2.5 yrs, 4+ years"""
    vals = []
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", text, re.I):
        v = float(m.group(1))
        if 0 < v <= 45:
            vals.append(v)
    return vals


def _parse_written(text: str) -> list:
    """Extract written number expressions: five years, two and a half years"""
    t = text.lower()
    for frac, val in _FRACS.items():
        t = t.replace(frac, f"+{val}")
    vals = []
    pattern = re.compile(
        r"(\b(?:" + "|".join(re.escape(w) for w in _W2N if w != "half") +
        r")\b)(?:\s*\+\s*([\d.]+))?\s*\+?\s*(?:years?|yrs?)", re.I)
    for m in pattern.finditer(t):
        base  = _W2N.get(m.group(1).lower(), 0)
        extra = float(m.group(2)) if m.group(2) else 0.0
        if base > 0:
            vals.append(base + extra)
    return vals


def _parse_date_ranges(text: str) -> float:
    """
    Calculate total months from date ranges in work experience section.
    Skips ranges that appear near education context words.
    """
    if not text.strip():
        return 0.0

    now   = datetime.now()
    total = 0
    mon_p = "|".join(_MON.keys())
    pre_p = "|".join(re.escape(p) for p in _PRESENT)

    pattern = re.compile(
        r"(?:(" + mon_p + r")\.?\s+)?(\d{4})"
        r"\s*[-–—to/]+\s*"
        r"(?:(?:(" + mon_p + r")\.?\s+)?(\d{4})|(" + pre_p + r"))",
        re.I,
    )

    tl = text.lower()
    for m in pattern.finditer(tl):
        sy = int(m.group(2))
        if sy < 2000 or sy > now.year:
            continue

        # Check if near education word
        pos     = m.start()
        context = tl[max(0, pos-200):pos]
        if any(w in context for w in _EDU_WORDS):
            continue

        sm = _MON.get(m.group(1), 1) if m.group(1) else 1

        if m.group(5):  # present/current
            em, ey = now.month, now.year
        else:
            ey = int(m.group(4)) if m.group(4) else sy
            em = _MON.get(m.group(3), 12) if m.group(3) else 12

        months = (ey - sy) * 12 + (em - sm)
        if 3 <= months <= 240:   # 3 months to 20 years per job
            total += months

    return round(total / 12, 1)


def _detect_senior_title(exp_section: str) -> float:
    """Check for senior titles ONLY in work experience section."""
    if not exp_section or len(exp_section.strip()) < 20:
        return 0.0
    tl = exp_section.lower()
    for title, yrs in _SENIOR_TITLES.items():
        if title in tl:
            return float(yrs)
    return 0.0


def _is_fresh_grad(text: str, exp_section: str) -> bool:
    """True if candidate is clearly a fresh graduate."""
    tl = text.lower()
    if any(sig in tl for sig in _FRESH_SIGNALS):
        return True
    # Very short or empty experience section
    if len(exp_section.strip()) < 30:
        return True
    return False


# ──────────────────────────────────────────────────────────────
# PUBLIC: Extract candidate experience (resume ONLY)
# ──────────────────────────────────────────────────────────────

def extract_experience(resume_text: str) -> dict:
    """
    Extract years of professional experience from resume.
    Returns dict with years, method, and breakdown.

    IMPORTANT: This function reads RESUME ONLY.
    Never pass job description text here.
    """
    exp_section = _get_exp_section(resume_text)

    # Fresh graduate check
    if _is_fresh_grad(resume_text, exp_section):
        print("[exp] Fresh graduate detected → 0.0 years")
        return {"years":0.0,"method":"fresh_graduate",
                "from_date_ranges":0.0,"from_explicit":0.0,"senior_title_implied":0.0}

    # Parse from experience section only
    text_for_dates = exp_section if exp_section.strip() else resume_text

    date_yrs    = _parse_date_ranges(text_for_dates)
    numeric     = _parse_numeric(text_for_dates)
    written     = _parse_written(text_for_dates)
    explicit    = max(numeric + written, default=0.0)
    senior      = _detect_senior_title(exp_section)

    print(f"[exp] dates={date_yrs} explicit={explicit} senior={senior}")

    if date_yrs > 0:
        best, method = date_yrs, "date_range_calculation"
    elif explicit > 0:
        best, method = explicit, "explicit_mention"
    elif senior > 0:
        best, method = senior, "senior_title_implied"
    else:
        best, method = 0.0, "not_found"

    # Senior title only adds if experience section is meaningful
    if senior > best and len(exp_section.strip()) > 100:
        best, method = senior, "senior_title_implied"

    return {
        "years":                round(min(best, 45.0), 1),
        "method":               method,
        "from_date_ranges":     date_yrs,
        "from_explicit":        explicit,
        "senior_title_implied": senior,
    }


# ──────────────────────────────────────────────────────────────
# PUBLIC: Extract job required years (job description ONLY)
# ──────────────────────────────────────────────────────────────

def extract_job_required_years(job_description: str) -> float:
    """
    Extract required experience from job description ONLY.
    NEVER pass resume text here — these two must stay separate.
    Returns minimum required years (lowest number found).
    """
    numeric = _parse_numeric(job_description)
    written = _parse_written(job_description)
    values  = [v for v in numeric + written if 0 < v <= 30]
    if not values:
        return 0.0
    return round(min(values), 1)


# ──────────────────────────────────────────────────────────────
# PUBLIC: Experience match score
# ──────────────────────────────────────────────────────────────

def experience_match_score(resume_years: float, job_min_years: float) -> float:
    """
    Score how well candidate experience matches job requirement.

    BUG FIX: Fresh candidate (0 years) vs job needing 4 years
    was returning 1.0 (perfect). Now returns 0.0 correctly.

    Rules:
      - job needs 0 years        → 1.0 (no requirement = full score)
      - resume >= job requirement → 1.0 (meets or exceeds)
      - resume = 0, job needs >0 → 0.0 (fresh grad, penalised)
      - resume < job requirement → scale from 0 to 1 based on gap
    """
    if job_min_years <= 0:
        return 1.0   # job has no experience requirement

    # KEY FIX: fresh graduate applying for experienced role
    if resume_years <= 0 and job_min_years > 0:
        return 0.0   # was incorrectly returning 1.0 before

    if resume_years >= job_min_years:
        return 1.0

    # Partial score: how close are they?
    gap   = job_min_years - resume_years
    score = max(0.0, 1.0 - (gap / job_min_years))
    return round(score, 3)
