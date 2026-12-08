"""
resume_intelligence.py [v11 — MINIMAL & FAST]
"""
import re, numpy as np
from resumeai import config

_ANCHORS = {
    "Software Engineering":  "software engineer python java backend API REST programming",
    "Data Analytics":        "data analyst SQL Excel Power BI dashboard business intelligence",
    "AI/ML Engineering":     "machine learning deep learning TensorFlow PyTorch neural network NLP",
    "Frontend Development":  "frontend React JavaScript HTML CSS UI UX web Vue Angular",
    "DevOps/Cloud":          "DevOps AWS Docker Kubernetes CI/CD cloud infrastructure",
    "Mobile Development":    "Android iOS Flutter React Native mobile Swift Kotlin",
    "Data Science":          "data science statistics Python pandas visualization predictive modeling",
    "Cybersecurity":         "cybersecurity network security penetration testing firewall",
}

_labels = list(_ANCHORS.keys())
_matrix: np.ndarray | None = None

def _get_matrix():
    global _matrix
    if _matrix is None:
        from resumeai.retrieval.embedding_engine import embed_batch
        _matrix = embed_batch(list(_ANCHORS.values()))
    return _matrix

def detect_resume_domain(resume_emb, intent_text=""):
    m    = _get_matrix()
    sims = (m @ resume_emb).astype(float)
    i    = int(sims.argmax())
    return {"domain_label": _labels[i], "domain_score": float(sims[i]),
            "domain_embedding": m[i]}

def domain_consistency_score(domain_emb, job_emb):
    return float(np.clip(np.dot(domain_emb, job_emb), 0, 1))

def extract_career_intent(sections, skills_text=""):
    parts = []
    for k in ("summary","bio","experience"):
        t = sections.get(k,"").strip()
        if t: parts.append(t[:200])
    if skills_text: parts.append(skills_text[:100])
    return " ".join(parts)[:400]

def build_multisection_embedding(sections):
    from resumeai.retrieval.embedding_engine import embed_batch, _norm
    weights = [("summary",0.35),("experience",0.30),("skills",0.25),("projects",0.10)]
    texts, wts = [], []
    for sec, w in weights:
        t = sections.get(sec,"").strip()
        if len(t) > 20:
            texts.append(t[:800]); wts.append(w)
    if not texts:
        t = sections.get("full_text","")[:2000]
        return embed_batch([t])[0] if t else np.zeros(config.VECTOR_DIM, dtype="float32")
    embs = embed_batch(texts)
    fusion = sum(w * e for w, e in zip(wts, embs))
    return _norm(fusion)

def build_semantic_queries(sections, skills, resume_embedding, experience_years=0):
    domain = detect_resume_domain(resume_embedding)
    label  = domain["domain_label"].lower()
    clean  = [s for s in skills if len(s)>3 and not re.search(r'\d{4,}|@',s)]
    single = [s for s in clean if len(s.split())==1]
    prefix = "senior " if experience_years>=7 else "lead " if experience_years>=5 else ""
    queries = []
    if label:             queries.append(prefix + label)
    if single:            queries.append(prefix + single[0] + " " + label.split("/")[0])
    if len(single) >= 2:  queries.append(prefix + single[0] + " " + single[1])
    seen, out = set(), []
    for q in queries:
        q = q.strip().lower()
        if q and q not in seen and len(q)>3 and not re.search(r'\d{5,}',q):
            seen.add(q); out.append(q)
    print(f"[intel] Domain:{domain['domain_label']} Queries:{out[:2]}")
    return out or ["software developer"]
