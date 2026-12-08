"""
query_builder.py  [NEW — v4]
------------------------------
Advanced job search query builder.

Replaces the naive 2-word query generation in job_fetcher.py.

Problems fixed:
  ✔ Phone numbers stripped (e.g. 923033158002)
  ✔ Emails stripped (user@domain.com)
  ✔ URLs stripped
  ✔ Pure numbers / short codes stripped
  ✔ Personal info stripped (address, CNIC, NIC, passport)
  ✔ Seniority prefix ("lead", "senior") only added when meaningful
  ✔ Resume sections analysed to infer job ROLE intelligently
  ✔ Skills ranked by professional relevance score
  ✔ Query validated before sending — no garbage ever reaches API
  ✔ Multiple fallback queries if primary yields nothing

Algorithm:
  1. Hard-clean all skills (strip noise, numbers, personal info)
  2. Score each clean skill by: length, specificity, title-case bonus,
     frequency in resume, position in skill list (KeyBERT rank)
  3. Infer job role from resume sections (title/summary/bio)
  4. Build query: role + top 1-2 technical skills
  5. Validate query (min 3 chars, no digits-only tokens)
  6. Return primary + ordered fallback list
"""

import re
from resumeai import config

# ──────────────────────────────────────────────────────────────
# 1. Hard cleaning — strip personal / numeric / garbage tokens
# ──────────────────────────────────────────────────────────────

# Patterns that are NEVER professional skills
_BAD_PATTERNS = [
    re.compile(r'\b\d[\d\s\-\+\(\)]{6,}\b'),        # phone numbers: 923033158002
    re.compile(r'[\w\.-]+@[\w\.-]+\.\w+'),            # emails
    re.compile(r'https?://\S+|www\.\S+'),             # URLs
    re.compile(r'\b\d{5,}\b'),                        # long pure numbers
    re.compile(r'\b[A-Z]{1,2}[\d]{6,}\b'),            # CNIC / passport / ID codes
    re.compile(r'\b\+\d[\d\-\s]{7,}\b'),              # international phone
    re.compile(r'\b\d+[\-/]\d+[\-/]\d+\b'),           # dates: 01/01/2000
    re.compile(r'\b\d{1,3}[,\s]\d{3}\b'),             # salary numbers: 50,000
]

# Tokens that should never appear in a job search query
_QUERY_NOISE = {
    # Personal / contact
    "address","street","road","city","country","postal","zip","phone","mobile",
    "email","contact","linkedin","github","twitter","portfolio","website",
    "cnic","nic","passport","dob","birth","nationality","gender","religion",
    "marital","married","single","father","mother","name","surname",
    # Generic resume words
    "objective","summary","profile","references","available","reference",
    "declaration","hobbies","interests","language","languages","english",
    "urdu","arabic","french","german","chinese","hindi","punjabi",
    "fluent","native","intermediate","beginner","proficient",
    # Job titles — we handle these separately
    "intern","internee","fresher","entry","level",
    # Filler
    "etc","various","multiple","different","including","such","well",
    "good","great","strong","excellent","effective","efficient",
    "responsible","ability","able","willing","eager","passionate",
}

# Known professional role keywords — used for role inference
_ROLE_SEEDS = {
    # Engineering
    "software engineer": 10, "software developer": 10, "web developer": 9,
    "frontend developer": 9, "backend developer": 9, "full stack": 9,
    "full-stack": 9, "mobile developer": 8, "android developer": 8,
    "ios developer": 8, "devops engineer": 9, "data engineer": 9,
    "machine learning engineer": 10, "ml engineer": 10, "ai engineer": 10,
    "data scientist": 10, "data analyst": 9, "business analyst": 8,
    "systems engineer": 8, "network engineer": 8, "cloud engineer": 9,
    "security engineer": 8, "cybersecurity": 8, "embedded engineer": 8,
    "game developer": 8, "blockchain developer": 8,
    # Design & product
    "ui designer": 8, "ux designer": 8, "graphic designer": 7,
    "product manager": 8, "project manager": 7, "scrum master": 7,
    # Finance & business
    "accountant": 7, "financial analyst": 8, "auditor": 7,
    "hr manager": 7, "marketing manager": 7, "sales executive": 7,
    # Healthcare
    "doctor": 8, "nurse": 8, "pharmacist": 8, "medical officer": 8,
}


def _hard_clean_skill(skill: str) -> str | None:
    """
    Clean one skill string. Returns None if it should be discarded entirely.
    """
    s = skill.strip()

    # Remove any bad pattern substring
    for pat in _BAD_PATTERNS:
        s = pat.sub("", s).strip()

    # After cleaning if nothing meaningful remains
    if not s or len(s) < 3:
        return None

    # Discard if more than 40% of chars are digits
    digit_ratio = sum(c.isdigit() for c in s) / max(len(s), 1)
    if digit_ratio > 0.4:
        return None

    # Discard if any token is a known noise word
    tokens = s.lower().split()
    if any(t in _QUERY_NOISE for t in tokens):
        return None

    # Discard if it's just punctuation / special chars
    if not re.search(r'[a-zA-Z]{2,}', s):
        return None

    return s.lower().strip()


def clean_skills(skills: list[str]) -> list[str]:
    """
    Apply hard cleaning to the full skill list.
    Returns only genuine professional skill strings.
    """
    cleaned = []
    seen    = set()
    for raw in skills:
        c = _hard_clean_skill(raw)
        if c and c not in seen:
            seen.add(c)
            cleaned.append(c)
    return cleaned


# ──────────────────────────────────────────────────────────────
# 2. Skill relevance scoring for query selection
# ──────────────────────────────────────────────────────────────

# Technical domain keywords — signals a skill is relevant for job search
_TECH_SIGNALS = {
    # Languages
    "python","java","javascript","typescript","kotlin","swift","golang","rust",
    "c++","c#","php","ruby","scala","r","matlab","bash","sql","html","css",
    # Frameworks
    "django","flask","react","angular","vue","node","express","spring","laravel",
    "tensorflow","pytorch","keras","sklearn","pandas","numpy","fastapi",
    "flutter","react native","next.js","nuxt",
    # Tools & platforms
    "docker","kubernetes","aws","azure","gcp","linux","git","jenkins","kafka",
    "elasticsearch","mongodb","postgresql","mysql","redis","firebase","hadoop",
    # Domains
    "machine learning","deep learning","nlp","computer vision","blockchain",
    "cybersecurity","cloud computing","data science","artificial intelligence",
    "natural language","neural network","api","rest","graphql","microservices",
    # Design & management
    "figma","sketch","agile","scrum","jira","confluence","tableau","power bi",
}


def _skill_relevance_score(skill: str, position: int, total: int) -> float:
    """
    Score a skill's suitability for use in a job search query.

    Factors:
      - Position bonus: earlier in KeyBERT list = higher confidence
      - Length bonus: 2-3 word phrases are more specific
      - Tech signal: known technical term → big boost
      - Penalty: single very common word
    """
    s      = skill.lower()
    words  = s.split()
    score  = 0.0

    # Position bonus (KeyBERT rank — lower index = higher relevance)
    position_score = (1 - position / max(total, 1)) * 3.0
    score += position_score

    # Length bonus (2-word phrases are ideal query terms)
    if len(words) == 2:
        score += 2.0
    elif len(words) == 3:
        score += 1.5
    elif len(words) == 1 and len(s) > 5:
        score += 1.0

    # Tech signal boost
    if any(signal in s for signal in _TECH_SIGNALS):
        score += 4.0

    # Exact tech match
    if s in _TECH_SIGNALS:
        score += 2.0

    return round(score, 3)


# ──────────────────────────────────────────────────────────────
# 3. Job role inference from resume text
# ──────────────────────────────────────────────────────────────

def infer_job_role(resume_text: str) -> str | None:
    """
    Scan the resume for known role titles and return the most prominent one.
    Checks first 800 chars (header/summary) with higher weight.
    Returns None if no role found.
    """
    text_lower  = resume_text.lower()
    header_text = text_lower[:800]   # header weighted double

    best_role  = None
    best_score = 0

    for role, base_score in _ROLE_SEEDS.items():
        score = 0
        if role in header_text:
            score += base_score * 2   # header = double weight
        score += text_lower.count(role) * base_score
        if score > best_score:
            best_score = score
            best_role  = role

    return best_role


# ──────────────────────────────────────────────────────────────
# 4. Seniority prefix
# ──────────────────────────────────────────────────────────────

def _seniority_prefix(experience_years: float) -> str:
    """Return a meaningful seniority word, or empty string."""
    if experience_years >= 8:
        return "senior"
    if experience_years >= 5:
        return "lead"
    return ""


# ──────────────────────────────────────────────────────────────
# 5. Main query builder
# ──────────────────────────────────────────────────────────────

def build_search_queries(
    raw_skills: list[str],
    experience_years: float = 0,
    resume_text: str = "",
) -> list[str]:
    """
    Build an ordered list of search queries from best to fallback.

    Returns a list like:
      ["python developer", "machine learning", "data science", "software engineer"]

    The caller tries them in order until jobs are found.

    Strategy:
      Query 1: role (if found) + top tech skill
      Query 2: top 2 clean tech skills
      Query 3: single best skill
      Query 4: inferred role only
      Query 5: "software engineer" (guaranteed fallback)
    """
    print(f"[query_builder] Raw skills received: {len(raw_skills)}")

    # Step 1: Hard clean — removes phone numbers, emails, noise
    clean = clean_skills(raw_skills)
    print(f"[query_builder] After cleaning: {len(clean)} skills → {clean[:8]}")

    # Step 2: Score and rank clean skills
    scored = [
        (skill, _skill_relevance_score(skill, i, len(clean)))
        for i, skill in enumerate(clean)
    ]
    scored.sort(key=lambda x: x[1], reverse=True)
    top_skills = [s for s, _ in scored[:10]]
    print(f"[query_builder] Top scored skills: {top_skills[:5]}")

    # Step 3: Infer job role
    role = infer_job_role(resume_text) if resume_text else None
    print(f"[query_builder] Inferred role: {role}")

    # Step 4: Seniority prefix
    prefix = _seniority_prefix(experience_years)

    # Step 5: Build query candidates
    queries = []

    def _make(parts: list[str]) -> str:
        """Join parts, prepend prefix if set, clean whitespace."""
        joined = " ".join(p.strip() for p in parts if p.strip())
        if prefix:
            joined = prefix + " " + joined
        return re.sub(r"\s+", " ", joined).strip()

    # Q1: role + best tech skill
    if role and top_skills:
        queries.append(_make([role, top_skills[0]]))

    # Q2: top 2 tech skills
    if len(top_skills) >= 2:
        queries.append(_make([top_skills[0], top_skills[1]]))

    # Q3: role alone
    if role:
        q = _make([role])
        if q not in queries:
            queries.append(q)

    # Q4: best single skill
    if top_skills:
        q = _make([top_skills[0]])
        if q not in queries:
            queries.append(q)

    # Q5: guaranteed fallback (no prefix on this one)
    queries.append("software engineer")
    queries.append("developer")

    # Deduplicate while preserving order
    seen     : set[str] = set()
    final    : list[str] = []
    for q in queries:
        q = q.strip().lower()
        if q and q not in seen and _is_valid_query(q):
            seen.add(q)
            final.append(q)

    print(f"[query_builder] Query chain: {final}")
    return final


def _is_valid_query(q: str) -> bool:
    """
    Sanity check: reject queries that would embarrass us.
    - Must have at least one alphabetic word of length >= 3
    - Must not be purely numeric
    - Must not contain phone-like sequences
    """
    if not q or len(q) < 3:
        return False
    if re.search(r'\d{5,}', q):       # phone number in query
        return False
    if not re.search(r'[a-zA-Z]{3,}', q):  # no real word
        return False
    tokens = q.split()
    real_words = [t for t in tokens if re.search(r'[a-zA-Z]{2,}', t)]
    return len(real_words) >= 1
