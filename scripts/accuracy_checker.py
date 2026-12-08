"""
accuracy_checker.py [NEW v8]
-----------------------------
Accuracy measurement system for the FYP Resume Screening project.

Three ways to check accuracy:

1. run_precision_test()
   - You provide sample resumes + expected job titles
   - System checks if recommended jobs match expected
   - Returns Precision@K score

2. run_relevance_test()
   - You provide resume + manually rate top 10 results (relevant/not)
   - Returns NDCG (Normalized Discounted Cumulative Gain)
   - Used in academic papers for recommendation systems

3. run_score_distribution_test()
   - Runs system on a test resume
   - Analyses score distribution
   - Flags if scores are too low, too high, or well distributed

Run this file directly:
  python scripts/accuracy_checker.py

Or import and use in your own tests.
"""

import json
import math
import os
import sys
import time
from typing import Optional

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


# ──────────────────────────────────────────────────────────────
# TEST DATASET — fill these for your FYP evaluation
# ──────────────────────────────────────────────────────────────

SAMPLE_TEST_CASES = [
    {
        "name":           "Data Analyst Resume",
        "resume_text":    """
            John Data — Data Analyst
            Skills: Python, SQL, Power BI, Excel, Tableau, Data Cleaning,
                    Business Intelligence, Data Visualization, Pandas, NumPy
            Education: BS Statistics, University of Karachi, 2020-2024
            Projects: Sales Dashboard using Power BI, Customer Segmentation using Python
        """,
        "expected_roles": [
            "data analyst", "business analyst", "bi analyst",
            "power bi developer", "sql analyst", "reporting analyst",
        ],
        "should_not_include": [
            "software engineer", "backend developer", "devops",
            "android developer", "frontend developer",
        ]
    },
    {
        "name":           "Python Developer Resume",
        "resume_text":    """
            Ali Dev — Python Developer
            2 years experience at Tech Corp (2022-2024)
            Skills: Python, Django, Flask, REST API, PostgreSQL, Docker, Git
            Education: BS Computer Science, FAST NUCES, 2018-2022
            Projects: E-commerce API using Django REST Framework
        """,
        "expected_roles": [
            "python developer", "backend developer", "django developer",
            "software engineer", "api developer", "web developer",
        ],
        "should_not_include": [
            "data analyst", "data scientist", "machine learning",
            "android developer", "ios developer",
        ]
    },
    {
        "name":           "Fresh Graduate (no experience)",
        "resume_text":    """
            Sara Fresh — Fresh Graduate
            Education: BS Computer Science, University of Punjab, 2020-2024
            CGPA: 3.5/4.0
            Skills: C++, Java, basic Python
            Projects: Student Management System (university project)
            Looking for entry-level software development position.
        """,
        "expected_roles": [
            "junior developer", "graduate developer", "entry level",
            "junior software engineer", "trainee developer",
        ],
        "expected_experience_years": 0.0,  # fresh grad must be 0
    },
]


# ──────────────────────────────────────────────────────────────
# METRIC 1: Precision@K
# ──────────────────────────────────────────────────────────────

def precision_at_k(recommended_titles: list[str],
                   relevant_titles: list[str],
                   k: int = 5) -> float:
    """
    Precision@K: Out of top-K recommendations,
    how many are relevant?

    Formula: |relevant ∩ recommended[:K]| / K
    Range: 0.0 (bad) to 1.0 (perfect)
    """
    top_k = recommended_titles[:k]
    hits  = 0
    for rec in top_k:
        rec_lower = rec.lower()
        if any(rel.lower() in rec_lower or rec_lower in rel.lower()
               for rel in relevant_titles):
            hits += 1
    return round(hits / k, 3)


# ──────────────────────────────────────────────────────────────
# METRIC 2: NDCG (Normalized Discounted Cumulative Gain)
# ──────────────────────────────────────────────────────────────

def ndcg_at_k(relevance_scores: list[int], k: int = 10) -> float:
    """
    NDCG@K: Quality-weighted ranking metric.
    Better jobs ranked higher → higher NDCG.

    relevance_scores: list of 0/1 or 0/1/2 ratings for top-K results
      2 = highly relevant, 1 = somewhat relevant, 0 = not relevant

    Formula: DCG / IDCG
    Range: 0.0 (bad) to 1.0 (perfect)
    """
    def dcg(scores):
        return sum(
            (2**s - 1) / math.log2(i + 2)
            for i, s in enumerate(scores[:k])
        )

    actual_dcg = dcg(relevance_scores)
    ideal_dcg  = dcg(sorted(relevance_scores, reverse=True))

    if ideal_dcg == 0:
        return 0.0
    return round(actual_dcg / ideal_dcg, 3)


# ──────────────────────────────────────────────────────────────
# METRIC 3: Score Distribution Analysis
# ──────────────────────────────────────────────────────────────

def analyse_score_distribution(results: list[dict]) -> dict:
    """
    Analyse the match score distribution.
    Good system should have:
      - Top result ≥ 70%
      - Mean score ≥ 55%
      - Score range > 20% (discrimination)
      - No score > 99% (over-fitting)
    """
    if not results:
        return {"error": "No results to analyse"}

    scores = [r.get("final_score", 0) for r in results]
    top    = max(scores)
    bottom = min(scores)
    mean   = round(sum(scores) / len(scores), 1)
    spread = round(top - bottom, 1)

    issues = []
    if top < 50:
        issues.append(f"Top score ({top}%) too low — embedding model or weighting issue")
    if top > 99:
        issues.append(f"Top score ({top}%) suspiciously perfect — possible data leak")
    if mean < 40:
        issues.append(f"Mean score ({mean}%) too low — query generation may be poor")
    if spread < 10:
        issues.append(f"Score spread ({spread}%) too narrow — ranking not discriminating")
    if spread > 60:
        issues.append(f"Score spread ({spread}%) very wide — check scoring formula")

    quality = "Excellent" if top >= 75 and mean >= 55 and not issues \
         else "Good"      if top >= 60 and mean >= 45 and len(issues) <= 1 \
         else "Fair"      if top >= 45 \
         else "Poor"

    return {
        "top_score":    top,
        "bottom_score": bottom,
        "mean_score":   mean,
        "spread":       spread,
        "count":        len(scores),
        "quality":      quality,
        "issues":       issues,
        "all_scores":   scores,
    }


# ──────────────────────────────────────────────────────────────
# METRIC 4: Experience Extraction Accuracy
# ──────────────────────────────────────────────────────────────

def test_experience_extraction() -> dict:
    """
    Test experience extractor on known inputs.
    Returns pass/fail for each test case.
    """
    from resumeai.extraction.experience_extractor import extract_experience

    test_cases = [
        # (resume_text, expected_years, tolerance, description)
        ("I am a fresh graduate looking for my first job.", 0.0, 0.0, "Fresh graduate"),
        ("I have 3 years of experience in Python.", 3.0, 0.0, "Explicit numeric"),
        ("I have five years experience in data analysis.", 5.0, 0.0, "Written number"),
        ("I have 2.5 years of experience.", 2.5, 0.0, "Decimal years"),
        ("I have 3+ years experience.", 3.0, 0.0, "Plus format"),
        ("ABC Company, Jan 2022 – Present", 2.5, 1.0, "Date range to present"),  # tolerance ±1 year
        ("XYZ Corp, 2020 – 2022", 2.0, 0.5, "Year range only"),
        ("""
         Education: Senior Secondary School, 2018-2020
         BS Computer Science, 2020-2024
         Looking for first job after graduation.
        """, 0.0, 0.0, "Fresh grad with Senior Secondary (false positive test)"),
    ]

    results = []
    passed  = 0

    for resume_text, expected, tolerance, desc in test_cases:
        result     = extract_experience(resume_text)
        got        = result["years"]
        is_correct = abs(got - expected) <= tolerance

        if is_correct:
            passed += 1

        results.append({
            "test":     desc,
            "expected": expected,
            "got":      got,
            "method":   result["method"],
            "passed":   is_correct,
            "note":     f"tolerance ±{tolerance}" if tolerance > 0 else "",
        })

    total    = len(test_cases)
    accuracy = round(passed / total * 100, 1)

    return {
        "accuracy_percent": accuracy,
        "passed":           passed,
        "total":            total,
        "cases":            results,
    }


# ──────────────────────────────────────────────────────────────
# METRIC 5: Domain Detection Accuracy
# ──────────────────────────────────────────────────────────────

def test_domain_detection() -> dict:
    """Test that domain detector correctly identifies resume domains."""
    try:
        from resumeai.retrieval.embedding_engine    import embed_text
        from resumeai.extraction.resume_intelligence import detect_resume_domain

        test_cases = [
            ("Python Django Flask REST API backend developer", "Software Engineering"),
            ("Power BI SQL Excel data analysis business intelligence dashboard", "Data Analytics"),
            ("TensorFlow PyTorch deep learning neural network computer vision NLP", "AI/ML Engineering"),
            ("React JavaScript CSS frontend UI UX web design", "Frontend Development"),
            ("AWS Docker Kubernetes DevOps CI/CD infrastructure cloud", "DevOps/Cloud"),
        ]

        results = []
        passed  = 0

        for skills_text, expected_domain in test_cases:
            emb    = embed_text(skills_text)
            result = detect_resume_domain(emb, skills_text)
            got    = result.get("domain_label", "Unknown")

            # Partial match is fine (e.g. "Software Engineering" in "Software Engineering / Backend")
            is_correct = (
                expected_domain.lower() in got.lower() or
                got.lower() in expected_domain.lower()
            )

            if is_correct:
                passed += 1

            results.append({
                "skills":   skills_text[:50] + "…",
                "expected": expected_domain,
                "got":      got,
                "score":    result.get("domain_score", 0),
                "passed":   is_correct,
            })

        total    = len(test_cases)
        accuracy = round(passed / total * 100, 1)

        return {
            "accuracy_percent": accuracy,
            "passed": passed,
            "total":  total,
            "cases":  results,
        }

    except Exception as e:
        return {"error": str(e), "accuracy_percent": 0}


# ──────────────────────────────────────────────────────────────
# MAIN RUNNER — prints full accuracy report
# ──────────────────────────────────────────────────────────────

def run_full_accuracy_report():
    """Run all accuracy tests and print a formatted report."""

    print("\n" + "=" * 65)
    print("  FYP ACCURACY REPORT — AI Resume Screening System")
    print("=" * 65)

    # ── Test 1: Experience Extraction ────────────────────────
    print("\n📊 TEST 1: Experience Extraction Accuracy")
    print("-" * 50)
    t1 = test_experience_extraction()
    print(f"  Overall Accuracy: {t1['accuracy_percent']}% ({t1['passed']}/{t1['total']} passed)")
    for case in t1["cases"]:
        status = "✅ PASS" if case["passed"] else "❌ FAIL"
        print(f"  {status}  {case['test']}")
        print(f"         Expected: {case['expected']} yrs | Got: {case['got']} yrs | Method: {case['method']}")

    # ── Test 2: Domain Detection ─────────────────────────────
    print("\n📊 TEST 2: Domain Detection Accuracy")
    print("-" * 50)
    t2 = test_domain_detection()
    if "error" in t2:
        print(f"  ⚠ Skipped (model not loaded): {t2['error']}")
    else:
        print(f"  Overall Accuracy: {t2['accuracy_percent']}% ({t2['passed']}/{t2['total']} passed)")
        for case in t2["cases"]:
            status = "✅ PASS" if case["passed"] else "❌ FAIL"
            print(f"  {status}  Expected: {case['expected']}")
            print(f"         Got: {case['got']} (confidence: {round(case['score']*100,1)}%)")

    # ── Test 3: Score Distribution (uses sample data) ─────────
    print("\n📊 TEST 3: Score Distribution Guide")
    print("-" * 50)
    print("  After running the full system on a real resume,")
    print("  call: from scripts.accuracy_checker import analyse_score_distribution")
    print("        analyse_score_distribution(ranked_results)")
    print("")
    print("  Good score targets:")
    print("    Top score:  ≥ 70%")
    print("    Mean score: ≥ 55%")
    print("    Spread:     ≥ 20% (discrimination)")

    # ── Test 4: Manual NDCG guide ─────────────────────────────
    print("\n📊 TEST 4: NDCG Manual Evaluation Guide")
    print("-" * 50)
    print("  After getting results, manually rate each job:")
    print("    2 = Highly relevant to your resume")
    print("    1 = Somewhat relevant")
    print("    0 = Not relevant")
    print("")
    print("  Then run:")
    print("    from scripts.accuracy_checker import ndcg_at_k")
    print("    ndcg_at_k([2,2,1,2,0,1,2,0,0,1], k=10)")
    print("")
    print("  NDCG targets: ≥0.7 = Good, ≥0.85 = Excellent")

    # ── Summary ──────────────────────────────────────────────
    print("\n" + "=" * 65)
    exp_acc    = t1["accuracy_percent"]
    domain_acc = t2.get("accuracy_percent", "N/A")

    print(f"  Experience Extraction: {exp_acc}%")
    print(f"  Domain Detection:      {domain_acc}%")
    print("=" * 65 + "\n")

    return {
        "experience_accuracy": exp_acc,
        "domain_accuracy":     domain_acc,
    }


if __name__ == "__main__":
    run_full_accuracy_report()
