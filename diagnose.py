"""
SkillXray — Diagnostic Tool
=============================
Run this BEFORE starting the server to check everything is OK.

    python diagnose.py

It checks:
  - Python version
  - Required packages
  - All project files exist
  - Logo file found
  - CSV datasets are valid
  - job_recommender.py imports correctly
  - Bug fix applied (tfidf_sim / embed_sim / final_score)
  - Cache status
  - Server port 5000 is free
"""

import sys
import os

# ============================================================
# COLORS for terminal output
# ============================================================
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

PASS = f"  {GREEN}[PASS]{RESET} "
FAIL = f"  {RED}[FAIL]{RESET} "
WARN = f"  {YELLOW}[WARN]{RESET} "
INFO = f"  {CYAN}[INFO]{RESET} "

total_checks = 0
passed = 0
failed = 0
warnings = 0

def check_pass(msg):
    global passed; passed += 1; global total_checks; total_checks += 1
    print(PASS + msg)

def check_fail(msg):
    global failed; failed += 1; global total_checks; total_checks += 1
    print(FAIL + msg)

def check_warn(msg):
    global warnings; warnings += 1; global total_checks; total_checks += 1
    print(WARN + msg)

def check_info(msg):
    global total_checks; total_checks += 1
    print(INFO + msg)

def section(title):
    print()
    print(f"{BOLD}{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}{RESET}")

# ============================================================
# PROJECT FOLDER
# ============================================================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

print()
print(f"{BOLD}{'#' * 60}")
print(f"  SkillXray — Diagnostic Tool")
print(f"  Project folder: {SCRIPT_DIR}")
print(f"{'#' * 60}{RESET}")

# ============================================================
# 1. PYTHON VERSION
# ============================================================
section("1. Python Version")
py_ver = sys.version
print(f"  Python: {py_ver}")
if sys.version_info >= (3, 8):
    check_pass(f"Python {sys.version_info.major}.{sys.version_info.minor} is compatible")
else:
    check_fail(f"Python {sys.version_info.major}.{sys.version_info.minor} is too old. Need 3.8+")

# ============================================================
# 2. REQUIRED PACKAGES
# ============================================================
section("2. Required Packages")

REQUIRED = {
    "flask":         ("flask", "Flask web server"),
    "flask_cors":    ("flask-cors", "CORS support for Flask"),
    "pandas":        ("pandas", "Data handling"),
    "numpy":         ("numpy", "Numerical computing"),
    "sklearn":       ("scikit-learn", "TF-IDF + ML models"),
    "pdfplumber":    ("pdfplumber", "PDF text extraction"),
    "PyPDF2":        ("PyPDF2", "PDF fallback extraction"),
    "docx":          ("python-docx", "DOCX text extraction"),
}

OPTIONAL = {
    "sentence_transformers": ("sentence-transformers", "Semantic embeddings (optional, ~1GB)"),
}

missing_required = []
for module_name, (pip_name, description) in REQUIRED.items():
    try:
        __import__(module_name)
        check_pass(f"{pip_name:20s} — {description}")
    except ImportError:
        check_fail(f"{pip_name:20s} — {description}  >>> pip install {pip_name}")
        missing_required.append(pip_name)

for module_name, (pip_name, description) in OPTIONAL.items():
    try:
        __import__(module_name)
        check_pass(f"{pip_name:20s} — {description} (installed)")
    except ImportError:
        check_warn(f"{pip_name:20s} — {description} (not installed, OK without it)")

# ============================================================
# 3. PROJECT FILES
# ============================================================
section("3. Project Files")

FILES = {
    "app.py":               "Flask web server",
    "job_recommender.py":   "AI matching engine",
    "jobs_dataset.csv":     "Job listings dataset",
    "courses_dataset.csv":  "Course recommendations dataset",
}

for filename, description in FILES.items():
    filepath = os.path.join(SCRIPT_DIR, filename)
    if os.path.exists(filepath):
        size_kb = os.path.getsize(filepath) / 1024
        check_pass(f"{filename:25s} — {description} ({size_kb:.1f} KB)")
    else:
        check_fail(f"{filename:25s} — {description}  >>> FILE NOT FOUND!")

# ============================================================
# 4. LOGO FILE
# ============================================================
section("4. Logo File")

logo_locations = [
    os.path.join(SCRIPT_DIR, "static", "logo.jpeg"),
    os.path.join(SCRIPT_DIR, "static", "logo.jpg"),
    os.path.join(SCRIPT_DIR, "static", "logo.png"),
    os.path.join(SCRIPT_DIR, "logo.jpeg"),
    os.path.join(SCRIPT_DIR, "logo.jpg"),
    os.path.join(SCRIPT_DIR, "logo.png"),
]

logo_found = False
for loc in logo_locations:
    if os.path.exists(loc):
        size_kb = os.path.getsize(loc) / 1024
        check_pass(f"Logo found: {os.path.relpath(loc, SCRIPT_DIR)} ({size_kb:.1f} KB)")
        logo_found = True
        break

if not logo_found:
    check_fail("Logo file NOT FOUND!")
    print()
    print(f"  {YELLOW}Fix: Create a 'static' folder and put your logo there:{RESET}")
    print(f"  {YELLOW}  mkdir static{RESET}")
    print(f"  {YELLOW}  copy \"your logo.jpeg\" static\\logo.jpeg{RESET}")
    print(f"  {YELLOW}  (Run from: {SCRIPT_DIR}){RESET}")

# ============================================================
# 5. CSV DATASETS VALIDATION
# ============================================================
section("5. CSV Dataset Validation")

try:
    import pandas as pd

    # Check jobs_dataset.csv
    jobs_path = os.path.join(SCRIPT_DIR, "jobs_dataset.csv")
    if os.path.exists(jobs_path):
        try:
            df_jobs = pd.read_csv(jobs_path)
            job_cols = list(df_jobs.columns)
            required_job_cols = ["job_id", "title", "company", "required_skills"]
            missing_cols = [c for c in required_job_cols if c not in job_cols]
            if missing_cols:
                check_fail(f"jobs_dataset.csv missing columns: {missing_cols}")
                check_info(f"  Found columns: {job_cols}")
                check_info(f"  Required: {required_job_cols}")
            else:
                check_pass(f"jobs_dataset.csv — {len(df_jobs)} jobs, all required columns present")
                unique_titles = df_jobs["title"].nunique()
                check_info(f"  {unique_titles} unique job titles")

                # Check for empty skills
                empty_skills = df_jobs[df_jobs["required_skills"].isna() | (df_jobs["required_skills"].str.strip() == "")]
                if len(empty_skills) > 0:
                    check_warn(f"  {len(empty_skills)} jobs have empty required_skills")
                else:
                    check_pass(f"  All jobs have skills listed")
        except Exception as e:
            check_fail(f"jobs_dataset.csv — Error reading: {e}")
    else:
        check_fail("jobs_dataset.csv — file not found (checked above)")

    # Check courses_dataset.csv
    courses_path = os.path.join(SCRIPT_DIR, "courses_dataset.csv")
    if os.path.exists(courses_path):
        try:
            df_courses = pd.read_csv(courses_path)
            course_cols = list(df_courses.columns)
            required_course_cols = ["skill", "course", "platform"]
            missing_cols = [c for c in required_course_cols if c not in course_cols]
            if missing_cols:
                check_fail(f"courses_dataset.csv missing columns: {missing_cols}")
                check_info(f"  Found columns: {course_cols}")
                check_info(f"  Required: {required_course_cols}")
            else:
                check_pass(f"courses_dataset.csv — {len(df_courses)} courses, all required columns present")
                unique_skills = df_courses["skill"].nunique()
                check_info(f"  {unique_skills} unique skills covered")
        except Exception as e:
            check_fail(f"courses_dataset.csv — Error reading: {e}")
    else:
        check_fail("courses_dataset.csv — file not found (checked above)")

except ImportError:
    check_fail("pandas not installed — cannot validate CSV files")

# ============================================================
# 6. JOB_RECOMMENDER.PY IMPORT TEST
# ============================================================
section("6. job_recommender.py — Import Test")

jr_path = os.path.join(SCRIPT_DIR, "job_recommender.py")
if os.path.exists(jr_path):
    try:
        from job_recommender import (
            extract_text_from_resume,
            extract_skills,
            detect_resume_field,
            count_core_tech_skills,
            hybrid_match_jobs,
            recommend_companies,
            analyse_gap,
            predict_suitability,
            cache_exists,
            clear_cache,
            CACHE_DIR,
        )
        check_pass("All functions imported successfully")

        # Test skill extraction
        test_text = "skills: python, sql, machine learning, docker, aws, kubernetes, git, linux"
        skills, synonyms = extract_skills(test_text, return_synonyms=True)
        if len(skills) >= 5:
            check_pass(f"Skill extraction works — found {len(skills)} skills from test text")
            check_info(f"  Skills: {', '.join(skills)}")
        else:
            check_warn(f"Skill extraction found only {len(skills)} skills (expected 6+)")

    except Exception as e:
        check_fail(f"Import failed: {e}")
else:
    check_fail("job_recommender.py not found (checked above)")

# ============================================================
# 7. BUG FIX CHECK — tfidf_sim / embed_sim / final_score
# ============================================================
section("7. Bug Fix Check (TF-IDF / Final Score = 0 issue)")

if os.path.exists(jr_path):
    try:
        with open(jr_path, 'r', encoding='utf-8') as f:
            jr_code = f.read()

        bug_fixed = True
        if '"tfidf_sim"' not in jr_code and "'tfidf_sim'" not in jr_code:
            check_fail("analyse_gap() is MISSING tfidf_sim — scores will be 0!")
            bug_fixed = False
        if '"embed_sim"' not in jr_code and "'embed_sim'" not in jr_code:
            check_fail("analyse_gap() is MISSING embed_sim — scores will be 0!")
            bug_fixed = False
        if '"final_score"' not in jr_code and "'final_score'" not in jr_code:
            check_fail("analyse_gap() is MISSING final_score — scores will be 0!")
            bug_fixed = False

        if bug_fixed:
            check_pass("Bug fix applied — tfidf_sim, embed_sim, final_score all present in analyse_gap()")
    except Exception as e:
        check_warn(f"Could not check bug fix: {e}")
else:
    check_warn("job_recommender.py not found — skipping bug fix check")

# ============================================================
# 8. APP.PY LOGO CHECK
# ============================================================
section("8. app.py — Logo Integration Check")

app_path = os.path.join(SCRIPT_DIR, "app.py")
if os.path.exists(app_path):
    try:
        with open(app_path, 'r', encoding='utf-8') as f:
            app_code = f.read()

        if "__LOGO_BASE64__" in app_code:
            check_pass("Logo placeholder (__LOGO_BASE64__) found in app.py")
        else:
            check_fail("Logo placeholder (__LOGO_BASE64__) NOT found in app.py — logo won't display!")

        if "logo_b64" in app_code and "base64.b64encode" in app_code:
            check_pass("Logo reading code found in app.py")
        else:
            check_fail("Logo reading code NOT found in app.py — logo won't be loaded!")

        if "SkillXray" in app_code:
            check_pass("Branding 'SkillXray' found in app.py")
        else:
            check_warn("Branding 'SkillXray' not found in app.py — branding may be wrong")

        if "hero-badge" not in app_code and "AI-Driven" not in app_code:
            check_pass("Removed: 'AI-Driven Skill Gap Analysis Platform' badge")
        else:
            check_warn("'AI-Driven' badge still present in app.py (should be removed)")

        if '.amber' not in app_code:
            check_pass("Amber color removed from 'Xray'")
        else:
            check_warn("Amber color class (.amber) still in app.py")

    except Exception as e:
        check_warn(f"Could not check app.py: {e}")
else:
    check_fail("app.py not found (checked above)")

# ============================================================
# 9. CACHE STATUS
# ============================================================
section("9. Cache Status")

try:
    if cache_exists():
        check_info(f"Cache directory: {CACHE_DIR}")
        df_j, df_c = load_cache()
        if df_j is not None and df_c is not None:
            check_pass(f"Cache loaded — {len(df_j)} jobs, {len(df_c)} courses")
        else:
            check_warn("Cache exists but could not be loaded — will reload from CSV")
    else:
        check_info("No cache found — datasets will load from CSV on first run")
except:
    check_info("Could not check cache status")

# ============================================================
# 10. PORT 5000 CHECK
# ============================================================
section("10. Port 5000 Availability")

try:
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = sock.connect_ex(("127.0.0.1", 5000))
    sock.close()
    if result == 0:
        check_warn("Port 5000 is already in use — another server may be running!")
        check_info("  Close the other server first, or change the port in app.py")
    else:
        check_pass("Port 5000 is free — ready to start server")
except Exception as e:
    check_info(f"Could not check port: {e}")

# ============================================================
# SUMMARY
# ============================================================
print()
print(f"{BOLD}{'=' * 60}")
print(f"  DIAGNOSTIC SUMMARY")
print(f"{'=' * 60}{RESET}")
print()
print(f"  Total checks: {total_checks}")
print(f"  {GREEN}Passed: {passed}{RESET}")
print(f"  {RED}Failed: {failed}{RESET}")
print(f"  {YELLOW}Warnings: {warnings}{RESET}")
print()

if failed > 0:
    print(f"  {RED}{BOLD}ACTION REQUIRED — Fix the FAIL items above before starting the server.{RESET}")
    print()
    if missing_required:
        print(f"  {RED}Install missing packages:{RESET}")
        print(f"  {RED}  pip install {' '.join(missing_required)}{RESET}")
        print()
    if not logo_found:
        print(f"  {RED}Add your logo file:{RESET}")
        print(f"  {RED}  cd {SCRIPT_DIR}{RESET}")
        print(f"  {RED}  mkdir static{RESET}")
        print(f"  {RED}  copy \"your logo.jpeg\" static\\logo.jpeg{RESET}")
        print()
elif warnings > 0:
    print(f"  {YELLOW}Server should work, but check the warnings above.{RESET}")
else:
    print(f"  {GREEN}{BOLD}ALL CLEAR! Run 'python app.py' to start the server.{RESET}")
print()
print(f"{'=' * 60}")
