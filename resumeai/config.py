import os
from dotenv import load_dotenv
load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# SerpAPI
SERPAPI_KEY = os.getenv("SERPAPI_KEY","2b20f1196cb5307438d3cf57985c63e4138042acc6729d0c42f8979fa6892880")
ALL_COUNTRIES = ["India","Pakistan","United States","United Kingdom","China","Germany","Italy","Turkey","United Arab Emirates"]
SERPAPI_LOCATIONS = ALL_COUNTRIES  # default; user picks subset at runtime

JOB_EXCLUDE_KEYWORDS = ["course","courses","training","bootcamp","certification",
    "certificate","e-learning","udemy","coursera","edx","tutorial","internship training"]

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY","")

# Embedding — MiniLM is fast (80MB), loads in ~5s
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
VECTOR_DIM      = 384

# FAISS
VECTOR_STORE_DIR  = os.path.join(BASE_DIR,"vector_stores")
RESUME_INDEX_PATH = os.path.join(VECTOR_STORE_DIR,"resume.faiss")
JOB_INDEX_PATH    = os.path.join(VECTOR_STORE_DIR,"jobs.faiss")
RESUME_META_PATH  = os.path.join(VECTOR_STORE_DIR,"resume_meta.pkl")
JOB_META_PATH     = os.path.join(VECTOR_STORE_DIR,"jobs_meta.pkl")
TOP_K_JOBS = 10

# Flask
UPLOAD_FOLDER  = os.path.join(BASE_DIR,"uploads")
USER_DATA_DIR  = os.path.join(BASE_DIR,"user_data")
MAX_CONTENT_MB = 16
ALLOWED_EXTS   = {"pdf","docx","txt"}
SECRET_KEY     = os.getenv("SECRET_KEY","fyp-secret-key-2024")

# ── PostgreSQL Database ───────────────────────────────────────
# Option 1: full URL (recommended)
# DATABASE_URL = postgresql://user:password@localhost:5432/resumeai_db
# Option 2: individual settings
DB_HOST     = os.getenv("DB_HOST",     "localhost")
DB_PORT     = int(os.getenv("DB_PORT", "5432"))
DB_NAME     = os.getenv("DB_NAME",     "resumeai_db")
DB_USER     = os.getenv("DB_USER",     "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DEBUG          = os.getenv("FLASK_DEBUG","true").lower()=="true"

# Ranking weights (sum = 1.0)
WEIGHT_SEMANTIC  = 0.40
WEIGHT_SKILL     = 0.30
WEIGHT_EXP       = 0.15
WEIGHT_EDUCATION = 0.15

SPACY_MODEL = "en_core_web_sm"
