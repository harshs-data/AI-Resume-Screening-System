# ResumeAI — AI Resume Screening System (FYP v14)
### PostgreSQL + Flask + FAISS + SerpAPI Google Jobs

---

## ⚡ Quick Setup (5 steps)

### Step 1 — Install packages
```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### Step 2 — Create PostgreSQL database
Open pgAdmin or psql and run:
```sql
CREATE DATABASE resumeai_db;
```
That's it — tables are created automatically when app runs.

### Step 3 — Configure .env
```bash
cp .env.example .env
```
Open `.env` and set your PostgreSQL password:
```
DB_PASSWORD=your_actual_postgres_password
```
Everything else can stay as-is for local development.

### Step 4 — Run
```bash
python app.py
```

### Step 5 — Open browser
```
http://127.0.0.1:5000
```
Register a new account → Upload resume → Get job recommendations!

---

## 🗄 Database Password

The database password is whatever you set in PostgreSQL when you installed it.

If you forgot your PostgreSQL password:
- Windows: Open pgAdmin → right-click postgres user → Change password
- Set a new password and put it in `.env` as `DB_PASSWORD=newpassword`

Default PostgreSQL password on most installations: `postgres` or `admin` or blank.

---

## ✅ All Features

| Feature | Description |
|---------|-------------|
| Register | Create account with name, email, password |
| Login | Email + password authentication |
| Forgot Password | Get reset link |
| Reset Password | Set new password via token |
| Logout | Clear session |
| Dark/Light Mode | Toggle per user, saved in DB |
| Upload Resume | PDF, DOCX, TXT supported |
| Country Filter | 8 countries: Pakistan, USA, UK, China, Germany, Italy, Turkey, UAE |
| Job Sources | Indeed, LinkedIn, Glassdoor via SerpAPI Google Jobs |
| 4-Signal Ranking | Semantic 40% + Skills 30% + Experience 15% + Education 15% |
| Missing Skills | Filtered clean list — only genuine tech skills shown |
| AI Explanation | RAG-generated explanation per job |
| Analysis History | All past analyses saved per user |
| Feedback | Star rating + comment per analysis |
| CV Storage | Resume saved per user for re-use |
| Model Preload | Models load at startup — first request is fast |

---

## 📊 Scoring Formula

```
Final Score = (Semantic × 0.40) + (Skills × 0.30) + (Experience × 0.15) + (Education × 0.15)
```

- **Semantic**: FAISS vector cosine similarity between resume and job
- **Skills**: NLP-extracted skill overlap (exact + fuzzy matching)
- **Experience**: Candidate years vs job requirement (fresh grad = 0% if job needs exp)
- **Education**: Degree level + field of study match

---

## 🚀 Speed

| Run | Time |
|-----|------|
| First time (model loads) | ~30-40 seconds |
| After first request | ~20-25 seconds |
| SerpAPI fetch (network) | ~15-20 seconds (unavoidable) |

Models preload in background thread at startup — first user request is also fast.

---

## 📁 File Structure

```
app.py                                    ← MAIN FILE — run this (`python app.py`)
requirements.txt                          ← Python dependencies
.env.example                              ← Environment variable template

resumeai/
  config.py                               ← All settings, paths, and weights
  database.py                             ← PostgreSQL queries (psycopg2)
  extraction/
    resume_parser.py                      ← PDF/DOCX/TXT text extraction
    skill_extractor.py                    ← spaCy NLP + skills filter
    experience_extractor.py               ← Work experience detection (all formats)
    resume_intelligence.py                ← Domain detection + query generation
  retrieval/
    embedding_engine.py                   ← SentenceTransformer embeddings
    vector_store.py                       ← FAISS persistence
    query_builder.py                      ← Smart query generation (no garbage)
    job_fetcher.py                        ← SerpAPI Google Jobs integration
  ranking/
    ranking_engine.py                     ← FAISS + 4-signal ranking
    explainability.py                     ← XAI output with all scores
    rag_engine.py                         ← RAG explanation generation

scripts/
  accuracy_checker.py                     ← Test accuracy of system (`python scripts/accuracy_checker.py`)
  test_serpapi.py                         ← Test SerpAPI connection (`python scripts/test_serpapi.py`)

docs/
  FILE.md                                 ← Major project report blueprint
  BLAST_Major_Project_Report_Edited1.docx ← Reference report template
```

---

## 🔧 Troubleshooting

| Problem | Fix |
|---------|-----|
| `psycopg2 error` | Run: `pip install psycopg2-binary` |
| `can't connect to database` | Check DB_PASSWORD in .env |
| `No module named spacy` | Run: `pip install spacy` then `python -m spacy download en_core_web_sm` |
| `No jobs found` | Run `python scripts/test_serpapi.py` to check API |
| `Slow first run` | Normal — models loading. Subsequent runs are faster |
"# AI-Resume-Screening-System" 
"# AI-Resume-Screening-System" 
