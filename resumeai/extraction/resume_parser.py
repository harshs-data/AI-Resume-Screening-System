"""
resume_parser.py
----------------
Handles raw text extraction from PDF / DOCX / TXT files
and splits the text into logical resume sections.

Upgraded from the original monolithic script:
  - pdfplumber instead of PyPDF2 (better layout preservation)
  - Smarter section splitting with regex anchors
  - Returns structured dict instead of flat string
"""

import os
import re
import pdfplumber
from docx import Document


# ──────────────────────────────────────────────────────────────
# 1. RAW TEXT EXTRACTION
# ──────────────────────────────────────────────────────────────

def _extract_pdf(path: str) -> str:
    text = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                text.append(t)
    return "\n".join(text)


def _extract_docx(path: str) -> str:
    doc = Document(path)
    return "\n".join(p.text for p in doc.paragraphs)


def _extract_txt(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def extract_raw_text(file_path: str) -> str:
    """Auto-detect file type and return full raw text."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return _extract_pdf(file_path)
    elif ext == ".docx":
        return _extract_docx(file_path)
    elif ext == ".txt":
        return _extract_txt(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")


# ──────────────────────────────────────────────────────────────
# 2. SECTION DETECTION
# ──────────────────────────────────────────────────────────────

# Map of canonical section name → regex patterns that trigger it
SECTION_PATTERNS = {
    "skills": [
        r"skills?", r"technical\s+skills?", r"competenc", r"technologies",
        r"tools?", r"proficienc", r"expertise",
    ],
    "experience": [
        r"experience", r"work\s+history", r"employment", r"professional\s+background",
        r"career", r"positions?\s+held",
    ],
    "education": [
        r"education", r"academic", r"qualification", r"degree", r"university",
        r"college", r"school",
    ],
    "projects": [
        r"projects?", r"portfolio", r"achievements?", r"accomplishments?",
    ],
    "certifications": [
        r"certif", r"licens", r"courses?", r"training",
    ],
    "summary": [
        r"summary", r"objective", r"profile", r"about\s+me", r"overview",
    ],
}

# Compiled pattern: line must match at start/standalone (heading style)
_HEADING_RE = {
    section: re.compile(
        r"(?i)^\s*(?:" + "|".join(pats) + r")\s*[:\-–]?\s*$",
        re.MULTILINE,
    )
    for section, pats in SECTION_PATTERNS.items()
}


def split_sections(text: str) -> dict:
    """
    Split resume text into labelled sections.
    Returns a dict: {section_name: text_content, ...}
    Also always includes a 'full_text' key.
    """
    sections = {s: "" for s in SECTION_PATTERNS}
    sections["bio"] = ""          # catch-all for header / contact info
    sections["full_text"] = text

    lines = text.split("\n")
    current = "bio"

    for line in lines:
        matched = False
        for section, pattern in _HEADING_RE.items():
            if pattern.match(line):
                current = section
                matched = True
                break

        # Also do a softer in-line check for headings not on their own line
        if not matched:
            line_lower = line.lower().strip()
            for section, pats in SECTION_PATTERNS.items():
                for pat in pats:
                    if re.search(pat, line_lower):
                        current = section
                        break

        sections[current] += line + "\n"

    return sections
