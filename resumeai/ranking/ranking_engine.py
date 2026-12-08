"""
ranking_engine.py [v14 — ALL SCORES ACCURATE]
-----------------------------------------------
FIXES:
  1. Education score — proper degree + field matching (not just 0.3 default)
  2. Semantic score — vector_score correctly passed as 0-1 float
  3. Domain score — properly computed and exposed
  4. All 4 signal scores visible in results
"""

import re
import time
import numpy as np
from concurrent.futures import ThreadPoolExecutor

from resumeai.retrieval.embedding_engine    import build_job_embeddings_batch
from resumeai.extraction.skill_extractor    import extract_skills, score_skill_match, clean_skills_for_display
from resumeai.extraction.experience_extractor import experience_match_score, extract_job_required_years
from resumeai.retrieval.vector_store        import get_job_store
from resumeai.extraction.resume_intelligence import domain_consistency_score
from resumeai import config


# ──────────────────────────────────────────────────────────────
# Education scoring — proper implementation
# ──────────────────────────────────────────────────────────────

_DEGREE_LEVELS = {
    # Highest degrees
    "phd": 4, "ph.d": 4, "doctorate": 4, "doctor of": 4,
    # Masters
    "master": 3, "msc": 3, "m.sc": 3, "ms ": 3, "m.s": 3,
    "mba": 3, "mphil": 3, "m.phil": 3, "pgd": 3,
    # Bachelors
    "bachelor": 2, "bsc": 2, "b.sc": 2, "bs ": 2, "b.s": 2,
    "btech": 2, "b.tech": 2, "be ": 2, "b.e": 2, "bca": 2,
    "bba": 2, "bcom": 2,
    # Below bachelor
    "diploma": 1, "associate": 1, "intermediate": 1,
    "fsc": 1, "fa ": 1, "matric": 0,
}

_FIELD_KEYWORDS = [
    "computer science", "software engineering", "information technology",
    "data science", "computer engineering", "electrical engineering",
    "mathematics", "statistics", "artificial intelligence",
    "machine learning", "information systems", "cs", "it",
    "business administration", "finance", "accounting", "economics",
    "mechanical engineering", "civil engineering", "biotechnology",
    "bioinformatics", "physics", "chemistry", "management sciences",
]


def _education_score(edu_text: str, job_desc: str) -> float:
    """
    Proper education scoring:
      - Degree level match (PhD > Masters > Bachelors)
      - Field of study match
      - Returns 0.0 to 1.0
    """
    if not edu_text:
        return 0.3   # no education data — neutral

    edu_lower = edu_text.lower()
    job_lower = (job_desc or "").lower()

    # Find candidate degree level
    cand_level = 0
    for kw, level in _DEGREE_LEVELS.items():
        if kw in edu_lower:
            cand_level = max(cand_level, level)

    # Find job required degree level
    job_level = 0
    for kw, level in _DEGREE_LEVELS.items():
        if kw in job_lower:
            job_level = max(job_level, level)

    # Degree match score
    if job_level == 0:
        deg_score = 0.7   # no requirement stated — good enough
    elif cand_level == 0:
        deg_score = 0.2   # no degree found in resume
    elif cand_level >= job_level:
        deg_score = 1.0   # meets or exceeds requirement
    else:
        # Partial — e.g. has Bachelor, job wants Master
        deg_score = max(0.3, cand_level / max(job_level, 1))

    # Field match score
    field_score = 0.3   # default — no field match
    for field in _FIELD_KEYWORDS:
        in_edu = field in edu_lower
        in_job = field in job_lower or any(
            word in job_lower for word in field.split()
            if len(word) > 3
        )
        if in_edu and in_job:
            field_score = 1.0
            break
        elif in_edu:
            field_score = max(field_score, 0.6)

    final = round(deg_score * 0.6 + field_score * 0.4, 3)
    return final


# ──────────────────────────────────────────────────────────────
# Main ranking function
# ──────────────────────────────────────────────────────────────

def rank_jobs(
    jobs, resume_emb, resume_skills,
    experience_years, resume_text="",
    resume_domain=None, career_intent_emb=None,
    edu_text=""
):
    """
    4-signal weighted ranking:
      Semantic  40%  — FAISS vector similarity
      Skill     30%  — NLP skill overlap
      Exp       15%  — Experience years match
      Education 15%  — Degree + field match
    """
    t0 = time.time()
    print(f"[rank] {len(jobs)} jobs to rank")

    # ── 1. Batch embed ALL jobs (one model call) ──────────────
    job_embs = build_job_embeddings_batch(jobs)

    # ── 2. FAISS index + retrieval ────────────────────────────
    store = get_job_store()
    store.clear()
    store.add_batch(job_embs, list(jobs))
    retrieved = store.search(resume_emb, top_k=min(len(jobs), config.TOP_K_JOBS * 2))
    if not retrieved:
        retrieved = [dict(j, vector_score=0.5) for j in jobs[:20]]
    print(f"[rank] FAISS: {len(retrieved)} retrieved  ({round(time.time()-t0,1)}s)")

    # ── 3. Parallel skill extraction ──────────────────────────
    texts = [
        (j.get("title","") + " " + j.get("description","")[:400])
        for j in retrieved
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        all_job_skills = list(pool.map(extract_skills, texts))
    print(f"[rank] Skills extracted  ({round(time.time()-t0,1)}s)")

    # ── 4. Domain embedding ───────────────────────────────────
    dom_emb = resume_domain.get("domain_embedding") if resume_domain else None

    # ── 5. Score each retrieved job ───────────────────────────
    results = []
    for idx, item in enumerate(retrieved):
        # Semantic score — FAISS inner product (already normalised → cosine)
        v     = float(item.get("vector_score", 0.5))
        job   = {k: v2 for k, v2 in item.items() if k != "vector_score"}
        desc  = job.get("description", "")

        # Skill score
        raw_job_skills = all_job_skills[idx]
        sd = score_skill_match(resume_skills, raw_job_skills)
        skill_sim = sd["skill_match_score"]

        # Experience score (resume vs job — never mixed)
        req_yrs = extract_job_required_years(desc)
        exp_sim = experience_match_score(experience_years, req_yrs)

        # Education score — proper degree + field matching
        edu_sim = _education_score(edu_text, desc)

        # Domain consistency
        dom_sim = 0.5
        if dom_emb is not None:
            try:
                dom_sim = float(np.clip(np.dot(dom_emb, job_embs[idx]), 0, 1))
            except Exception:
                dom_sim = 0.5

        # Weighted final score
        final = min(1.0, (
            config.WEIGHT_SEMANTIC  * v
            + config.WEIGHT_SKILL   * skill_sim
            + config.WEIGHT_EXP     * exp_sim
            + config.WEIGHT_EDUCATION * edu_sim
        )) * 100

        results.append({
            "job":              job,
            # Raw FAISS score (0-1) — used by explainability correctly
            "vector_score":     round(v, 4),
            # Display scores (0-100)
            "semantic_score":   round(v * 100, 1),
            "skill_score":      round(skill_sim * 100, 1),
            "experience_score": round(exp_sim * 100, 1),
            "education_score":  round(edu_sim * 100, 1),
            "domain_score":     round(dom_sim * 100, 1),
            "final_score":      round(final, 1),
            # Skills
            "matched_skills":   sd["matched_skills"],
            "missing_skills":   sd["missing_skills"],
            "fuzzy_pairs":      sd.get("fuzzy_pairs", []),
            "job_skills":       clean_skills_for_display(raw_job_skills),
            # Experience
            "required_years":   req_yrs,
            "domain_mismatch":  bool(dom_emb is not None and dom_sim < 0.35),
        })

    results.sort(key=lambda x: x["final_score"], reverse=True)
    top = results[0]["final_score"] if results else 0
    print(f"[rank] ✅ Done in {round(time.time()-t0,1)}s | Top score: {top}%")
    return results
