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
    lv = "Strong" if score >= 75 else "Good" if score >= 55 else "Partial" if score >= 35 else "Low"
    summary = f"{lv} fit ({round(score)}%)"
    if matched:
        summary += f" backed by {', '.join(matched[:3])}"
    summary += "."

    notes = []
    if missing:
        notes.append(f"add {', '.join(missing[:2])} to strengthen fit")
    m = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
                  job.get("description", ""), re.IGNORECASE)
    if m:
        req = float(m.group(1))
        notes.append(f"experience ({exp}y) {'meets' if exp >= req else 'trails'} {req}y ask")
    if mismatch and domain:
        notes.append(f"outside your {domain} focus")

    if notes:
        joined = "; ".join(notes)
        summary += " " + joined[0].upper() + joined[1:] + "."
    return summary

def run_rag_pipeline(resume_emb, resume_skills, exp_years, jobs,
                     ranked, resume_domain=None, intent_text=""):
    domain = resume_domain.get("domain_label","") if resume_domain else ""
    for r in ranked:
        r["explanation"] = _explain(
            r["job"], r.get("matched_skills",[]), r.get("missing_skills",[]),
            r.get("final_score",0), exp_years, r.get("domain_mismatch",False), domain)
        r["vector_score"] = r.get("vector_score",0.0)
    return ranked
