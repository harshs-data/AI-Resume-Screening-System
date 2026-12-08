"""
embedding_engine.py [v10 — SINGLE MODEL, BATCH ONLY]
------------------------------------------------------
ONE model instance loaded ONCE at startup.
All calls go through embed_batch() — never one-by-one.
"""
import numpy as np
from sentence_transformers import SentenceTransformer
from resumeai import config

_MODEL: SentenceTransformer | None = None

def get_model() -> SentenceTransformer:
    global _MODEL
    if _MODEL is None:
        print("[embedding] Loading model…")
        _MODEL = SentenceTransformer(config.EMBEDDING_MODEL)
        print("[embedding] Model ready.")
    return _MODEL

def _norm(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return (v / n).astype("float32") if n > 0 else v.astype("float32")

def embed_text(text: str) -> np.ndarray:
    """Embed single string. Use embed_batch() for multiple."""
    return _norm(get_model().encode(text, convert_to_numpy=True))

def embed_batch(texts: list[str], batch_size: int = 64) -> np.ndarray:
    """
    Embed list of strings in ONE model call.
    Always use this for multiple texts — much faster than looping embed_text().
    """
    if not texts:
        return np.zeros((0, config.VECTOR_DIM), dtype="float32")
    vecs = get_model().encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=False,
        convert_to_numpy=True,
    ).astype("float32")
    # L2 normalise each row
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return (vecs / norms).astype("float32")

def build_resume_embedding(resume_text: str, skills: list[str]) -> np.ndarray:
    """
    Single composite resume embedding.
    70% full text + 30% skills string — one batch call.
    """
    skills_str = ", ".join(skills) if skills else ""
    texts      = [resume_text[:2000], skills_str] if skills_str else [resume_text[:2000]]
    embs       = embed_batch(texts)
    if len(embs) == 2:
        composite = 0.70 * embs[0] + 0.30 * embs[1]
    else:
        composite = embs[0]
    return _norm(composite)

def build_job_embeddings_batch(jobs: list[dict]) -> np.ndarray:
    """
    Embed ALL jobs in ONE model call.
    Combines title (3x weight) + description for each job.
    Returns shape (N, VECTOR_DIM).
    """
    texts = []
    for job in jobs:
        title = job.get("title", "")
        desc  = (job.get("description", "") or "")[:500]
        texts.append(f"{title} {title} {title} {desc}")
    return embed_batch(texts)
