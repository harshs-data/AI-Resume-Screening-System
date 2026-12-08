"""
app.py — Python ML Microservice
-------------------------------
Exposes the NLP, FAISS vector search, SerpAPI job fetching, 4-signal ranking,
and RAG/XAI pipeline as a lightweight JSON service for the Express.js backend.
"""
import json
import os
import threading
import time
import traceback
import uuid

from flask import Flask, jsonify, request
from werkzeug.utils import secure_filename

from resumeai import config
from resumeai.extraction.experience_extractor import extract_experience
from resumeai.extraction.resume_intelligence import (
    build_multisection_embedding,
    build_semantic_queries,
    detect_resume_domain,
    extract_career_intent,
)
from resumeai.extraction.resume_parser import extract_raw_text, split_sections
from resumeai.extraction.skill_extractor import extract_skills
from resumeai.ranking.explainability import attach_explainability
from resumeai.ranking.rag_engine import run_rag_pipeline
from resumeai.ranking.ranking_engine import rank_jobs
from resumeai.retrieval.embedding_engine import get_model
from resumeai.retrieval.job_fetcher import get_jobs_for_resume
from resumeai.retrieval.vector_store import get_resume_store, save_all_stores, store_resume
from resumeai.extraction.skill_extractor import _nlp
from resumeai.extraction.resume_intelligence import _get_matrix

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = config.UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_MB * 1024 * 1024

for d in [config.UPLOAD_FOLDER, config.VECTOR_STORE_DIR]:
    os.makedirs(d, exist_ok=True)

_models_ready = False


def _preload():
    """Preload SentenceTransformer, spaCy, and domain anchor embeddings at startup."""
    global _models_ready
    print("[ml] Loading models in background...")
    t0 = time.time()
    try:
        get_model()
        _nlp()
        _get_matrix()
        _models_ready = True
        print(f"[ml] Models ready in {round(time.time() - t0, 1)}s")
    except Exception as e:
        print(f"[ml] Model load error: {e}")


threading.Thread(target=_preload, daemon=True).start()


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in config.ALLOWED_EXTS


def _parse_countries(raw_countries) -> list[str]:
    if isinstance(raw_countries, list):
        cleaned = [str(c).strip() for c in raw_countries if str(c).strip()]
        return cleaned or ["India", "United States", "United Kingdom"]
    if isinstance(raw_countries, str) and raw_countries.strip():
        try:
            parsed = json.loads(raw_countries)
            if isinstance(parsed, list):
                cleaned = [str(c).strip() for c in parsed if str(c).strip()]
                if cleaned:
                    return cleaned
        except json.JSONDecodeError:
            cleaned = [c.strip() for c in raw_countries.split(",") if c.strip()]
            if cleaned:
                return cleaned
    return ["India", "United States", "United Kingdom"]


@app.route("/health", methods=["GET"])
@app.route("/api/status", methods=["GET"])
def api_status():
    return jsonify({
        "status": "ok",
        "models_ready": _models_ready,
        "resume_store": get_resume_store().size(),
        "countries": config.ALL_COUNTRIES,
    })


@app.route("/analyze", methods=["POST"])
def analyze():
    """
    Accept either:
      1) multipart/form-data with 'resume' file and optional 'countries'
      2) application/json with 'file_path' (existing saved CV) and optional 'countries'
    """
    temp_path = None
    target_path = None
    filename = None

    try:
        if request.is_json:
            body = request.get_json(silent=True) or {}
            file_path = body.get("file_path", "").strip()
            if not file_path or not os.path.isfile(file_path):
                return jsonify({"error": "Valid file_path is required."}), 400
            if not _allowed_file(file_path):
                return jsonify({"error": "PDF, DOCX or TXT only."}), 400
            target_path = file_path
            filename = os.path.basename(file_path)
            countries = _parse_countries(body.get("countries"))
        else:
            f = request.files.get("resume")
            if not f or not f.filename:
                return jsonify({"error": "No resume file provided."}), 400
            if not _allowed_file(f.filename):
                return jsonify({"error": "PDF, DOCX or TXT only."}), 400
            filename = secure_filename(f.filename)
            temp_path = os.path.join(config.UPLOAD_FOLDER, f"{uuid.uuid4().hex}_{filename}")
            f.save(temp_path)
            target_path = temp_path
            countries = _parse_countries(
                request.form.getlist("countries") or request.form.get("countries")
            )

        t0 = time.time()

        raw = extract_raw_text(target_path)
        if not raw.strip():
            return jsonify({"error": "Cannot extract readable text from resume."}), 400
        sections = split_sections(raw)

        skills = extract_skills(raw)
        exp = extract_experience(raw)
        yrs = exp["years"]

        emb = build_multisection_embedding(sections)
        domain = detect_resume_domain(emb)
        intent = extract_career_intent(sections, " ".join(skills[:8]))
        qs = build_semantic_queries(sections, skills, emb, yrs)
        edu = sections.get("education", "")

        store_resume(emb, {
            "filename": filename,
            "skills": skills,
            "experience_years": yrs,
            "domain": domain["domain_label"],
        })

        jobs = get_jobs_for_resume(skills, yrs, raw, qs, countries=countries)
        if not jobs:
            return jsonify({
                "error": "No jobs found. Check SERPAPI_KEY or try different countries."
            }), 404

        ranked = rank_jobs(jobs, emb, skills, yrs, raw, domain, edu_text=edu)[:config.TOP_K_JOBS]
        ranked = attach_explainability(ranked, skills, yrs, edu_text=edu)
        ranked = run_rag_pipeline(emb, skills, yrs, jobs, ranked, domain, intent)

        save_all_stores()
        total_time = round(time.time() - t0, 1)

        return jsonify({
            "filename": filename,
            "skills": skills,
            "experience": exp,
            "domain": {
                "domain_label": domain["domain_label"],
                "domain_score": round(float(domain["domain_score"]), 4),
            },
            "results": ranked,
            "total_jobs": len(jobs),
            "countries": countries,
            "processing_time": total_time,
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


if __name__ == "__main__":
    port = int(os.getenv("ML_PORT", "5001"))
    print("=" * 55)
    print(f"  ResumeAI Python ML Service on http://127.0.0.1:{port}")
    print("=" * 55)
    app.run(debug=False, host="0.0.0.0", port=port, threaded=True)
