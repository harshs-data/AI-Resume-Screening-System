"""
rag_engine.py [v11 — INSTANT]
"""
import re, requests, numpy as np
from resumeai import config
from resumeai.retrieval.vector_store import get_job_store
from resumeai.retrieval.embedding_engine import build_job_embeddings_batch

def index_jobs_into_store(jobs, job_store): pass  # done in ranking_engine
def retrieve_top_jobs(emb, store, top_k=config.TOP_K_JOBS):
    return store.search(emb, top_k=top_k)

def _explain(job, matched, missing, score, exp, mismatch, domain):
    j = f"{job.get('title','')} at {job.get('company','')}"
    lv = "Strong" if score>=75 else "Good" if score>=55 else "Partial" if score>=35 else "Low"
    parts = [f"{lv} match ({score}%) for {j}."]
    if mismatch:
        parts.append(f"Note: Resume domain is '{domain}' — this job is in a different field.")
    if matched: parts.append(f"Your matching skills: {', '.join(matched[:5])}.")
    if missing: parts.append(f"Skills to develop: {', '.join(missing[:4])}.")
    m = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
                  job.get("description",""), re.IGNORECASE)
    if m:
        req = float(m.group(1))
        parts.append(f"Your {exp}y experience {'meets' if exp>=req else 'is below'} the {req}y requirement.")
    return " ".join(parts)

def run_rag_pipeline(resume_emb, resume_skills, exp_years, jobs,
                     ranked, resume_domain=None, intent_text=""):
    domain = resume_domain.get("domain_label","") if resume_domain else ""
    for r in ranked:
        r["explanation"] = _explain(
            r["job"], r.get("matched_skills",[]), r.get("missing_skills",[]),
            r.get("final_score",0), exp_years, r.get("domain_mismatch",False), domain)
        r["vector_score"] = r.get("vector_score",0.0)
    return ranked
