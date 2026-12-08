"""
database.py [PostgreSQL version]
----------------------------------
SQLite → PostgreSQL migration.

Key differences from SQLite:
  - Uses psycopg2 instead of sqlite3
  - Placeholders: ? → %s
  - AUTO_INCREMENT → SERIAL
  - executescript() → separate execute() calls
  - Connection from DATABASE_URL env variable
  - Connection pooling via simple context manager
"""

import hashlib
import secrets
import json
import os
import psycopg2
import psycopg2.extras
from contextlib import contextmanager
from resumeai import config


# ──────────────────────────────────────────────────────────────
# Connection
# ──────────────────────────────────────────────────────────────

def _get_conn():
    """
    Create a new PostgreSQL connection.
    Uses DATABASE_URL from env if available,
    otherwise uses individual config values.
    """
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        # Format: postgresql://user:password@host:port/dbname
        conn = psycopg2.connect(db_url)
    else:
        conn = psycopg2.connect(
            host     = os.getenv("DB_HOST",     "localhost"),
            port     = int(os.getenv("DB_PORT", "5432")),
            dbname   = os.getenv("DB_NAME",     "resumeai_db"),
            user     = os.getenv("DB_USER",     "postgres"),
            password = os.getenv("DB_PASSWORD", ""),
        )
    conn.autocommit = False
    return conn


@contextmanager
def get_db():
    """Context manager — auto commit/rollback/close."""
    conn = _get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _fetchone(cur):
    """Return one row as dict or None."""
    row = cur.fetchone()
    if row is None:
        return None
    cols = [desc[0] for desc in cur.description]
    return dict(zip(cols, row))


def _fetchall(cur):
    """Return all rows as list of dicts."""
    cols = [desc[0] for desc in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


# ──────────────────────────────────────────────────────────────
# Table creation
# ──────────────────────────────────────────────────────────────

def init_db():
    """Create all tables if they do not exist."""
    with get_db() as conn:
        cur = conn.cursor()

        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id           SERIAL PRIMARY KEY,
                name         VARCHAR(255) NOT NULL,
                email        VARCHAR(255) UNIQUE NOT NULL,
                password     VARCHAR(255) NOT NULL,
                reset_token  VARCHAR(255),
                theme        VARCHAR(20)  DEFAULT 'light',
                created_at   TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_resumes (
                id          SERIAL PRIMARY KEY,
                user_id     INTEGER      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                filename    VARCHAR(500) NOT NULL,
                filepath    TEXT         NOT NULL,
                uploaded_at TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_results (
                id          SERIAL PRIMARY KEY,
                user_id     INTEGER      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                resume_id   INTEGER,
                result_json TEXT,
                countries   TEXT,
                total_jobs  INTEGER,
                top_score   REAL,
                domain      VARCHAR(255),
                created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_feedback (
                id         SERIAL PRIMARY KEY,
                user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
                result_id  INTEGER,
                job_title  VARCHAR(500),
                rating     SMALLINT,
                comment    TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Indexes for performance
        cur.execute("CREATE INDEX IF NOT EXISTS idx_users_email     ON users(email)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_resumes_user    ON user_resumes(user_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_results_user    ON user_results(user_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_feedback_user   ON user_feedback(user_id)")

    print("[database] PostgreSQL tables ready.")


# ──────────────────────────────────────────────────────────────
# Password helper
# ──────────────────────────────────────────────────────────────

def _hash(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


# ──────────────────────────────────────────────────────────────
# User management
# ──────────────────────────────────────────────────────────────

def create_user(name: str, email: str, pw: str):
    """Register new user. Returns (True, msg) or (False, error)."""
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO users(name, email, password) VALUES(%s, %s, %s)",
                (name.strip(), email.lower().strip(), _hash(pw))
            )
        return True, "Account created! Please login."
    except psycopg2.errors.UniqueViolation:
        return False, "Email already registered. Please login."
    except Exception as e:
        return False, f"Registration error: {e}"


def verify_user(email: str, pw: str):
    """Check credentials. Returns user dict or None."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM users WHERE email=%s AND password=%s",
            (email.lower().strip(), _hash(pw))
        )
        return _fetchone(cur)


def get_user(uid: int):
    """Get user by ID."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE id=%s", (uid,))
        return _fetchone(cur)


def get_user_by_email(email: str):
    """Get user by email."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE email=%s", (email.lower().strip(),))
        return _fetchone(cur)


def set_reset_token(email: str) -> str:
    """Generate and store password reset token. Returns token."""
    token = secrets.token_urlsafe(32)
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE users SET reset_token=%s WHERE email=%s",
            (token, email.lower().strip())
        )
    return token


def reset_password(token: str, new_pw: str):
    """Reset password using token. Returns (True, msg) or (False, error)."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id FROM users WHERE reset_token=%s", (token,))
        row = _fetchone(cur)
        if not row:
            return False, "Invalid or expired reset link."
        cur.execute(
            "UPDATE users SET password=%s, reset_token=NULL WHERE id=%s",
            (_hash(new_pw), row["id"])
        )
    return True, "Password reset successfully!"


def set_theme(user_id: int, theme: str):
    """Save user's preferred theme (light/dark)."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("UPDATE users SET theme=%s WHERE id=%s", (theme, user_id))


# ──────────────────────────────────────────────────────────────
# Resume management
# ──────────────────────────────────────────────────────────────

def save_resume(user_id: int, filename: str, filepath: str) -> int:
    """Save uploaded resume record. Returns new resume ID."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO user_resumes(user_id, filename, filepath) VALUES(%s, %s, %s) RETURNING id",
            (user_id, filename, filepath)
        )
        return cur.fetchone()[0]


def get_resumes(user_id: int) -> list:
    """Get all resumes for a user, newest first."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM user_resumes WHERE user_id=%s ORDER BY uploaded_at DESC",
            (user_id,)
        )
        return _fetchall(cur)


# ──────────────────────────────────────────────────────────────
# Results management
# ──────────────────────────────────────────────────────────────

def save_result(user_id: int, resume_id: int, results: list,
                countries: list, total: int, top: float, domain: str) -> int:
    """Save analysis result. Returns new result ID."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO user_results
               (user_id, resume_id, result_json, countries, total_jobs, top_score, domain)
               VALUES(%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (user_id, resume_id,
             json.dumps(results[:5]),       # store top 5 only
             ", ".join(countries),
             total, round(float(top), 2), domain)
        )
        return cur.fetchone()[0]


def get_results(user_id: int, limit: int = 10) -> list:
    """Get recent analysis results for a user."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            """SELECT * FROM user_results
               WHERE user_id=%s
               ORDER BY created_at DESC
               LIMIT %s""",
            (user_id, limit)
        )
        rows = _fetchall(cur)

    # Parse JSON results field
    for row in rows:
        try:
            row["results"] = json.loads(row.get("result_json") or "[]")
        except Exception:
            row["results"] = []
    return rows


# ──────────────────────────────────────────────────────────────
# Feedback
# ──────────────────────────────────────────────────────────────

def save_feedback(user_id: int, result_id, job_title: str,
                  rating: int, comment: str):
    """Save user feedback for a job recommendation."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO user_feedback
               (user_id, result_id, job_title, rating, comment)
               VALUES(%s, %s, %s, %s, %s)""",
            (user_id, result_id or None, job_title, rating, comment)
        )


# ──────────────────────────────────────────────────────────────
# Initialize on import
# ──────────────────────────────────────────────────────────────

try:
    init_db()
except Exception as e:
    print(f"[database] ⚠ Could not connect to PostgreSQL: {e}")
    print("[database] Make sure PostgreSQL is running and .env is configured.")
