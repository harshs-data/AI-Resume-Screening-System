"""
skill_extractor.py [v11 — FAST spaCy only]
"""
import re, spacy, numpy as np
from resumeai import config

_NLP = None
def _nlp():
    global _NLP
    if _NLP is None: _NLP = spacy.load(config.SPACY_MODEL)
    return _NLP

_NOISE = {"i","my","we","our","the","a","an","this","that","it","its","he","she",
          "they","them","is","are","was","were","have","has","be","been","do","does",
          "use","work","build","develop","create","year","years","company","role",
          "team","project","task","system","experience","skill","education","degree",
          "university","bachelor","master","student","graduate","engineer","developer",
          "analyst","manager","senior","junior","lead","good","great","strong","various"}

# ──────────────────────────────────────────────────────────────
# SKILL CLEANER — removes garbage from any skill list
# Same logic as query_builder but applied to skills display
# ──────────────────────────────────────────────────────────────

import re as _re

_SKILL_GARBAGE = [
    _re.compile(r'\b\d[\d\s\-\+\(\)]{4,}\b'),   # phone numbers
    _re.compile(r'[\w\.-]+@[\w\.-]+\.\w+'),          # emails
    _re.compile(r'https?://\S+|www\.\S+'),              # URLs
    _re.compile(r'\b\d{4,}\b'),                         # long numbers
    _re.compile(r'\b\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}\b'),  # dates
]

# Single words that are never skills
_NOT_A_SKILL = {
    # Generic resume words
    "work","works","working","worked","use","uses","using","used",
    "build","builds","building","built","develop","developed","developing",
    "create","created","creating","manage","managed","managing",
    "design","designed","support","maintain","maintained",
    "responsible","ability","able","willing","eager","passionate",
    "good","great","strong","excellent","various","different","multiple",
    "including","also","well","new","high","large","small","key","main",
    "first","second","third","various","etc","like","such","both",
    # Personal info
    "phone","mobile","email","address","contact","linkedin","github",
    "name","surname","father","mother","dob","birth","nationality",
    "gender","religion","marital","married","single","cnic","nic",
    # Education noise
    "university","college","school","institute","degree","bachelor",
    "master","phd","student","graduate","class","grade","cgpa","gpa",
    "board","semester","faculty","department","studies","program",
    "course","courses","training","certificate","certification",
    # Job-level words (not skills)
    "engineer","developer","analyst","manager","senior","junior",
    "lead","intern","fresher","entry","level","position","role",
    "team","company","organization","department","office",
    # Time words
    "year","years","month","months","day","days","week","weeks",
    "january","february","march","april","may","june","july",
    "august","september","october","november","december",
    "jan","feb","mar","apr","jun","jul","aug","sep","oct","nov","dec",
    # Common English words not relevant to skills
    "experience","skill","skills","knowledge","understanding",
    "proficiency","expertise","background","career","job",
    "objective","summary","profile","references","declaration",
    "available","reference","hobbies","interests","language",
    "english","urdu","arabic","french","german","chinese","hindi",
    "fluent","native","intermediate","beginner","proficient",
    "result","results","solution","solutions","system","systems",
    "environment","task","tasks","project","projects",
}


# Short technical terms that must NEVER be filtered (even if short)
_TECH_WHITELIST = {
    "sql","aws","gcp","api","git","ios","css","php","vba","r",
    "ui","ux","ml","ai","bi","qa","hr","erp","crm","sdk","ide",
    "aws","vpc","ec2","s3","rds","eks","ecs","ci","cd","vm",
    "c","c++","c#","go","r","matlab","bash","ruby","rust","scala",
    "html","xml","json","yaml","rest","grpc","tcp","http","ssh",
    "linux","unix","vim","gcc","npm","pip","mvn","gradle",
    "net",".net","asp","wpf","uwp","xaml",
}

# Multi-word phrases that are NOT skills (soft skills noise)
_NOISE_PHRASES = {
    "team player","communication skills","problem solving skills",
    "time management","critical thinking","fast learner","hard working",
    "self motivated","detail oriented","responsible for","english fluency",
    "years experience","work experience","interpersonal skills",
    "organizational skills","leadership skills","verbal communication",
    "written communication","multitasking","results driven","goal oriented",
    "required","requirements","responsibilities","qualifications",
    "management skills","analytical skills","attention to detail",
    "strong communication","excellent communication","good communication",
}

def clean_skills_for_display(skills: list) -> list:
    """
    Filter a skill list for clean UI display.
    Removes:
      - Phone numbers, emails, URLs, dates
      - Generic words (work, build, team, etc.)
      - Soft skill phrases (team player, communication skills, etc.)
      - Single characters or very short strings
      - Pure numbers
      - Strings that are mostly digits
    Returns only genuine professional skills.
    """
    clean = []
    seen  = set()

    for skill in skills:
        s = skill.strip().lower()

        # Skip empty or too short
        if len(s) < 3:
            continue

        # Skip pure numbers
        if s.replace('.','').replace('+','').isdigit():
            continue

        # Remove garbage patterns
        dirty = False
        for pat in _SKILL_GARBAGE:
            if pat.search(s):
                dirty = True
                break
        if dirty:
            continue

        # Skip if mostly digits (>40% digits)
        digit_ratio = sum(c.isdigit() for c in s) / max(len(s), 1)
        if digit_ratio > 0.4:
            continue

        # Skip single-word noise terms (but whitelist known tech)
        words = s.split()
        if s in _TECH_WHITELIST:
            if s not in seen:
                seen.add(s); clean.append(s)
            continue
        if len(words) == 1 and s in _NOT_A_SKILL:
            continue

        # Skip known noise phrases (soft skills, filler)
        if s in _NOISE_PHRASES:
            continue

        # Skip if ALL words are noise
        if all(w in _NOT_A_SKILL for w in words):
            continue

        # Skip if no real alphabetic content
        if not _re.search(r'[a-zA-Z]{2,}', s):
            continue

        # Skip very generic 1-word skills under 4 chars (unless whitelisted)
        if len(words) == 1 and len(s) < 4 and s not in _TECH_WHITELIST:
            continue

        # Deduplicate
        if s not in seen:
            seen.add(s)
            clean.append(s)

    return clean


_GARBAGE = [re.compile(p) for p in [
    r'\b\d[\d\s\-\+\(\)]{5,}\b', r'[\w\.-]+@[\w\.-]+\.\w+',
    r'https?://\S+|www\.\S+',     r'\b\d{5,}\b']]

def _clean(t):
    for p in _GARBAGE: t = p.sub(" ",t)
    return re.sub(r" {2,}"," ",t).strip()

def extract_skills(text):
    text = _clean(text)
    doc  = _nlp()(text[:4000])
    cands = set()
    for ent in doc.ents:
        if ent.label_ in ("ORG","PRODUCT","WORK_OF_ART","LANGUAGE"):
            t = ent.text.strip().lower()
            if len(t)>2 and t not in _NOISE: cands.add(t)
    for chunk in doc.noun_chunks:
        t = re.sub(r"^(the|a|an|my|our)\s+","",chunk.text.strip().lower())
        w = t.split()
        if 3<len(t)<=40 and 1<=len(w)<=3 and not any(x in _NOISE for x in w):
            cands.add(t)
    for tok in doc:
        if tok.dep_ in ("compound","amod") and tok.head.pos_ in ("NOUN","PROPN"):
            p = f"{tok.text} {tok.head.text}".lower()
            if len(p)>4 and not any(x in _NOISE for x in p.split()): cands.add(p)
    tl = text.lower()
    scored = sorted(cands, key=lambda s: tl.count(s)*(1+0.3*(len(s.split())-1)), reverse=True)
    final = []
    for s in scored[:50]:
        if len(s)>=3 and not any(s in e and s!=e for e in final): final.append(s)
    # Final clean pass — remove garbage that slipped through NLP
    return clean_skills_for_display(final)[:30]

def score_skill_match(resume_skills, job_skills):
    # Clean both lists before matching — removes garbage
    resume_skills = clean_skills_for_display(resume_skills)
    job_skills    = clean_skills_for_display(job_skills)

    if not resume_skills or not job_skills:
        return {"matched_skills":[],"missing_skills":clean_skills_for_display(job_skills),
                "skill_match_score":0.0,"fuzzy_pairs":[]}

    r, j = {s.lower() for s in resume_skills}, {s.lower() for s in job_skills}
    exact = r & j
    fuzzy, pairs = set(), []

    for js in j - exact:
        for rs in r:
            if (js in rs or rs in js) and abs(len(js)-len(rs))<=5:
                fuzzy.add(js); pairs.append((rs,js,0.85)); break

    matched = sorted(clean_skills_for_display(list(exact|fuzzy)))
    missing = sorted(clean_skills_for_display(list(j - exact - fuzzy)))

    return {"matched_skills":matched,"missing_skills":missing,
            "skill_match_score":round(len(matched)/max(len(j),1),4),
            "fuzzy_pairs":pairs[:5]}
