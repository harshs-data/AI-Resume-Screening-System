"""
app.py [v12 FINAL]
SPEED FIX: Models preloaded in background thread at startup.
           First request will also be fast.
"""
import os, uuid, traceback, time, json, shutil, threading
from functools import wraps
from flask import (Flask, render_template, request, redirect,
                   url_for, flash, jsonify, session)
from werkzeug.utils import secure_filename
from resumeai import config
from resumeai.database import (init_db, create_user, verify_user, get_user,
                               get_user_by_email, set_reset_token, reset_password,
                               save_resume, get_resumes, save_result, get_results,
                               save_feedback, set_theme)

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config["UPLOAD_FOLDER"]      = config.UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_MB * 1024 * 1024

for d in [config.UPLOAD_FOLDER, config.VECTOR_STORE_DIR, config.USER_DATA_DIR]:
    os.makedirs(d, exist_ok=True)

_cache: dict = {}
_models_ready = False

# ══════════════════════════════════════════════════════
# SPEED FIX: Preload all models at startup
# ══════════════════════════════════════════════════════
def _preload():
    global _models_ready
    print("[startup] Loading models in background...")
    t0 = time.time()
    try:
        from resumeai.retrieval.embedding_engine import get_model
        get_model()                          # SentenceTransformer ~5s
        from resumeai.extraction.skill_extractor import _nlp
        _nlp()                               # spaCy ~3s
        from resumeai.extraction.resume_intelligence import _get_matrix
        _get_matrix()                        # domain anchors ~1s
        _models_ready = True
        print(f"[startup] ✅ Models ready in {round(time.time()-t0,1)}s — first request will be fast!")
    except Exception as e:
        print(f"[startup] Model load error: {e}")

threading.Thread(target=_preload, daemon=True).start()

# ──────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if "uid" not in session:
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        return f(*a, **kw)
    return dec

def cur_user():
    if "uid" in session: return get_user(session["uid"])
    return None

@app.context_processor
def inject():
    return {"current_user": cur_user(), "models_ready": _models_ready}

def _ok(fn):
    return "." in fn and fn.rsplit(".",1)[1].lower() in config.ALLOWED_EXTS

# ══════════════════════════════════════════════════════
# AUTH
# ══════════════════════════════════════════════════════
@app.route("/register", methods=["GET","POST"])
def register():
    if "uid" in session: return redirect(url_for("dashboard"))
    if request.method == "POST":
        name=request.form.get("name","").strip()
        email=request.form.get("email","").strip()
        pw=request.form.get("password","")
        pw2=request.form.get("password2","")
        if not name or not email or not pw:
            flash("All fields required.","danger")
        elif pw != pw2:
            flash("Passwords do not match.","danger")
        elif len(pw) < 6:
            flash("Password must be at least 6 characters.","danger")
        else:
            ok, msg = create_user(name, email, pw)
            flash(msg, "success" if ok else "danger")
            if ok: return redirect(url_for("login"))
    return render_template("auth/register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if "uid" in session: return redirect(url_for("dashboard"))
    if request.method == "POST":
        u = verify_user(request.form.get("email",""), request.form.get("password",""))
        if u:
            session["uid"]   = u["id"]
            session["uname"] = u["name"]
            session["theme"] = u.get("theme","light")
            flash(f"Welcome back, {u['name']}! 👋","success")
            return redirect(url_for("dashboard"))
        flash("Wrong email or password.","danger")
    return render_template("auth/login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.","info")
    return redirect(url_for("login"))

@app.route("/forgot-password", methods=["GET","POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email","")
        u = get_user_by_email(email)
        if u:
            token = set_reset_token(email)
            link  = url_for("reset_pw", token=token, _external=True)
            flash(f"Reset link (share this): {link}","info")
        else:
            flash("Email not found.","danger")
    return render_template("auth/forgot_password.html")

@app.route("/reset-password/<token>", methods=["GET","POST"])
def reset_pw(token):
    if request.method == "POST":
        pw=request.form.get("password",""); pw2=request.form.get("password2","")
        if pw != pw2: flash("Passwords do not match.","danger")
        elif len(pw) < 6: flash("Min 6 characters.","danger")
        else:
            ok, msg = reset_password(token, pw)
            flash(msg, "success" if ok else "danger")
            if ok: return redirect(url_for("login"))
    return render_template("auth/reset_password.html", token=token)

# ══════════════════════════════════════════════════════
# MAIN PAGES
# ══════════════════════════════════════════════════════
@app.route("/")
def home():
    return render_template("home.html")

@app.route("/dashboard")
@login_required
def dashboard():
    u = cur_user()
    return render_template("dashboard.html", user=u,
        resumes=get_resumes(session["uid"]),
        results=get_results(session["uid"], 5))

@app.route("/upload")
@login_required
def upload():
    return render_template("upload.html",
        resumes=get_resumes(session["uid"]),
        countries=config.ALL_COUNTRIES,
        models_ready=_models_ready)

@app.route("/process", methods=["POST"])
@login_required
def process():
    f = request.files.get("resume")
    if not f or not f.filename:
        flash("No file selected.","danger"); return redirect(url_for("upload"))
    if not _ok(f.filename):
        flash("PDF, DOCX or TXT only.","danger"); return redirect(url_for("upload"))

    selected = request.form.getlist("countries") or ["United States","United Kingdom"]
    uid  = session["uid"]
    fn   = secure_filename(f.filename)
    path = os.path.join(config.UPLOAD_FOLDER, f"{uuid.uuid4().hex}_{fn}")
    f.save(path)

    # Save CV for user
    udir = os.path.join(config.USER_DATA_DIR, str(uid))
    os.makedirs(udir, exist_ok=True)
    stored = os.path.join(udir, fn)
    shutil.copy(path, stored)
    res_db_id = save_resume(uid, fn, stored)

    rid = uuid.uuid4().hex
    _cache[rid] = {"status":"processing","filename":fn}

    try:
        T = time.time()

        from resumeai.extraction.resume_parser import extract_raw_text, split_sections
        raw = extract_raw_text(path)
        if not raw.strip():
            flash("Cannot read file.","danger"); return redirect(url_for("upload"))
        sections = split_sections(raw)
        print(f"[app] Parse {round(time.time()-T,1)}s")

        from resumeai.extraction.skill_extractor import extract_skills
        skills = extract_skills(raw)

        from resumeai.extraction.experience_extractor import extract_experience
        exp = extract_experience(raw); yrs = exp["years"]
        print(f"[app] Skills:{len(skills)} Exp:{yrs}y  {round(time.time()-T,1)}s")

        from resumeai.extraction.resume_intelligence import (build_multisection_embedding,
            detect_resume_domain, extract_career_intent, build_semantic_queries)
        emb    = build_multisection_embedding(sections)
        domain = detect_resume_domain(emb)
        intent = extract_career_intent(sections, " ".join(skills[:8]))
        qs     = build_semantic_queries(sections, skills, emb, yrs)
        edu    = sections.get("education","")
        print(f"[app] Domain:{domain['domain_label']}  {round(time.time()-T,1)}s")

        from resumeai.retrieval.vector_store import store_resume, save_all_stores
        store_resume(emb,{"filename":fn,"skills":skills,
                          "experience_years":yrs,"domain":domain["domain_label"]})

        from resumeai.retrieval.job_fetcher import get_jobs_for_resume
        jobs = get_jobs_for_resume(skills, yrs, raw, qs, countries=selected)
        if not jobs:
            flash("No jobs found. Check SERPAPI_KEY or try different countries.","danger")
            return redirect(url_for("upload"))
        print(f"[app] Jobs:{len(jobs)}  {round(time.time()-T,1)}s")

        from resumeai.ranking.ranking_engine import rank_jobs
        ranked = rank_jobs(jobs, emb, skills, yrs, raw, domain, edu_text=edu)[:10]

        from resumeai.ranking.explainability import attach_explainability
        ranked = attach_explainability(ranked, skills, yrs, edu_text=edu)

        from resumeai.ranking.rag_engine import run_rag_pipeline
        ranked = run_rag_pipeline(emb, skills, yrs, jobs, ranked, domain, intent)

        save_all_stores()
        total = round(time.time()-T,1)
        print(f"[app] ✅ Done in {total}s")

        top = ranked[0]["final_score"] if ranked else 0
        db_rid = save_result(uid, res_db_id, ranked, selected, len(jobs), top, domain["domain_label"])

        _cache[rid] = {
            "status":"done","filename":fn,"experience":exp,"domain":domain,
            "results":ranked,"total_jobs":len(jobs),"countries":selected,
            "total_countries":len(selected),"processing_time":total,"db_result_id":db_rid,
        }
        return redirect(url_for("results", result_id=rid))

    except Exception as e:
        traceback.print_exc()
        flash(f"Error: {e}","danger")
        _cache.pop(rid,None)
        return redirect(url_for("upload"))
    finally:
        if os.path.exists(path): os.remove(path)

@app.route("/processing/<rid>")
@login_required
def processing(rid):
    if _cache.get(rid,{}).get("status")=="done":
        return redirect(url_for("results",result_id=rid))
    return render_template("processing.html", result_id=rid)

@app.route("/results/<result_id>")
@login_required
def results(result_id):
    data = _cache.get(result_id)
    if not data or data.get("status")!="done":
        flash("Session expired. Upload again.","warning")
        return redirect(url_for("upload"))
    return render_template("results.html", data=data, result_id=result_id)

@app.route("/history")
@login_required
def history():
    return render_template("history.html", results=get_results(session["uid"],20))

@app.route("/feedback", methods=["POST"])
@login_required
def feedback():
    save_feedback(session["uid"], request.form.get("result_id"),
                  request.form.get("job_title",""),
                  int(request.form.get("rating",3)),
                  request.form.get("comment",""))
    flash("Thank you for your feedback! ⭐","success")
    return redirect(request.referrer or url_for("dashboard"))

@app.route("/toggle-theme", methods=["POST"])
@login_required
def toggle_theme():
    t = "dark" if session.get("theme","light")=="light" else "light"
    session["theme"] = t
    set_theme(session["uid"], t)
    return jsonify({"theme":t})

@app.route("/api/status")
def api_status():
    from resumeai.retrieval.vector_store import get_resume_store
    return jsonify({"status":"ok","version":"12.0","models_ready":_models_ready,
                    "resume_store":get_resume_store().size()})

if __name__ == "__main__":
    print("="*55)
    print("  ResumeAI FYP v12")
    print("  Open: http://127.0.0.1:5000")
    print("  Models loading in background — first request fast!")
    print("="*55)
    app.run(debug=False, host="0.0.0.0", port=5000, threaded=True)
