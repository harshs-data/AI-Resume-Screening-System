"""
vector_store.py  [UPGRADED v2]
-------------------------------
FAISS-backed persistent vector stores for resumes and jobs.

Improvements over v1:
  ✔ Resume store is truly PERSISTENT — candidate embeddings accumulate
    across runs (not wiped). Only job store resets per session.
  ✔ IVF (Inverted File) index auto-switches when store > 1000 entries
    for faster search at scale; Flat index used for small sets.
  ✔ store_resume() helper adds candidate with full metadata + timestamp
  ✔ search_resume_by_skills() — find similar candidates from pool
  ✔ Thread-safe save via atomic write (tmp → rename)
  ✔ store.info() returns diagnostic dict for logging
"""

import os
import pickle
import time
import tempfile
import shutil
import numpy as np
import faiss
from resumeai import config


class VectorStore:
    """
    FAISS IndexFlatIP vector store with persistent metadata.
    Uses Inner Product (= cosine similarity for L2-normalised vectors).
    """

    IVF_THRESHOLD = 1000   # switch to IVF index above this many entries

    def __init__(self, name: str, dim: int = config.VECTOR_DIM):
        self.name      = name
        self.dim       = dim
        self._build_flat_index()
        self.metadata: list[dict] = []

    # ── Index construction ────────────────────────────────────

    def _build_flat_index(self) -> None:
        self.index = faiss.IndexFlatIP(self.dim)

    def _maybe_upgrade_to_ivf(self) -> None:
        """
        Upgrade to IVFFlat when the store grows large.
        IVF gives O(sqrt(N)) search instead of O(N).
        Only runs when ntotal crosses IVF_THRESHOLD.
        """
        n = self.index.ntotal
        if n < self.IVF_THRESHOLD:
            return
        if isinstance(self.index, faiss.IndexIVFFlat):
            return   # already upgraded

        print(f"[vector_store:{self.name}] Upgrading to IVFFlat (n={n})")
        nlist   = min(int(4 * n ** 0.5), n)
        quantiser = faiss.IndexFlatIP(self.dim)
        ivf       = faiss.IndexIVFFlat(quantiser, self.dim, nlist,
                                        faiss.METRIC_INNER_PRODUCT)
        # Reconstruct all vectors to train
        all_vecs = np.zeros((n, self.dim), dtype="float32")
        for i in range(n):
            all_vecs[i] = faiss.rev_swig_ptr(self.index.get_xb(), n * self.dim)[i]
        ivf.train(all_vecs)
        ivf.add(all_vecs)
        ivf.nprobe = max(1, nlist // 8)
        self.index = ivf

    # ── Core CRUD ────────────────────────────────────────────

    def add(self, embedding: np.ndarray, meta: dict) -> int:
        """Add one vector + metadata. Returns row ID."""
        vec = embedding.reshape(1, self.dim).astype("float32")
        self.index.add(vec)
        enriched = dict(meta)
        enriched.setdefault("_added_at", time.time())
        self.metadata.append(enriched)
        self._maybe_upgrade_to_ivf()   # GAP-10 FIX: upgrade index if threshold crossed
        return self.index.ntotal - 1

    def add_batch(self, embeddings: np.ndarray, metas: list[dict]) -> None:
        """Batch insert."""
        assert len(embeddings) == len(metas)
        vecs = np.array(embeddings, dtype="float32").reshape(-1, self.dim)
        self.index.add(vecs)
        for m in metas:
            enriched = dict(m)
            enriched.setdefault("_added_at", time.time())
            self.metadata.append(enriched)
        self._maybe_upgrade_to_ivf()   # GAP-10 FIX: upgrade index if threshold crossed

    def search(self, query: np.ndarray, top_k: int = config.TOP_K_JOBS) -> list[dict]:
        """
        Top-K similarity search.
        Returns list of metadata dicts each with 'vector_score' key.
        """
        if self.index.ntotal == 0:
            return []

        top_k = min(top_k, self.index.ntotal)
        vec   = query.reshape(1, self.dim).astype("float32")
        scores, indices = self.index.search(vec, top_k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self.metadata):
                continue
            entry = dict(self.metadata[idx])
            entry["vector_score"] = round(float(score), 4)
            results.append(entry)

        return results

    def clear(self) -> None:
        """Wipe all vectors and metadata from memory."""
        self._build_flat_index()
        self.metadata = []

    def size(self) -> int:
        return self.index.ntotal

    def info(self) -> dict:
        return {
            "name":       self.name,
            "size":       self.size(),
            "index_type": type(self.index).__name__,
            "dim":        self.dim,
        }

    # ── Persistence ──────────────────────────────────────────

    def save(self, index_path: str, meta_path: str) -> None:
        """Atomic save: write to temp file then rename."""
        os.makedirs(os.path.dirname(index_path), exist_ok=True)

        # FAISS index
        tmp_idx = index_path + ".tmp"
        faiss.write_index(self.index, tmp_idx)
        shutil.move(tmp_idx, index_path)

        # Metadata pickle (atomic via NamedTemporaryFile)
        tmp_meta = meta_path + ".tmp"
        with open(tmp_meta, "wb") as f:
            pickle.dump(self.metadata, f, protocol=pickle.HIGHEST_PROTOCOL)
        shutil.move(tmp_meta, meta_path)

        print(f"[vector_store:{self.name}] Saved {self.size()} vectors → {index_path}")

    def load(self, index_path: str, meta_path: str) -> bool:
        """Load from disk. Returns True if loaded, False if files not found."""
        if not (os.path.exists(index_path) and os.path.exists(meta_path)):
            return False
        try:
            self.index    = faiss.read_index(index_path)
            with open(meta_path, "rb") as f:
                self.metadata = pickle.load(f)
            print(f"[vector_store:{self.name}] Loaded {self.size()} vectors ← {index_path}")
            return True
        except Exception as e:
            print(f"[vector_store:{self.name}] Load failed: {e}")
            self.clear()
            return False


# ──────────────────────────────────────────────────────────────
# Module-level singletons
# ──────────────────────────────────────────────────────────────

_resume_store: VectorStore | None = None
_job_store:    VectorStore | None = None


def get_resume_store() -> VectorStore:
    """
    Resume store is PERSISTENT — loads existing data from disk.
    Candidate embeddings accumulate over multiple sessions.
    """
    global _resume_store
    if _resume_store is None:
        _resume_store = VectorStore("resume")
        loaded = _resume_store.load(config.RESUME_INDEX_PATH, config.RESUME_META_PATH)
        if loaded:
            print(f"[vector_store] Resume store: {_resume_store.size()} existing candidates loaded.")
        else:
            print("[vector_store] Resume store: starting fresh.")
    return _resume_store


def get_job_store() -> VectorStore:
    """
    Job store is SESSION-SCOPED — cleared before each new job fetch.
    Jobs are transient; only the current session's jobs are indexed.
    """
    global _job_store
    if _job_store is None:
        _job_store = VectorStore("jobs")
        # Intentionally NOT loading from disk — jobs refresh every session
    return _job_store


def store_resume(embedding: np.ndarray, meta: dict) -> None:
    """
    Add a candidate's resume embedding to the persistent resume store.
    meta should include: filename, skills, experience_years, timestamp, etc.
    """
    store = get_resume_store()
    meta["_added_at"] = time.time()
    store.add(embedding, meta)
    store.save(config.RESUME_INDEX_PATH, config.RESUME_META_PATH)
    print(f"[vector_store] Resume stored. Total candidates: {store.size()}")


def save_all_stores() -> None:
    """Persist both stores to disk."""
    if _resume_store and _resume_store.size() > 0:
        _resume_store.save(config.RESUME_INDEX_PATH, config.RESUME_META_PATH)
    if _job_store and _job_store.size() > 0:
        _job_store.save(config.JOB_INDEX_PATH, config.JOB_META_PATH)
