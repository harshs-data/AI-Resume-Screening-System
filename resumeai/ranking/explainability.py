"""
explainability.py [v12 — ACCURATE SCORING]
-------------------------------------------
BUGS FIXED:
  1. Semantic 0% — was passing wrong value (vector_score not passed from ranking)
  2. Education 0% — was not being calculated in attach_explainability
  3. Experience 100% for fresh CV — fixed in experience_match_score()
  4. Final score recalculated correctly from all 4 signals
"""

from resumeai.extraction.skill_extractor      import score_skill_match, clean_skills_for_display
from resumeai.extraction.experience_extractor import experience_match_score
from resumeai import config


def _level(score: float) -> str:
    if score >= 75: return "Excellent"
    if score >= 55: return "Good"
    if score >= 35: return "Fair"
    return "Low"


def _seniority_note(exp_years: float, job_title: str, req_years: float) -> str:
    t = job_title.lower()
    if exp_years <= 0 and req_years > 0:
        return f"Fresh graduate applying for role requiring {req_years} years experience — significant gap."
    if exp_years >= req_years > 0:
        return f"Your {exp_years}y experience meets the {req_years}y requirement."
    if req_years > 0 and exp_years < req_years:
        gap = round(req_years - exp_years, 1)
        return f"Experience gap: {gap} year(s) short of the {req_years}y requirement."
    if any(w in t for w in ("senior","lead","principal")) and exp_years >= 5:
        return "Experience level matches this senior role well."
    if any(w in t for w in ("junior","graduate","entry","intern")) and exp_years < 3:
        return "Good fit for junior/entry-level role."
    return "Experience level is appropriate for this role."


def _calc_education_score(edu_text: str, job_desc: str) -> float:
    """
    Calculate education match score properly.
    Compares education section keywords against job requirements.
    Returns 0.0-1.0.
    """
    if not edu_text or not job_desc:
        return 0.3   # neutral — no education data available

    edu_lower  = edu_text.lower()
    job_lower  = job_desc.lower()

    # Degree level keywords
    degree_keywords = {
        "phd": 3, "doctorate": 3, "ph.d": 3,
        "master": 2, "msc": 2, "ms ": 2, "m.s": 2, "mba": 2,
        "bachelor": 1, "bsc": 1, "bs ": 1, "b.s": 1, "btech": 1,
        "b.tech": 1, "be ": 1, "b.e": 1,
    }

    # Field match keywords
    field_keywords = [
        "computer science","software engineering","information technology",
        "data science","computer engineering","electrical engineering",
        "mathematics","statistics","artificial intelligence",
        "machine learning","information systems","it","cs",
    ]

    # Score degree match
    degree_score = 0.0
    candidate_degree = 0
    for kw, level in degree_keywords.items():
        if kw in edu_lower:
            candidate_degree = max(candidate_degree, level)

    # Check if job mentions degree requirement
    job_degree = 0
    for kw, level in degree_keywords.items():
        if kw in job_lower:
            job_degree = max(job_degree, level)

    if job_degree == 0:
        degree_score = 0.7   # job has no degree req → neutral-good
    elif candidate_degree >= job_degree:
        degree_score = 1.0   # meets or exceeds
    elif candidate_degree > 0:
        degree_score = 0.5   # has degree but lower level
    else:
        degree_score = 0.2   # no degree found in resume

    # Score field match
    field_score = 0.3   # default
    for field in field_keywords:
        if field in edu_lower and field in job_lower:
            field_score = 1.0
            break
        elif field in edu_lower:
            field_score = max(field_score, 0.6)

    return round((degree_score * 0.6 + field_score * 0.4), 3)


def build_explanation_record(
    job: dict,
    resume_skills: list,
    job_skills: list,
    semantic_score: float,    # 0-1, from FAISS
    experience_years: float,
    explanation_text: str = "",
    fuzzy_pairs: list = None,
    vector_score: float = None,
    edu_text: str = "",
    education_score: float = None,
) -> dict:
    """Build full explainability record with correct scores."""

    fuzzy_pairs  = fuzzy_pairs  or []
    vector_score = vector_score if vector_score is not None else semantic_score

    # Skill match
    skill_data = score_skill_match(resume_skills, job_skills)
    skill_sim  = skill_data["skill_match_score"]

    # Experience match (BUG FIX: 0 exp + 4yr req → 0.0 not 1.0)
    req_years = float(job.get("required_years", 0) or 0)
    exp_sim   = experience_match_score(experience_years, req_years)

    # Education score
    if education_score is not None:
        edu_sim = education_score / 100.0
    else:
        edu_sim = _calc_education_score(edu_text, job.get("description",""))

    # Final score — all 4 signals
    final = min(1.0, (
        config.WEIGHT_SEMANTIC  * semantic_score
        + config.WEIGHT_SKILL   * skill_sim
        + config.WEIGHT_EXP     * exp_sim
        + config.WEIGHT_EDUCATION * edu_sim
    )) * 100

    # Clean matched and missing skills for display
    matched_display = clean_skills_for_display(skill_data["matched_skills"])
    missing_display = clean_skills_for_display(skill_data["missing_skills"])

    return {
        # Scores
        "final_score":      round(final, 1),
        "semantic_score":   round(semantic_score * 100, 1),
        "vector_score":     round(vector_score * 100, 1),
        "skill_score":      round(skill_sim * 100, 1),
        "experience_score": round(exp_sim * 100, 1),
        "education_score":  round(edu_sim * 100, 1),
        "match_level":      _level(final),

        # Score breakdown (for academic transparency in UI)
        "score_breakdown": {
            "formula":   f"({round(semantic_score*100,1)}×{config.WEIGHT_SEMANTIC}) + ({round(skill_sim*100,1)}×{config.WEIGHT_SKILL}) + ({round(exp_sim*100,1)}×{config.WEIGHT_EXP}) + ({round(edu_sim*100,1)}×{config.WEIGHT_EDUCATION})",
            "semantic_contrib":   round(config.WEIGHT_SEMANTIC  * semantic_score * 100, 1),
            "skill_contrib":      round(config.WEIGHT_SKILL     * skill_sim * 100, 1),
            "exp_contrib":        round(config.WEIGHT_EXP       * exp_sim * 100, 1),
            "edu_contrib":        round(config.WEIGHT_EDUCATION * edu_sim * 100, 1),
        },

        # Skill breakdown
        "matched_skills": matched_display,
        "missing_skills": missing_display,
        "fuzzy_pairs":    fuzzy_pairs[:5],
        "total_resume_skills": len(resume_skills),
        "total_job_skills":    len(job_skills),

        # Experience breakdown
        "experience_years": experience_years,
        "required_years":   req_years,
        "experience_gap":   round(experience_years - req_years, 1),
        "seniority_note":   _seniority_note(experience_years,
                                            job.get("title",""), req_years),

        # Job
        "job":         job,
        "explanation": explanation_text,

        # Domain (pass-through)
        "domain_score":    0.0,
        "domain_mismatch": False,
    }


def attach_explainability(
    ranked_results: list,
    resume_skills: list,
    experience_years: float,
    edu_text: str = "",
) -> list:
    """Enrich all ranked results with full explainability data."""
    enriched = []
    for res in ranked_results:
        # Get semantic score correctly from ranking engine output
        v_score = res.get("vector_score", 0.0)
        sem_score = v_score if v_score > 0 else res.get("semantic_score", 0.0) / 100.0

        # Education score from ranking engine (already computed there)
        edu_score = res.get("education_score")   # may be None if not computed

        rec = build_explanation_record(
            job              = res["job"],
            resume_skills    = resume_skills,
            job_skills       = res.get("job_skills", []),
            semantic_score   = sem_score,
            experience_years = experience_years,
            explanation_text = res.get("explanation", ""),
            fuzzy_pairs      = res.get("fuzzy_pairs", []),
            vector_score     = v_score,
            edu_text         = edu_text,
            education_score  = edu_score,
        )

        # Pass through domain info from ranking engine
        rec["domain_score"]    = res.get("domain_score",    0.0)
        rec["domain_mismatch"] = res.get("domain_mismatch", False)
        rec["required_years"]  = res.get("required_years",  0)

        enriched.append(rec)
    return enriched
