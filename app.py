from flask import Flask, render_template_string, request, jsonify, redirect, url_for, session, flash
import os
import sys
import traceback
import logging
import base64
import pandas as pd
import sqlite3
import hashlib
import secrets
from datetime import datetime
from functools import wraps

REQUIRED_PACKAGES = {
    "flask": "flask",
    "flask_cors": "flask-cors",
    "pandas": "pandas",
    "numpy": "numpy",
    "sklearn": "scikit-learn",
    "pdfplumber": "pdfplumber",
    "PyPDF2": "PyPDF2",
    "docx": "python-docx",
    "PIL": "Pillow",
}

missing = []
for module_name, pip_name in REQUIRED_PACKAGES.items():
    try:
        __import__(module_name)
    except ImportError:
        missing.append(pip_name)

if missing:
    print("\n" + "=" * 60)
    print("  MISSING PYTHON PACKAGES!")
    print("=" * 60)
    for p in missing:
        print(f"    - {p}")
    print(f"\n  Fix: pip install {' '.join(missing)}")
    print("=" * 60)
    sys.exit(1)

LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server_log.txt")
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(message)s',
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(LOG_FILE, mode='w')]
)
log = logging.getLogger("skillxray")

RECOMMENDER_OK = True
RECOMMENDER_ERROR = ""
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
        save_cache,
        load_cache,
    )
    log.info("[OK] job_recommender.py loaded successfully")
except Exception as e:
    RECOMMENDER_OK = False
    RECOMMENDER_ERROR = str(e)
    log.error(f"[ERROR] Failed to import job_recommender.py: {e}")

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)  # For session management

df_jobs = None
df_courses = None

# ============================================================
# DATABASE SETUP
# ============================================================
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skillxray.db")


def get_db():
    """Get database connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize database tables."""
    conn = get_db()
    c = conn.cursor()
    
    # Users table
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Resume analyses table
    c.execute("""
        CREATE TABLE IF NOT EXISTS resume_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            skills TEXT NOT NULL,
            job_matches TEXT,
            analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)
    
    conn.commit()
    conn.close()
    log.info("[OK] Database initialized")


def hash_password(password):
    """Hash password with salt."""
    salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
    return salt + ':' + pwd_hash.hex()


def verify_password(password, stored_hash):
    """Verify password against stored hash."""
    try:
        salt, pwd_hash = stored_hash.split(':')
        new_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return new_hash.hex() == pwd_hash
    except:
        return False


def create_user(username, email, password):
    """Create a new user."""
    try:
        conn = get_db()
        c = conn.cursor()
        password_hash = hash_password(password)
        c.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (username, email, password_hash)
        )
        conn.commit()
        user_id = c.lastrowid
        conn.close()
        return user_id
    except sqlite3.IntegrityError:
        return None


def authenticate_user(email, password):
    """Authenticate user and return user dict or None."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = c.fetchone()
    conn.close()
    
    if user and verify_password(password, user['password_hash']):
        return dict(user)
    return None


def save_resume_analysis(user_id, filename, skills, job_matches):
    """Save resume analysis to database."""
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT INTO resume_analyses (user_id, filename, skills, job_matches) VALUES (?, ?, ?, ?)",
        (user_id, filename, skills, job_matches)
    )
    conn.commit()
    conn.close()


def get_user_analyses(user_id, limit=20):
    """Get user's resume analysis history."""
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM resume_analyses WHERE user_id = ? ORDER BY analyzed_at DESC LIMIT ?",
        (user_id, limit)
    )
    analyses = [dict(row) for row in c.fetchall()]
    conn.close()
    return analyses


def delete_resume_analysis(analysis_id, user_id):
    """Delete a specific resume analysis (only if it belongs to the user)."""
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "DELETE FROM resume_analyses WHERE id = ? AND user_id = ?",
        (analysis_id, user_id)
    )
    deleted = c.rowcount > 0
    conn.commit()
    conn.close()
    return deleted


def login_required(f):
    """Decorator to require login for a route."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({"error": "Login required"}), 401
        return f(*args, **kwargs)
    return decorated_function


# Initialize database on startup
init_db()


def load_datasets():
    global df_jobs, df_courses
    if not RECOMMENDER_OK:
        return

    if cache_exists():
        df_jobs, df_courses = load_cache()
        if df_jobs is not None and df_courses is not None:
            log.info(f"[OK] Loaded {len(df_jobs)} jobs & {len(df_courses)} courses from cache")
            return

    base_dir = os.path.dirname(os.path.abspath(__file__))
    jobs_path = os.path.join(base_dir, "jobs_dataset.csv")
    courses_path = os.path.join(base_dir, "courses_dataset.csv")

    if os.path.exists(jobs_path) and os.path.exists(courses_path):
        df_jobs = pd.read_csv(jobs_path)
        df_courses = pd.read_csv(courses_path)
        save_cache(df_jobs, df_courses, jobs_path, courses_path)
        log.info(f"[OK] Loaded {len(df_jobs)} jobs & {len(df_courses)} courses from CSV files")
    else:
        log.warning(f"[WARN] Datasets not found in {base_dir}")


HTML_TEMPLATE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SkillXray — Dashboard</title>
<style>
:root{
  --bg:#08111f;
  --panel:#0f1b2d;
  --panel-2:#14243a;
  --panel-soft:rgba(15,27,45,.82);
  --text:#eef6ff;
  --muted:#9bb1c9;
  --line:rgba(255,255,255,.08);
  --primary:#16c7b7;
  --primary-soft:rgba(22,199,183,.12);
  --accent:#2f7cf6;
  --danger:#ff6b88;
  --danger-soft:rgba(255,107,136,.12);
  --ok-soft:rgba(22,199,183,.12);
  --shadow:0 12px 32px rgba(0,0,0,.28);
}
body.light{
  --bg:#f4f8fc;
  --panel:#ffffff;
  --panel-2:#edf4fb;
  --panel-soft:rgba(255,255,255,.92);
  --text:#142033;
  --muted:#617792;
  --line:rgba(12,32,61,.08);
  --primary:#0ea99b;
  --primary-soft:rgba(14,169,155,.10);
  --accent:#256fe8;
  --danger:#df5276;
  --danger-soft:rgba(223,82,118,.10);
  --ok-soft:rgba(14,169,155,.10);
  --shadow:0 12px 30px rgba(20,53,96,.08);
}

/* AUTH PAGES */
.auth-page{display:none;min-height:100vh;align-items:stretch;justify-content:center;background:linear-gradient(145deg, #0a1628 0%, #0f2035 40%, #0a1a2e 100%);position:relative}
.auth-page.active{display:flex}
.auth-page::before{
  content:'';position:absolute;inset:0;
  background:radial-gradient(ellipse at 30% 20%, rgba(22,199,183,.08), transparent 50%),
             radial-gradient(ellipse at 70% 80%, rgba(47,124,246,.06), transparent 50%);
  pointer-events:none;
}
#registerPage{background:linear-gradient(145deg, #0a1628 0%, #0f2035 40%, #0a1a2e 100%)}
.auth-visual{
  flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;
  position:relative;overflow:hidden;padding:40px;
  background:linear-gradient(160deg, rgba(22,199,183,.04) 0%, transparent 50%, rgba(47,124,246,.04) 100%);
}
.auth-visual::before{
  content:'';position:absolute;width:500px;height:500px;
  background:radial-gradient(circle, rgba(22,199,183,.10), transparent 65%);
  top:-120px;right:-80px;border-radius:50%;
  animation:float 8s ease-in-out infinite;
}
.auth-visual::after{
  content:'';position:absolute;width:400px;height:400px;
  background:radial-gradient(circle, rgba(47,124,246,.08), transparent 65%);
  bottom:-100px;left:-60px;border-radius:50%;
  animation:float 10s ease-in-out infinite reverse;
}
@keyframes float{0%,100%{transform:translate(0,0)}50%{transform:translate(15px,-15px)}}
.auth-visual-content{position:relative;z-index:1;text-align:center;max-width:480px}
.auth-visual svg{width:min(100%,420px);height:auto;filter:drop-shadow(0 20px 60px rgba(22,199,183,.08))}

.auth-form-side{
  flex:0 0 480px;display:flex;align-items:center;justify-content:center;padding:40px;
  position:relative;
}
.auth-form-side::before{
  content:'';position:absolute;width:300px;height:300px;
  background:radial-gradient(circle, rgba(22,199,183,.04), transparent 70%);
  top:-80px;right:-40px;border-radius:50%;pointer-events:none;
}
.auth-form-side::after{
  content:'';position:absolute;width:200px;height:200px;
  background:radial-gradient(circle, rgba(47,124,246,.04), transparent 70%);
  bottom:-40px;left:-20px;border-radius:50%;pointer-events:none;
}
.auth-container{width:100%;max-width:400px;position:relative;z-index:1}
.auth-logo{text-align:center;margin-bottom:32px}
.auth-logo h1{font-size:2rem;color:var(--primary);margin-bottom:6px;font-weight:800}
.auth-logo p{color:var(--muted);font-size:.92rem}
.auth-form{display:flex;flex-direction:column;gap:16px}
.auth-form label{font-size:.85rem;color:var(--muted);margin-bottom:-8px;font-weight:600}
.auth-form input{width:100%;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--text);font-size:.95rem;transition:border .2s}
.auth-form input:focus{outline:none;border-color:var(--primary);box-shadow:0 0 0 3px var(--primary-soft)}
.auth-form button{margin-top:8px;padding:14px;font-size:1rem}
.auth-error{background:var(--danger-soft);color:var(--danger);padding:12px;border-radius:10px;font-size:.9rem;text-align:center}
.auth-switch{text-align:center;margin-top:24px;color:var(--muted);font-size:.9rem}
.auth-switch a{color:var(--primary);cursor:pointer;font-weight:600}
.auth-switch a:hover{text-decoration:underline}

/* PAGE BACKGROUND DECORATIONS */
.page-bg-decor{position:absolute;pointer-events:none;z-index:0;border-radius:50%}
.page-bg-decor.top-right{top:-120px;right:-80px;width:400px;height:400px;background:radial-gradient(circle, rgba(22,199,183,.05), transparent 65%)}
.page-bg-decor.bottom-left{bottom:-100px;left:-60px;width:350px;height:350px;background:radial-gradient(circle, rgba(47,124,246,.04), transparent 65%)}
.page-bg-decor.center{top:50%;left:50%;transform:translate(-50%,-50%);width:600px;height:600px;background:radial-gradient(circle, rgba(22,199,183,.03), transparent 65%)}
.page{position:relative}
.container{position:relative;z-index:1}

@media (max-width:900px){
  .auth-page.active{flex-direction:column}
  .auth-visual{padding:30px 20px;min-height:200px}
  .auth-visual svg{width:220px}
  .auth-form-side{flex:1;padding:24px 20px}
}

/* MAIN DASHBOARD */
.app{display:none;height:100vh;width:100%}
.app.active{display:flex}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%}
body{font-family:Segoe UI,system-ui,sans-serif;background:var(--bg);color:var(--text);overflow:hidden;transition:background .25s ease,color .25s ease}
a{text-decoration:none;color:inherit}
button,input{font:inherit}
html,body,body *,button,a,.nav-btn,.drop-zone,.theme-toggle,.mobile-menu-btn,.mobile-theme-toggle{cursor:none !important}
.cursor-ring{
  position:fixed;
  width:14px;
  height:14px;
  border-radius:50%;
  border:2px solid rgba(22,199,183,1);
  box-shadow:0 0 0 7px rgba(22,199,183,.16), 0 0 20px rgba(22,199,183,.30);
  background:rgba(22,199,183,.08);
  pointer-events:none;
  transform:translate(-50%,-50%);
  z-index:9999;
  opacity:0;
  transition:width .16s ease,height .16s ease,border-color .16s ease,box-shadow .16s ease,opacity .16s ease,background .16s ease;
}
.cursor-ring.active{opacity:1}
.cursor-ring.hover{
  width:22px;
  height:22px;
  background:rgba(22,199,183,.14);
}
body.light .cursor-ring{
  border-color:rgba(20,94,255,1);
  box-shadow:0 0 0 7px rgba(20,94,255,.14), 0 0 20px rgba(20,94,255,.24);
  background:rgba(20,94,255,.08);
}
body.light .cursor-ring.hover{
  background:rgba(20,94,255,.14);
}
.app{display:flex;height:100vh;width:100%}
.sidebar{
  width:260px;flex:0 0 260px;background:var(--panel-soft);backdrop-filter:blur(16px);
  border-right:1px solid var(--line);display:flex;flex-direction:column;justify-content:space-between;
  padding:22px 16px;position:relative;z-index:20;
}
.brand{display:flex;align-items:center;gap:12px;padding:8px 10px 24px}
.brand img{width:46px;height:46px;border-radius:12px;object-fit:cover;border:1px solid var(--line)}
.brand-title{font-weight:800;letter-spacing:.2px}
.brand-sub{font-size:.75rem;color:var(--muted);text-transform:uppercase;letter-spacing:1.6px}
.nav-links{display:flex;flex-direction:column;gap:10px}
.nav-btn{
  width:100%;display:flex;align-items:center;gap:12px;padding:14px 14px;border:none;cursor:pointer;
  border-radius:14px;background:transparent;color:var(--text);transition:.2s;text-align:left;
}
.nav-btn:hover{background:var(--panel-2)}
.nav-btn.active{background:var(--primary-soft);border:1px solid rgba(25,211,197,.18);color:var(--primary)}
.nav-icon{width:40px;height:40px;border-radius:12px;display:grid;place-items:center;background:var(--panel-2);border:1px solid var(--line)}
.nav-btn.active .nav-icon{background:rgba(25,211,197,.14);border-color:rgba(25,211,197,.25)}
.nav-title{font-weight:700}
.nav-desc{font-size:.8rem;color:var(--muted)}
.sidebar-bottom{padding:12px 8px 0;border-top:1px solid var(--line);margin-top:18px}
.theme-toggle,.mobile-menu-btn,.mobile-theme-toggle{
  border:1px solid var(--line);background:var(--panel);color:var(--text);cursor:pointer;
  display:flex;align-items:center;justify-content:center;transition:.2s;
}
.theme-toggle{width:48px;height:48px;border-radius:14px;padding:0}
.theme-toggle:hover,.mobile-menu-btn:hover,.mobile-theme-toggle:hover{background:var(--panel-2)}
.main{flex:1;overflow:auto;position:relative;display:flex;flex-direction:column;scrollbar-width:none;-ms-overflow-style:none}
.main::-webkit-scrollbar{display:none}
.mobile-topbar{
  display:none;position:sticky;top:0;z-index:25;background:var(--panel-soft);backdrop-filter:blur(16px);
  border-bottom:1px solid var(--line);padding:12px 14px;align-items:center;justify-content:space-between;
}
.mobile-topbar .title{font-weight:800}
.mobile-actions{display:flex;gap:10px}
.mobile-menu-btn,.mobile-theme-toggle{width:42px;height:42px;border-radius:12px}
.page{display:none;padding:32px;min-height:100%;width:100%}
.page.active{display:block}
.container{max-width:1100px;margin:0 auto;min-height:calc(100vh - 64px);display:flex;flex-direction:column}
body .mobile-topbar + .page .container{min-height:calc(100vh - 72px)}
.hero-card,.card,.upload-card,.result-card,.course-card,.empty-card,.info-card{
  background:var(--panel-soft);border:1px solid var(--line);border-radius:22px;box-shadow:var(--shadow)
}
.hero-card{padding:36px}
.hero-split{display:grid;grid-template-columns:1.15fr .85fr;gap:28px;align-items:center}
.hero-copy h1{font-size:clamp(2rem,4vw,3.4rem);line-height:1.05;margin-bottom:14px}
.hero-visual{
  min-height:320px;
  border-radius:24px;
  background:linear-gradient(145deg, rgba(22,199,183,.10), rgba(47,124,246,.12));
  border:1px solid var(--line);
  position:relative;
  overflow:hidden;
  display:flex;
  align-items:center;
  justify-content:center;
}
.hero-visual::before{
  content:'';
  position:absolute;
  width:220px;
  height:220px;
  background:radial-gradient(circle, rgba(22,199,183,.18), transparent 70%);
  top:-40px;
  right:-20px;
}
.hero-visual::after{
  content:'';
  position:absolute;
  width:180px;
  height:180px;
  background:radial-gradient(circle, rgba(47,124,246,.16), transparent 70%);
  bottom:-30px;
  left:-20px;
}
.hero-visual svg{width:min(92%, 420px);height:auto;position:relative;z-index:1}
.grad{background:linear-gradient(135deg,var(--primary),var(--accent));-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.subtitle{max-width:720px;color:var(--muted);font-size:1.02rem;line-height:1.8}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-top:28px}
.stat{padding:18px;border-radius:18px;background:var(--panel-2);border:1px solid var(--line)}
.stat strong{font-size:1.6rem;color:var(--primary);display:block}
.section-title{font-size:1.45rem;margin:30px 0 16px}
.grid-3{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
.grid-4{display:grid;grid-template-columns:repeat(4,1fr);gap:18px}
.info-card{
  padding:22px;
  position:relative;
  overflow:hidden;
  transition:transform .3s ease, box-shadow .3s ease, border-color .3s ease, background .3s ease;
}
.info-card::before{
  content:'';
  position:absolute;
  top:0;
  left:-120%;
  width:70%;
  height:100%;
  background:linear-gradient(120deg, transparent, rgba(255,255,255,.10), transparent);
  transform:skewX(-20deg);
  transition:left .6s ease;
}
.info-card:hover{
  transform:translateY(-8px);
  border-color:rgba(25,211,197,.35);
  box-shadow:0 16px 35px rgba(0,0,0,.28);
  background:linear-gradient(135deg, var(--panel-soft), var(--panel-2));
}
.info-card:hover::before{left:140%}
.info-card h3{margin-bottom:10px;transition:color .3s ease}
.info-card p{color:var(--muted);line-height:1.75;font-size:.96rem;transition:color .3s ease}
.info-card:hover h3{color:var(--primary)}
.info-card:hover p{color:var(--text)}
.cta-row{margin-top:24px;display:flex;gap:14px;flex-wrap:wrap}
.upload-actions{margin-top:18px;display:flex;justify-content:center;align-items:center}
.btn{
  border:none;cursor:pointer;border-radius:999px;padding:13px 22px;font-weight:700;
  display:inline-flex;align-items:center;gap:10px;transition:.2s
}
.btn-primary{background:linear-gradient(135deg,var(--primary),var(--accent));color:#fff}
.btn-secondary{background:var(--panel-2);color:var(--text);border:1px solid var(--line)}
.btn:hover{transform:translateY(-1px)}
.btn-analyzing{position:relative;pointer-events:none;opacity:.92}
.btn-analyzing::after{
  content:'';
  width:14px;
  height:14px;
  border-radius:50%;
  border:2px solid rgba(255,255,255,.35);
  border-top-color:#fff;
  display:inline-block;
  animation:spin .8s linear infinite;
}
@keyframes spin{to{transform:rotate(360deg)}}
.upload-card{padding:28px}
.upload-header{margin-bottom:18px}
.upload-header h2{margin-bottom:8px}
.upload-header p{color:var(--muted)}
.drop-zone{
  border:2px dashed rgba(25,211,197,.28);background:rgba(25,211,197,.03);border-radius:20px;
  padding:52px 34px;text-align:center;cursor:pointer;transition:.2s
}
.drop-zone.drag{background:rgba(25,211,197,.06);border-color:var(--primary)}
.drop-zone h3{margin:14px 0 8px}
.drop-zone p{color:var(--muted)}
.hidden{display:none!important}
.file-pill{margin-top:16px;display:inline-flex;gap:10px;align-items:center;background:var(--primary-soft);color:var(--primary);padding:10px 14px;border-radius:999px;border:1px solid rgba(25,211,197,.18)}
.status{margin-top:14px;color:var(--muted);min-height:24px}
.results-wrap{margin-top:28px}
.skills-wrap{margin-bottom:24px}
.chips{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}
.chip{padding:8px 12px;border-radius:999px;font-size:.9rem;border:1px solid var(--line);background:var(--panel-2)}
.chip.ok{background:var(--ok-soft);color:var(--primary);border-color:rgba(25,211,197,.18)}
.chip.miss{background:var(--danger-soft);color:var(--danger);border-color:rgba(255,95,138,.18)}
.results-grid{display:grid;gap:18px}
.result-card{padding:22px}
.result-top{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-bottom:12px}
.role{font-size:1.18rem;font-weight:800}
.match-badge{padding:10px 14px;border-radius:999px;background:var(--primary-soft);color:var(--primary);font-weight:800}
.label{font-weight:700;margin:14px 0 10px}
.muted{color:var(--muted)}
.empty-card{padding:34px;text-align:center}
.course-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:18px}
.course-card{padding:22px;scroll-margin-top:90px;transition:transform .3s ease, box-shadow .3s ease, border-color .3s ease}
.course-card:hover{border-color:rgba(22,199,183,.45);box-shadow:0 0 20px rgba(22,199,183,.2), 0 0 40px rgba(22,199,183,.1), 0 8px 32px rgba(0,0,0,.15);transform:translateY(-3px)}
.course-card h3{margin-bottom:8px}
.course-focus{border-color:rgba(22,199,183,.42)!important;box-shadow:0 0 0 4px rgba(22,199,183,.12), 0 18px 38px rgba(0,0,0,.24)!important;transform:translateY(-4px)}
.priority{display:inline-block;margin-left:8px;padding:4px 10px;border-radius:999px;font-size:.75rem;font-weight:800}
.priority.high{background:var(--danger-soft);color:var(--danger)}
.priority.medium{background:rgba(124,92,255,.12);color:var(--accent)}
.priority.low{background:var(--ok-soft);color:var(--primary)}
.course-meta{color:var(--muted);margin:6px 0}
.overlay{display:none}
.mobile-only{display:none}
.site-footer{
  --footer-bg: rgba(10, 18, 32, 0.55);
  --footer-text: #b8c7da;
  --footer-strong: #ffffff;
  --footer-line: rgba(22, 199, 183, 0.18);

  margin-top:auto;
  padding:30px 12px 14px;
  border-top:1px solid var(--footer-line);
  background:var(--footer-bg);
  color:var(--footer-text);
  text-align:center;
  font-size:.92rem;
  letter-spacing:.2px;
  backdrop-filter:blur(8px);
}
body.light .site-footer{
  --footer-bg: rgba(236, 244, 252, 0.9);
  --footer-text: #5f738c;
  --footer-strong: #16314d;
  --footer-line: rgba(37, 111, 232, 0.16);
}
.site-footer strong{
  color:var(--footer-strong);
  font-weight:700;
}
@media (max-width: 900px){
  .grid-3,.grid-4,.stats,.course-grid{grid-template-columns:1fr 1fr}
}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes pulseGlow{0%,100%{transform:scale(1);opacity:.85}50%{transform:scale(1.08);opacity:1}}
@keyframes scanLine{0%{transform:translateY(-120px)}100%{transform:translateY(120px)}}
.loading-overlay{
  position:fixed;
  inset:0;
  background:rgba(6,12,22,.78);
  backdrop-filter:blur(12px);
  display:none;
  align-items:center;
  justify-content:center;
  z-index:60;
  padding:24px;
}
.loading-overlay.show{display:flex}
.loading-panel{
  width:min(520px, 100%);
  background:linear-gradient(145deg, rgba(15,27,45,.96), rgba(20,36,58,.96));
  border:1px solid rgba(22,199,183,.18);
  border-radius:28px;
  padding:32px 26px;
  text-align:center;
  box-shadow:0 24px 60px rgba(0,0,0,.35);
  position:relative;
  overflow:hidden;
}
body.light .loading-panel{
  background:linear-gradient(145deg, rgba(255,255,255,.98), rgba(237,244,251,.98));
  box-shadow:0 24px 60px rgba(20,53,96,.12);
}
.loading-badge{
  display:inline-flex;
  align-items:center;
  justify-content:center;
  width:88px;
  height:88px;
  border-radius:50%;
  margin:0 auto 18px;
  background:radial-gradient(circle at center, rgba(22,199,183,.24), rgba(47,124,246,.12));
  border:1px solid rgba(22,199,183,.24);
  position:relative;
  animation:pulseGlow 2s ease-in-out infinite;
}
.loading-badge svg{width:42px;height:42px}
.loading-scan{
  position:absolute;
  left:18px;
  right:18px;
  height:90px;
  border-radius:18px;
  background:linear-gradient(180deg, transparent, rgba(22,199,183,.14), transparent);
  animation:scanLine 1.8s linear infinite;
  pointer-events:none;
}
.loading-title{
  font-size:1.65rem;
  font-weight:800;
  margin-bottom:8px;
}
.loading-title .grad{display:inline-block}
.loading-text{
  color:var(--muted);
  line-height:1.8;
  max-width:420px;
  margin:0 auto 18px;
}
.loading-dots{display:inline-flex;gap:7px;justify-content:center;align-items:center}
.loading-dots span{
  width:10px;
  height:10px;
  border-radius:50%;
  background:linear-gradient(135deg,var(--primary),var(--accent));
  animation:pulseGlow 1.2s ease-in-out infinite;
}
.loading-dots span:nth-child(2){animation-delay:.15s}
.loading-dots span:nth-child(3){animation-delay:.3s}
.history-item{background:var(--panel-soft);border:1px solid var(--line);border-radius:16px;padding:20px;margin-bottom:14px;transition:border-color .3s ease, box-shadow .3s ease, transform .3s ease;position:relative}
.history-item:hover{border-color:rgba(22,199,183,.45);box-shadow:0 0 20px rgba(22,199,183,.2), 0 0 40px rgba(22,199,183,.1), 0 8px 32px rgba(0,0,0,.15);transform:translateY(-3px)}
.history-item h4{margin-bottom:8px;display:flex;align-items:center;gap:10px}
.history-item .date{font-size:.85rem;color:var(--muted);margin-bottom:10px}
.history-item .skills-preview{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.history-view-btn{margin-top:14px;padding:10px 20px;font-size:.9rem;border-radius:999px;background:linear-gradient(135deg,var(--primary),var(--accent));color:#fff;border:none;cursor:pointer;font-weight:700;transition:.2s;display:inline-block;-webkit-tap-highlight-color:transparent;touch-action:manipulation}
.history-view-btn:hover{transform:translateY(-1px);opacity:.9}
.history-view-btn:active{transform:scale(.97)}
.history-delete-btn{position:absolute;top:12px;right:12px;width:32px;height:32px;border-radius:50%;background:transparent;color:var(--muted);border:none;cursor:pointer;font-size:1rem;display:flex;align-items:center;justify-content:center;transition:.25s ease;opacity:0;padding:0;-webkit-tap-highlight-color:transparent;touch-action:manipulation}
.history-item:hover .history-delete-btn{opacity:1}
.history-delete-btn:hover{background:var(--danger);color:#fff;transform:scale(1.15)}
.history-delete-btn:active{transform:scale(.95)}
@media (max-width: 768px){
  body{overflow:auto}
  .sidebar{position:fixed;left:-280px;top:0;height:100vh;transition:.25s}
  .sidebar.open{left:0}
  .overlay{display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:15}
  .overlay.show{display:block}
  .mobile-topbar{display:flex}
  .main{width:100%}
  .page{padding:20px 14px 28px}
  .grid-3,.grid-4,.stats,.course-grid,.hero-split{grid-template-columns:1fr}
  .mobile-only{display:flex}
  .drop-zone{padding:40px 20px}
  .hero-visual{min-height:240px}
}
</style>
</head>
<body>

<!-- LOGIN PAGE -->
<div class="auth-page active" id="loginPage">
  <div class="page-bg-decor top-right"></div>
  <div class="page-bg-decor bottom-left"></div>
  <div class="auth-form-side" style="flex:1">
    <div class="auth-container">
      <div class="auth-logo">
        <h1>SkillXray</h1>
        <p>Sign in to your account</p>
      </div>
      <form class="auth-form" id="loginForm">
        <label>Email</label>
        <input type="email" id="loginEmail" placeholder="your@email.com" required>
        <label>Password</label>
        <input type="password" id="loginPassword" placeholder="Enter your password" required>
        <div class="auth-error hidden" id="loginError"></div>
        <button type="submit" class="btn btn-primary" style="justify-content:center">Sign In</button>
      </form>
      <div class="auth-switch">
        Don't have an account? <a id="goToRegister">Create one</a>
      </div>
    </div>
  </div>
</div>

<!-- REGISTER PAGE -->
<div class="auth-page" id="registerPage">
  <div class="page-bg-decor top-right"></div>
  <div class="page-bg-decor bottom-left"></div>
  <div class="auth-form-side" style="flex:1">
    <div class="auth-container">
      <div class="auth-logo">
        <h1>SkillXray</h1>
        <p>Create your account</p>
      </div>
      <form class="auth-form" id="registerForm">
        <label>Username</label>
        <input type="text" id="registerUsername" placeholder="Choose a username" required>
        <label>Email</label>
        <input type="email" id="registerEmail" placeholder="your@email.com" required>
        <label>Password</label>
        <input type="password" id="registerPassword" placeholder="Min 6 characters" required minlength="6">
        <div class="auth-error hidden" id="registerError"></div>
        <button type="submit" class="btn btn-primary" style="justify-content:center">Create Account</button>
      </form>
      <div class="auth-switch">
        Already have an account? <a id="goToLogin">Sign in</a>
      </div>
    </div>
  </div>
</div>

<!-- MAIN DASHBOARD (hidden until login) -->
<div class="cursor-ring" id="cursorRing"></div>
<div class="app" id="mainApp">
  <aside class="sidebar" id="sidebar">
    <div>
      <div class="brand">
        <img src="data:image/jpeg;base64,__LOGO_BASE64__" alt="SkillXray Logo">
        <div>
          <div class="brand-title">SkillXray</div>
          <div class="brand-sub">Analyzer Platform</div>
        </div>
      </div>

      <div class="nav-links">
        <button class="nav-btn active" data-page="homePage">
          <div class="nav-icon">🏠</div>
          <div><div class="nav-title">Home</div></div>
        </button>
        <button class="nav-btn" data-page="uploadPage">
          <div class="nav-icon">📤</div>
          <div><div class="nav-title">Resume Upload</div></div>
        </button>
        <button class="nav-btn" data-page="coursesPage">
          <div class="nav-icon">📚</div>
          <div><div class="nav-title">Learning Paths</div></div>
        </button>
        <button class="nav-btn" data-page="historyPage" id="historyNavBtn" style="display:none">
          <div class="nav-icon">📊</div>
          <div><div class="nav-title">History</div></div>
        </button>
      </div>
    </div>

    <div class="sidebar-bottom">
      <div style="padding:12px;background:var(--panel-2);border-radius:12px;margin-bottom:12px">
        <div style="font-size:.8rem;color:var(--muted);margin-bottom:4px">Logged in as</div>
        <div style="font-weight:600;font-size:.95rem" id="sidebarUsername"></div>
      </div>
      <button class="btn btn-secondary" style="width:100%;font-size:.9rem" id="logoutBtn">🚪 Logout</button>
      <button class="theme-toggle" id="themeToggleDesktop" title="Toggle theme" style="margin-top:12px">🌙</button>
    </div>
  </aside>

  <div class="overlay" id="overlay"></div>

  <main class="main">
    <div class="mobile-topbar">
      <button class="mobile-menu-btn" id="menuBtn">☰</button>
      <div class="title">SkillXray</div>
      <div class="mobile-actions">
        <button class="mobile-theme-toggle" id="themeToggleMobile" title="Toggle theme">🌙</button>
      </div>
    </div>

    <section class="page active" id="homePage">
      <div class="page-bg-decor top-right"></div>
      <div class="page-bg-decor bottom-left"></div>
      <div class="container">
        <div class="hero-card">
          <div class="hero-split">
            <div class="hero-copy">
              <h1>Welcome to <span class="grad">SkillXray</span></h1>
              <p class="subtitle">SkillXray helps users understand how well their resume matches technical job roles, identifies missing skills, and recommends learning resources to improve those gaps. It is useful for students, graduates, and professionals who want a clear roadmap for career growth through the Home, Resume Upload, and Learning Paths dashboards.</p>
              <div class="stats">
                <div class="stat"><strong>57+</strong><span>Skills recognized</span></div>
                <div class="stat"><strong>25</strong><span>Job roles</span></div>
                <div class="stat"><strong>3</strong><span>Main dashboards</span></div>
                <div class="stat"><strong>1</strong><span>Career roadmap</span></div>
              </div>
              <div class="cta-row" style="justify-content:center">
                <button class="btn btn-primary" id="goUploadBtn">Get Started</button>
              </div>
            </div>
            <div class="hero-visual" aria-hidden="true">
              <svg viewBox="0 0 520 360" xmlns="http://www.w3.org/2000/svg">
                <defs>
                  <linearGradient id="heroGrad" x1="84" y1="54" x2="430" y2="290" gradientUnits="userSpaceOnUse">
                    <stop stop-color="#16C7B7"/>
                    <stop offset="1" stop-color="#2F7CF6"/>
                  </linearGradient>
                </defs>
                <rect x="72" y="44" width="376" height="268" rx="24" fill="rgba(10,18,32,.78)" stroke="rgba(255,255,255,.08)"/>
                <rect x="96" y="76" width="132" height="182" rx="18" fill="rgba(255,255,255,.04)" stroke="rgba(255,255,255,.07)"/>
                <rect x="112" y="98" width="74" height="10" rx="5" fill="url(#heroGrad)"/>
                <rect x="112" y="122" width="88" height="8" rx="4" fill="rgba(255,255,255,.12)"/>
                <rect x="112" y="140" width="76" height="8" rx="4" fill="rgba(255,255,255,.12)"/>
                <rect x="112" y="168" width="84" height="24" rx="12" fill="rgba(22,199,183,.14)"/>
                <rect x="112" y="202" width="90" height="24" rx="12" fill="rgba(47,124,246,.16)"/>
                <rect x="248" y="76" width="176" height="74" rx="18" fill="rgba(255,255,255,.04)" stroke="rgba(255,255,255,.07)"/>
                <circle cx="287" cy="113" r="19" fill="rgba(22,199,183,.16)"/>
                <path d="M279 113l6 6 11-14" stroke="url(#heroGrad)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
                <rect x="316" y="98" width="84" height="10" rx="5" fill="rgba(255,255,255,.16)"/>
                <rect x="316" y="118" width="66" height="8" rx="4" fill="rgba(255,255,255,.12)"/>
                <rect x="248" y="168" width="176" height="90" rx="18" fill="rgba(255,255,255,.04)" stroke="rgba(255,255,255,.07)"/>
                <rect x="272" y="220" width="18" height="22" rx="6" fill="url(#heroGrad)"/>
                <rect x="302" y="196" width="18" height="46" rx="6" fill="rgba(22,199,183,.55)"/>
                <rect x="332" y="182" width="18" height="60" rx="6" fill="rgba(47,124,246,.65)"/>
                <rect x="362" y="206" width="18" height="36" rx="6" fill="rgba(22,199,183,.38)"/>
                <circle cx="392" cy="98" r="42" fill="rgba(47,124,246,.10)"/>
                <path d="M382 98h20M392 88v20" stroke="url(#heroGrad)" stroke-width="4" stroke-linecap="round"/>
              </svg>
            </div>
          </div>
        </div>

        <h2 class="section-title">About SkillXray</h2>
        <div class="grid-3">
          <div class="info-card"><h3>What is SkillXray?</h3><p>SkillXray is a resume-based analysis platform that compares a user's technical skills with job-role requirements and presents the journey through three focused dashboards: Home, Resume Upload, and Learning Paths.</p></div>
          <div class="info-card"><h3>Why is it important?</h3><p>Many users do not know which skills are missing for their target role. SkillXray reduces confusion by using the Resume Upload dashboard to clearly show role match, aligned skills, and skill gaps.</p></div>
          <div class="info-card"><h3>How is it useful?</h3><p>SkillXray does more than suggest roles. After analysis in the Resume Upload dashboard, the Learning Paths dashboard helps users improve by connecting each missing skill with relevant learning resources.</p></div>
        </div>

        <h2 class="section-title">How It Works</h2>
        <div class="grid-4">
          <div class="info-card"><h3>1. Start from Home</h3><p>The Home dashboard introduces SkillXray, explains its importance, and guides users through the platform workflow.</p></div>
          <div class="info-card"><h3>2. Use Resume Upload</h3><p>The Resume Upload dashboard accepts PDF, DOCX, DOC, TXT, or image files (PNG, JPG, JPEG) and extracts relevant technical skills using OCR for images.</p></div>
          <div class="info-card"><h3>3. Review Role Match</h3><p>SkillXray calculates role match, identifies aligned skills, and highlights skill gaps for the most suitable job roles.</p></div>
          <div class="info-card"><h3>4. Explore Learning Paths</h3><p>The Learning Paths dashboard recommends courses and learning resources for each missing skill identified in the analysis.</p></div>
        </div>
        <div class="site-footer"><strong>© 2026 SkillXray.</strong> All rights reserved.</div>
      </div>
    </section>

    <section class="page" id="uploadPage">
      <div class="page-bg-decor top-right"></div>
      <div class="page-bg-decor bottom-left"></div>
      <div class="container">
        <div class="upload-card">
          <div class="upload-header">
            <h2>Upload Resume</h2>
            <p>Upload your resume to evaluate role alignment and identify learning opportunities. Results will display role match, aligned skills, and skill gaps on the same page.</p>
          </div>

          <div class="drop-zone" id="dropZone">
            <div aria-hidden="true" style="display:flex;justify-content:center">
              <svg width="70" height="70" viewBox="0 0 80 80" fill="none" xmlns="http://www.w3.org/2000/svg">
                <rect x="14" y="22" width="52" height="40" rx="14" fill="rgba(22,199,183,.10)" stroke="rgba(22,199,183,.35)" stroke-width="2"/>
                <path d="M40 18V44" stroke="url(#gradUpload)" stroke-width="5" stroke-linecap="round"/>
                <path d="M29 29L40 18L51 29" stroke="url(#gradUpload)" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
                <rect x="25" y="50" width="30" height="4.5" rx="2.25" fill="rgba(47,124,246,.75)"/>
                <defs>
                  <linearGradient id="gradUpload" x1="29" y1="18" x2="54" y2="44" gradientUnits="userSpaceOnUse">
                    <stop stop-color="#16C7B7"/>
                    <stop offset="1" stop-color="#2F7CF6"/>
                  </linearGradient>
                </defs>
              </svg>
            </div>
            <h3>Drag and drop your resume here</h3>
            <p>or click to browse files</p>
            <p style="margin-top:8px;font-size:.78rem;opacity:.7">Supports PDF, DOCX, TXT, and images (PNG, JPG, JPEG)</p>
            <input type="file" id="resumeFile" accept=".pdf,.docx,.doc,.txt,.png,.jpg,.jpeg,.bmp,.tiff,.tif,.webp" class="hidden">
          </div>

          <div class="file-pill hidden" id="filePill"><span>Selected:</span> <strong id="fileNameText"></strong></div>
          <div class="upload-actions">
            <button class="btn btn-primary" id="analyzeBtn" disabled>Analyze Resume</button>
          </div>
          <div class="status" id="statusMsg"></div>

          <div class="results-wrap hidden" id="resultsWrap">
            <div class="skills-wrap">
              <h3>Identified Skills</h3>
              <div class="chips" id="skillsGrid"></div>
            </div>

            <h3 style="margin-bottom:14px">Matching Job Roles</h3>
            <div class="results-grid" id="jobsList"></div>

            <div class="upload-actions" style="margin-top:28px">
              <button class="btn btn-secondary hidden" id="analyzeAnotherBtn">Analyze Another Resume</button>
            </div>
          </div>
        </div>
        <div class="site-footer"><strong>© 2026 SkillXray.</strong> All rights reserved.</div>
      </div>
    </section>

    <section class="page" id="coursesPage">
      <div class="page-bg-decor top-right"></div>
      <div class="page-bg-decor bottom-left"></div>
      <div class="container">
        <div id="coursesEmpty" class="empty-card">
          <h2 style="margin-bottom:10px">Upload a resume to continue</h2>
          <p class="muted">Upload a resume to view personalized learning recommendations based on your identified skill gaps.</p>
          <div class="cta-row" style="justify-content:center">
            <button class="btn btn-primary" id="emptyGoUpload">Go to Upload</button>
          </div>
        </div>

        <div id="coursesContent" class="hidden">
          <div class="hero-card" style="padding:24px;margin-bottom:20px">
            <h2>Recommended <span class="grad">Learning Paths</span></h2>
            <p class="subtitle" style="max-width:none">These suggestions are generated only from the missing skills found in the uploaded resume analysis.</p>
          </div>
          <div class="course-grid" id="courseGrid"></div>
        </div>
        <div class="site-footer"><strong>© 2026 SkillXray.</strong> All rights reserved.</div>
      </div>
    </section>

    <section class="page" id="historyPage">
      <div class="page-bg-decor top-right"></div>
      <div class="page-bg-decor bottom-left"></div>
      <div class="container">
        <div class="hero-card" style="padding:24px;margin-bottom:20px">
          <h2>Resume Analysis <span class="grad">History</span></h2>
          <p class="subtitle" style="max-width:none">View your past resume analyses and track your skill growth over time.</p>
        </div>
        <div id="historyContent">
          <div class="empty-card" id="historyEmpty">
            <h3 style="margin-bottom:10px">No analyses yet</h3>
            <p class="muted">Upload a resume to see your analysis history here.</p>
            <div class="cta-row" style="justify-content:center;margin-top:16px">
              <button class="btn btn-primary" id="historyGoUpload">Go to Upload</button>
            </div>
          </div>
          <div id="historyList" class="hidden"></div>
        </div>
        <div class="site-footer"><strong>© 2026 SkillXray.</strong> All rights reserved.</div>
      </div>
    </section>
  </main>
</div>

<div class="loading-overlay" id="loadingOverlay">
  <div class="loading-panel">
    <div class="loading-scan"></div>
    <div class="loading-badge" aria-hidden="true">
      <svg viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
        <circle cx="32" cy="32" r="19" stroke="url(#scanGrad)" stroke-width="4"/>
        <path d="M20 42L28 34L33 39L45 26" stroke="url(#scanGrad)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
        <defs>
          <linearGradient id="scanGrad" x1="18" y1="20" x2="47" y2="45" gradientUnits="userSpaceOnUse">
            <stop stop-color="#16C7B7"/>
            <stop offset="1" stop-color="#2F7CF6"/>
          </linearGradient>
        </defs>
      </svg>
    </div>
    <div class="loading-title"><span class="grad">SkillXray</span> is analyzing your resume</div>
    <div class="loading-text" id="loadingText">Reading your resume...</div>
    <script>
    (function(){
      var msgs = [
        'Reading your resume...',
        'Extracting skills...',
        'Scanning for image text (OCR)...',
        'Matching job roles...',
        'Finding course recommendations...',
        'Almost done...'
      ];
      var idx = 0;
      window._loadingInterval = setInterval(function(){
        idx = (idx + 1) % msgs.length;
        var el = document.getElementById('loadingText');
        if(el) el.textContent = msgs[idx];
      }, 2500);
    })();
    </script>
    <div class="loading-dots" aria-hidden="true"><span></span><span></span><span></span></div>
  </div>
</div>

<script>
(function(){
  const state = {
    analysis: null,
    file: null,
    focusSkill: null
  };

  // Auth page elements
  const loginPage = document.getElementById('loginPage');
  const registerPage = document.getElementById('registerPage');
  const mainApp = document.getElementById('mainApp');
  const loginForm = document.getElementById('loginForm');
  const registerForm = document.getElementById('registerForm');
  const loginError = document.getElementById('loginError');
  const registerError = document.getElementById('registerError');
  const goToRegister = document.getElementById('goToRegister');
  const goToLogin = document.getElementById('goToLogin');
  const sidebarUsername = document.getElementById('sidebarUsername');
  const logoutBtn = document.getElementById('logoutBtn');
  const historyNavBtn = document.getElementById('historyNavBtn');

  // Page switching functions
  function showLoginPage(){
    loginPage.classList.add('active');
    registerPage.classList.remove('active');
    mainApp.classList.remove('active');
  }

  function showRegisterPage(){
    registerPage.classList.add('active');
    loginPage.classList.remove('active');
    mainApp.classList.remove('active');
  }

  function showMainApp(user){
    loginPage.classList.remove('active');
    registerPage.classList.remove('active');
    mainApp.classList.add('active');
    if(user && sidebarUsername){
      sidebarUsername.textContent = user.username;
    }
    // History nav is always visible when logged in
    if(historyNavBtn) historyNavBtn.style.display = 'flex';
  }

  // Auth navigation
  if(goToRegister) goToRegister.addEventListener('click', showRegisterPage);
  if(goToLogin) goToLogin.addEventListener('click', showLoginPage);

  // Login form
  if(loginForm){
    loginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      loginError.classList.add('hidden');
      const email = document.getElementById('loginEmail').value;
      const password = document.getElementById('loginPassword').value;

      try{
        const res = await fetch('/api/auth/login', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({email, password})
        });
        const data = await res.json();
        if(!res.ok){
          loginError.textContent = data.error || 'Login failed';
          loginError.classList.remove('hidden');
          return;
        }
        loginForm.reset();
        showMainApp(data.user);
      }catch(err){
        loginError.textContent = 'Cannot connect to server';
        loginError.classList.remove('hidden');
      }
    });
  }

  // Register form
  if(registerForm){
    registerForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      registerError.classList.add('hidden');
      const username = document.getElementById('registerUsername').value;
      const email = document.getElementById('registerEmail').value;
      const password = document.getElementById('registerPassword').value;

      try{
        const res = await fetch('/api/auth/register', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({username, email, password})
        });
        const data = await res.json();
        if(!res.ok){
          registerError.textContent = data.error || 'Registration failed';
          registerError.classList.remove('hidden');
          return;
        }
        registerForm.reset();
        showMainApp(data.user);
      }catch(err){
        registerError.textContent = 'Cannot connect to server';
        registerError.classList.remove('hidden');
      }
    });
  }

  // Logout
  if(logoutBtn){
    logoutBtn.addEventListener('click', async () => {
      try{
        await fetch('/api/auth/logout', {method: 'POST'});
      }catch(e){}
      showLoginPage();
    });
  }

  // Check auth status on page load
  async function checkAuthStatus(){
    try{
      const res = await fetch('/api/auth/status');
      const data = await res.json();
      if(data.logged_in){
        showMainApp(data.user);
      } else {
        showLoginPage();
      }
    }catch(e){
      showLoginPage();
    }
  }

  const pages = document.querySelectorAll('.page');
  const navBtns = document.querySelectorAll('.nav-btn');
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('overlay');
  const menuBtn = document.getElementById('menuBtn');
  const loadingOverlay = document.getElementById('loadingOverlay');
  const cursorRing = document.getElementById('cursorRing');

  function openSidebar(){ sidebar.classList.add('open'); overlay.classList.add('show'); }
  function closeSidebar(){ sidebar.classList.remove('open'); overlay.classList.remove('show'); }
  if(menuBtn) menuBtn.addEventListener('click', openSidebar);
  overlay.addEventListener('click', closeSidebar);

  function showPage(pageId){
    pages.forEach(p => p.classList.remove('active'));
    navBtns.forEach(b => b.classList.remove('active'));

    const pageEl = document.getElementById(pageId);
    if(pageEl) pageEl.classList.add('active');

    navBtns.forEach(b => {
      if(b.dataset.page === pageId) b.classList.add('active');
    });

    closeSidebar();

    if(pageId === 'coursesPage' && state.focusSkill){
      setTimeout(() => {
        const target = document.querySelector(`[data-skill-card="${state.focusSkill}"]`);
        if(target){
          target.scrollIntoView({ behavior:'smooth', block:'center' });
          target.classList.add('course-focus');
          setTimeout(() => target.classList.remove('course-focus'), 1800);
        }
      }, 150);
    }
  }

  function showLoadingOverlay(){
    loadingOverlay.classList.add('show');
  }

  function hideLoadingOverlay(){
    loadingOverlay.classList.remove('show');
    if(window._loadingInterval) { clearInterval(window._loadingInterval); window._loadingInterval = null; }
  }

  navBtns.forEach(btn => btn.addEventListener('click', () => showPage(btn.dataset.page)));
  const goUploadBtn = document.getElementById('goUploadBtn');
  const goCoursesBtn = document.getElementById('goCoursesBtn');
  const emptyGoUpload = document.getElementById('emptyGoUpload');

  if(goUploadBtn) goUploadBtn.addEventListener('click', () => showPage('uploadPage'));
  if(goCoursesBtn) goCoursesBtn.addEventListener('click', () => showPage('coursesPage'));
  if(emptyGoUpload) emptyGoUpload.addEventListener('click', () => showPage('uploadPage'));

  const themeToggleDesktop = document.getElementById('themeToggleDesktop');
  const themeToggleMobile = document.getElementById('themeToggleMobile');

  if(cursorRing){
    document.addEventListener('mousemove', function(e){
      cursorRing.style.left = e.clientX + 'px';
      cursorRing.style.top = e.clientY + 'px';
      cursorRing.classList.add('active');
    });

    document.addEventListener('mouseleave', function(){
      cursorRing.classList.remove('active');
      cursorRing.classList.remove('hover');
    });

    document.querySelectorAll('button,a,.nav-btn,.drop-zone,.theme-toggle,.mobile-menu-btn,.mobile-theme-toggle').forEach(function(el){
      el.addEventListener('mouseenter', function(){ cursorRing.classList.add('hover'); });
      el.addEventListener('mouseleave', function(){ cursorRing.classList.remove('hover'); });
    });
  }

  function updateThemeIcons(light){
    const icon = light ? '☀️' : '🌙';
    if(themeToggleDesktop) themeToggleDesktop.textContent = icon;
    if(themeToggleMobile) themeToggleMobile.textContent = icon;
  }

  function setTheme(light){
    if(light) document.body.classList.add('light');
    else document.body.classList.remove('light');
    updateThemeIcons(light);
    try{ localStorage.setItem('skillxray_theme', light ? 'light' : 'dark'); }catch(e){}
  }

  try{ setTheme(localStorage.getItem('skillxray_theme') === 'light'); }catch(e){ setTheme(false); }

  if(themeToggleDesktop){
    themeToggleDesktop.addEventListener('click', function(){
      setTheme(!document.body.classList.contains('light'));
    });
  }

  if(themeToggleMobile){
    themeToggleMobile.addEventListener('click', function(){
      setTheme(!document.body.classList.contains('light'));
    });
  }

  const dropZone = document.getElementById('dropZone');
  const fileInput = document.getElementById('resumeFile');
  const filePill = document.getElementById('filePill');
  const fileNameText = document.getElementById('fileNameText');
  const analyzeBtn = document.getElementById('analyzeBtn');
  const statusMsg = document.getElementById('statusMsg');
  const resultsWrap = document.getElementById('resultsWrap');
  const skillsGrid = document.getElementById('skillsGrid');
  const jobsList = document.getElementById('jobsList');
  const analyzeAnotherBtn = document.getElementById('analyzeAnotherBtn');
  const coursesEmpty = document.getElementById('coursesEmpty');
  const coursesContent = document.getElementById('coursesContent');
  const courseGrid = document.getElementById('courseGrid');

  dropZone.addEventListener('click', () => fileInput.click());
  ['dragenter','dragover'].forEach(evt => dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.add('drag'); }));
  ['dragleave','drop'].forEach(evt => dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.remove('drag'); }));
  dropZone.addEventListener('drop', e => {
    const file = e.dataTransfer.files[0];
    if(file) pickFile(file);
  });
  fileInput.addEventListener('change', () => {
    const file = fileInput.files[0];
    if(file) pickFile(file);
  });

  function pickFile(file){
    const ext = file.name.split('.').pop().toLowerCase();
    if(!['pdf','docx','doc','txt','png','jpg','jpeg','bmp','tiff','tif','webp'].includes(ext)){
      statusMsg.textContent = 'Unsupported file format. Please upload PDF, DOCX, DOC, TXT, or an image (PNG, JPG, JPEG).';
      return;
    }
    state.file = file;
    fileNameText.textContent = file.name;
    filePill.classList.remove('hidden');
    analyzeBtn.disabled = false;
    statusMsg.textContent = '';
  }

  analyzeBtn.addEventListener('click', async function(){
    if(!state.file) return;
    if(analyzeAnotherBtn) analyzeAnotherBtn.classList.add('hidden');
    analyzeBtn.disabled = true;
    analyzeBtn.classList.add('btn-analyzing');
    analyzeBtn.textContent = 'Analyzing';
    statusMsg.textContent = 'Analyzing your resume and preparing best matching job roles...';
    showLoadingOverlay();

    const formData = new FormData();
    formData.append('resume', state.file);

    try{
      const res = await fetch('/api/recommend', { method:'POST', body:formData });
      const data = await res.json();
      if(!res.ok || data.error){
        statusMsg.textContent = data.error || 'Failed to analyze resume.';
        return;
      }
      state.analysis = data;
      renderResults(data);
      renderCourses(data);
      if(analyzeAnotherBtn) analyzeAnotherBtn.classList.remove('hidden');
      statusMsg.textContent = 'Analysis completed successfully.';
    }catch(err){
      statusMsg.textContent = 'Cannot connect to server. Make sure app.py is running.';
    }finally{
      hideLoadingOverlay();
      analyzeBtn.disabled = false;
      analyzeBtn.classList.remove('btn-analyzing');
      analyzeBtn.textContent = 'Analyze Resume';
    }
  });

  function renderResults(data){
    resultsWrap.classList.remove('hidden');
    skillsGrid.innerHTML = '';
    jobsList.innerHTML = '';

    (data.skills_found || []).forEach(skill => {
      const chip = document.createElement('span');
      chip.className = 'chip ok';
      chip.textContent = skill;
      skillsGrid.appendChild(chip);
    });

    const validJobs = (data.jobs || []).filter(job => Number(job.skill_match_pct || 0) > 0);

    if(!validJobs.length){
      jobsList.innerHTML = '<div class="empty-card"><h3 style="margin-bottom:10px">No suitable matching roles found</h3><p class="muted">Try uploading a resume with more relevant technical skills to get better job role recommendations.</p></div>';
      showPage('uploadPage');
      return;
    }

    validJobs.forEach(job => {
      const card = document.createElement('div');
      card.className = 'result-card';
      card.innerHTML = `
        <div class="result-top">
          <div class="role">${job.title}</div>
          <div class="match-badge">Role Match: ${job.skill_match_pct}%</div>
        </div>
        <div>
          <div class="label">Aligned Skills</div>
          <div class="chips">
            ${(job.matching_skills && job.matching_skills.length)
              ? job.matching_skills.map(s => `<span class="chip ok">${s}</span>`).join('')
              : '<span class="muted">No matching skills found</span>'}
          </div>
        </div>
        <div>
          <div class="label">Skill Gaps</div>
          <div class="chips">
            ${(job.missing_skills && job.missing_skills.length)
              ? job.missing_skills.map(s => `<span class="chip miss">${s}</span>`).join('')
              : '<span class="muted">No missing skills</span>'}
          </div>
        </div>
        <div class="cta-row" style="margin-top:16px;flex-direction:column;align-items:flex-start">
          <div class="muted" style="font-size:.9rem">Recommended learning resources:</div>
          <div class="chips">
            ${(job.missing_skills && job.missing_skills.length)
              ? job.missing_skills.map(s => `<button type="button" class="chip miss go-skill-btn" data-skill="${String(s).toLowerCase()}">${s}</button>`).join('')
              : '<span class="muted">No missing skills</span>'}
          </div>
        </div>
      `;
      card.querySelectorAll('.go-skill-btn').forEach(btn => {
        btn.addEventListener('click', () => {
          state.focusSkill = btn.dataset.skill || null;
          showPage('coursesPage');
        });
      });
      jobsList.appendChild(card);
    });

    showPage('uploadPage');
  }

  if(analyzeAnotherBtn){
    analyzeAnotherBtn.addEventListener('click', function(){
      state.analysis = null;
      state.file = null;
      state.focusSkill = null;
      fileInput.value = '';
      fileNameText.textContent = '';
      filePill.classList.add('hidden');
      resultsWrap.classList.add('hidden');
      jobsList.innerHTML = '';
      skillsGrid.innerHTML = '';
      statusMsg.textContent = '';
      analyzeBtn.disabled = true;
      analyzeAnotherBtn.classList.add('hidden');
      coursesContent.classList.add('hidden');
      coursesEmpty.classList.remove('hidden');
      courseGrid.innerHTML = '';
      showPage('uploadPage');
    });
  }

  function renderCourses(data){
    const jobs = data.jobs || [];
    const map = {};

    jobs.forEach(job => {
      (job.suggestions || []).forEach(item => {
        const key = (item.skill || '').toLowerCase();
        if(!key) return;
        if(!map[key]){
          map[key] = {
            skill: item.skill,
            course: item.course || ('Learn ' + item.skill),
            platform: item.platform || 'Online Platform',
            link: item.link || '',
            certificate: item.certificate || 'Free Learning Available',
            roles: new Set(),
            count: 0
          };
        }
        map[key].roles.add(job.title);
        map[key].count += 1;
      });
    });

    const list = Object.values(map).map(item => {
      const roleCount = item.roles.size;
      let priority = 'low';
      if(roleCount >= 3) priority = 'high';
      else if(roleCount >= 2) priority = 'medium';
      return { ...item, roleCount, priority };
    }).sort((a,b) => b.roleCount - a.roleCount);

    if(!list.length){
      coursesEmpty.classList.remove('hidden');
      coursesContent.classList.add('hidden');
      courseGrid.innerHTML = '';
      return;
    }

    coursesEmpty.classList.add('hidden');
    coursesContent.classList.remove('hidden');
    courseGrid.innerHTML = '';

    list.forEach(item => {
      const card = document.createElement('div');
      card.className = 'course-card';
      card.setAttribute('data-skill-card', String(item.skill || '').toLowerCase());
      const label = item.priority === 'high' ? 'HIGH' : item.priority === 'medium' ? 'MEDIUM' : 'LOW';
      card.innerHTML = `
        <h3>${item.skill} <span class="priority ${item.priority}">${label}</span></h3>
        <div class="course-meta"><strong>Required for:</strong> ${item.roleCount} matching role${item.roleCount > 1 ? 's' : ''}</div>
        <div class="course-meta"><strong>Recommended Course:</strong> ${item.course}</div>
        <div class="course-meta"><strong>Platform:</strong> ${item.platform}</div>
        <div class="course-meta"><strong>Access:</strong> ${item.certificate}</div>
        ${item.link ? `<div class="cta-row" style="margin-top:14px"><a class="btn btn-primary" href="${item.link}" target="_blank" rel="noopener noreferrer">Access Course</a></div>` : ''}
      `;
      courseGrid.appendChild(card);
    });
  }


  // History page
  function restoreAnalysis(a){
    // Reconstruct the analysis data object from stored history
    const skills = Array.isArray(a.skills) ? a.skills : [];
    const jobs = Array.isArray(a.job_matches) ? a.job_matches : [];

    const data = {
      status: 'success',
      skills_found: skills,
      total_skills: skills.length,
      total_jobs_matched: jobs.length,
      jobs: jobs,
      best_match: jobs.length ? {
        title: jobs[0].title,
        company: jobs[0].company,
        skill_match_pct: jobs[0].skill_match_pct
      } : null
    };

    // Store in state and render
    state.analysis = data;
    renderResults(data);
    renderCourses(data);

    // Show upload page with results
    showPage('uploadPage');

    // Scroll to results
    setTimeout(() => {
      const resultsWrap = document.getElementById('resultsWrap');
      if(resultsWrap) resultsWrap.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 200);
  }

  async function loadHistory(){
    const historyList = document.getElementById('historyList');
    const historyEmpty = document.getElementById('historyEmpty');
    if(!historyList || !historyEmpty) return;

    try{
      const res = await fetch('/api/history');
      if(!res.ok){
        historyEmpty.classList.remove('hidden');
        historyList.classList.add('hidden');
        return;
      }
      const data = await res.json();
      const analyses = data.analyses || [];

      if(!analyses.length){
        historyEmpty.classList.remove('hidden');
        historyList.classList.add('hidden');
        return;
      }

      historyEmpty.classList.add('hidden');
      historyList.classList.remove('hidden');
      historyList.innerHTML = '';

      analyses.forEach(a => {
        const item = document.createElement('div');
        item.className = 'history-item';
        // Parse timestamp as UTC and convert to local time
        let dateStr = a.analyzed_at;
        if(dateStr && !dateStr.endsWith('Z') && !dateStr.includes('+')){
          dateStr += ' UTC';
        }
        const date = new Date(dateStr).toLocaleString('en-IN', {
          timeZone: 'Asia/Kolkata',
          year: 'numeric',
          month: 'short',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
          hour12: true
        });
        const skills = Array.isArray(a.skills) ? a.skills : [];
        const jobs = Array.isArray(a.job_matches) ? a.job_matches : [];
        const topJob = jobs.length ? jobs[0] : null;

        item.innerHTML = `
          <button class="history-delete-btn" data-analysis-id="${a.id}" title="Delete this analysis">✕</button>
          <h4>📄 ${a.filename}</h4>
          <div class="date">${date}</div>
          <div><strong>Skills found:</strong> ${skills.length}</div>
          ${topJob ? `<div><strong>Best match:</strong> ${topJob.title} (${topJob.skill_match_pct}%)</div>` : ''}
          <div class="skills-preview">
            ${skills.slice(0, 8).map(s => `<span class="chip ok" style="font-size:.8rem;padding:4px 10px">${s}</span>`).join('')}
            ${skills.length > 8 ? `<span class="muted" style="font-size:.8rem">+${skills.length - 8} more</span>` : ''}
          </div>
          <button class="history-view-btn" data-analysis-id="${a.id}">📊 View Full Analysis</button>
        `;

        // Click handler for viewing full analysis — ONLY on the button
        const viewBtn = item.querySelector('.history-view-btn');
        viewBtn.addEventListener('click', (e) => {
          e.preventDefault();
          e.stopPropagation();
          restoreAnalysis(a);
        });

        // Click handler for deleting analysis
        const deleteBtn = item.querySelector('.history-delete-btn');
        deleteBtn.addEventListener('click', async (e) => {
          e.preventDefault();
          e.stopPropagation();
          if(!confirm('Delete this analysis? This cannot be undone.')) return;
          try{
            const res = await fetch(`/api/history/${a.id}`, { method: 'DELETE' });
            if(res.ok){
              item.style.transition = 'opacity .3s ease, transform .3s ease';
              item.style.opacity = '0';
              item.style.transform = 'translateX(-20px)';
              setTimeout(() => {
                item.remove();
                // Show empty state if no items left
                const remaining = document.querySelectorAll('.history-item');
                if(remaining.length === 0){
                  document.getElementById('historyEmpty').classList.remove('hidden');
                  document.getElementById('historyList').classList.add('hidden');
                }
              }, 300);
            }
          }catch(err){
            alert('Failed to delete. Please try again.');
          }
        });

        // Block click/touch events from bubbling on the card itself
        item.addEventListener('click', (e) => {
          e.stopPropagation();
        });

        historyList.appendChild(item);
      });
    }catch(e){
      historyEmpty.classList.remove('hidden');
      historyList.classList.add('hidden');
    }
  }

  // Load history when history page is shown
  const origShowPage = showPage;
  // Override showPage to load history
  const _origNavClick = function(btn){
    if(btn.dataset.page === 'historyPage') loadHistory();
  };
  navBtns.forEach(btn => {
    btn.addEventListener('click', () => _origNavClick(btn));
  });

  // Check auth on page load
  checkAuthStatus();
})();
</script>
</body>
</html>'''


def check_embeddings():
    try:
        from job_recommender import get_embedding_model
        model = get_embedding_model()
        return model is not None
    except Exception:
        return False


# ============================================================
# AUTH ROUTES
# ============================================================
@app.route('/api/auth/register', methods=['POST'])
def api_register():
    """Register a new user."""
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        email = data.get('email', '').strip()
        password = data.get('password', '')
        
        if not username or not email or not password:
            return jsonify({"error": "All fields are required"}), 400
        
        if len(password) < 6:
            return jsonify({"error": "Password must be at least 6 characters"}), 400
        
        user_id = create_user(username, email, password)
        if user_id is None:
            return jsonify({"error": "Username or email already exists"}), 400
        
        # Auto-login after registration
        session['user_id'] = user_id
        session['username'] = username
        session['email'] = email
        
        return jsonify({
            "success": True,
            "user": {"id": user_id, "username": username, "email": email}
        })
    except Exception as e:
        log.error(f"[REGISTER] Error: {e}")
        return jsonify({"error": "Registration failed"}), 500


@app.route('/api/auth/login', methods=['POST'])
def api_login():
    """Login user."""
    try:
        data = request.get_json()
        email = data.get('email', '').strip()
        password = data.get('password', '')
        
        if not email or not password:
            return jsonify({"error": "Email and password are required"}), 400
        
        user = authenticate_user(email, password)
        if user is None:
            return jsonify({"error": "Invalid email or password"}), 401
        
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['email'] = user['email']
        
        return jsonify({
            "success": True,
            "user": {"id": user['id'], "username": user['username'], "email": user['email']}
        })
    except Exception as e:
        log.error(f"[LOGIN] Error: {e}")
        return jsonify({"error": "Login failed"}), 500


@app.route('/api/auth/logout', methods=['POST'])
def api_logout():
    """Logout user."""
    session.clear()
    return jsonify({"success": True})


@app.route('/api/auth/status')
def api_auth_status():
    """Get current user status."""
    if 'user_id' in session:
        return jsonify({
            "logged_in": True,
            "user": {
                "id": session['user_id'],
                "username": session['username'],
                "email": session['email']
            }
        })
    return jsonify({"logged_in": False})


@app.route('/api/history')
def api_history():
    """Get user's resume analysis history."""
    if 'user_id' not in session:
        return jsonify({"error": "Login required"}), 401
    
    analyses = get_user_analyses(session['user_id'])
    
    # Parse JSON strings back to objects
    for analysis in analyses:
        try:
            import json
            analysis['skills'] = json.loads(analysis['skills'])
            analysis['job_matches'] = json.loads(analysis['job_matches']) if analysis['job_matches'] else []
        except:
            pass
    
    return jsonify({"analyses": analyses})


@app.route('/api/history/<int:analysis_id>', methods=['DELETE'])
def api_delete_history(analysis_id):
    """Delete a specific resume analysis."""
    if 'user_id' not in session:
        return jsonify({"error": "Login required"}), 401
    
    deleted = delete_resume_analysis(analysis_id, session['user_id'])
    if deleted:
        log.info(f"[HISTORY] Deleted analysis {analysis_id} for user {session['user_id']}")
        return jsonify({"success": True})
    return jsonify({"error": "Analysis not found"}), 404


@app.route('/')
def index():
    logo_b64 = ""
    logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'logo.jpeg')
    if os.path.exists(logo_path):
        with open(logo_path, 'rb') as img_file:
            logo_b64 = base64.b64encode(img_file.read()).decode('utf-8')
    html = HTML_TEMPLATE.replace('__LOGO_BASE64__', logo_b64)
    return render_template_string(html)


@app.route('/api/ping')
def api_ping():
    if not RECOMMENDER_OK:
        return jsonify({"ok": False, "error": f"job_recommender.py failed: {RECOMMENDER_ERROR}"})
    return jsonify({
        "ok": True,
        "datasets_loaded": df_jobs is not None and df_courses is not None,
        "jobs_count": len(df_jobs) if df_jobs is not None else 0,
        "courses_count": len(df_courses) if df_courses is not None else 0,
        "embeddings_available": check_embeddings(),
    })


@app.route('/api/recommend', methods=['POST'])
def api_recommend():
    log.info('[RECOMMEND] Request received')

    if not RECOMMENDER_OK:
        return jsonify({"error": f"job_recommender.py failed: {RECOMMENDER_ERROR}"}), 500
    if df_jobs is None or df_courses is None:
        return jsonify({"error": "Datasets not loaded. Restart the server."}), 400
    if 'resume' not in request.files:
        return jsonify({"error": "No resume file provided"}), 400

    resume_file = request.files['resume']
    if not resume_file.filename:
        return jsonify({"error": "No file selected"}), 400

    ext = os.path.splitext(resume_file.filename)[1].lower()
    tmp_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.tmp_uploads')
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_path = os.path.join(tmp_dir, f'resume{ext}')
    resume_file.save(tmp_path)
    
    file_size = os.path.getsize(tmp_path)
    log.info(f'[RECOMMEND] File saved: {tmp_path}, size: {file_size} bytes, ext: {ext}')
    
    if file_size == 0:
        return jsonify({
            "error": "The uploaded file is empty. Please try again with a valid file.",
            "error_type": "empty_file",
        }), 400

    try:
        log.info(f'[RECOMMEND] Extracting text from {ext} file')
        resume_text = extract_text_from_resume(tmp_path)
        log.info(f'[RECOMMEND] Extracted {len(resume_text) if resume_text else 0} chars')
        if not resume_text or len(resume_text.strip()) < 20:
            if ext in ['.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif', '.webp']:
                return jsonify({
                    "error": "Could not extract text from the image. Make sure the image is clear, well-lit, and contains readable text. Try a higher resolution image or a different format (PDF/DOCX).",
                    "error_type": "extraction_failed",
                    "chars_extracted": len(resume_text.strip()) if resume_text else 0
                }), 400
            return jsonify({
                "error": "Could not extract text from the resume. Please try a text-searchable PDF, DOCX, TXT, or a clear image (PNG/JPG) of your resume.",
                "error_type": "extraction_failed",
            }), 400

        resume_skills, synonym_hits = extract_skills(resume_text, return_synonyms=True)
        detected_field, field_keywords = detect_resume_field(resume_text)
        core_tech_count = count_core_tech_skills(resume_skills)

        if detected_field and core_tech_count < 2:
            field_display = detected_field.replace('_', ' ').title()
            return jsonify({
                "status": "non_tech_field",
                "field": field_display,
                "field_keywords": field_keywords[:6],
                "message": f"Your resume appears to be from the {field_display} field. This system is designed for IT/Tech roles."
            })

        if resume_skills and core_tech_count < 2:
            return jsonify({
                "status": "low_tech_skills",
                "skills": resume_skills,
                "message": "Very few tech-specific skills. Matches may be weak."
            })

        if not resume_skills:
            return jsonify({"status": "no_skills", "message": "No recognizable tech skills detected."})

        top_jobs_raw = hybrid_match_jobs(df_jobs, resume_skills, top_k=30)
        top_jobs = (
            top_jobs_raw
            .sort_values("final_score", ascending=False)
            .drop_duplicates(subset=["title"], keep="first")
            .head(10)
            .reset_index(drop=True)
        )
        df_gap = analyse_gap(top_jobs, df_courses, resume_skills)

        jobs = []
        for _, row in df_gap.iterrows():
            suit_label, proba = predict_suitability(row)
            jobs.append({
                "title": row["title"],
                "company": row["company"],
                "skill_match_pct": row["skill_match_pct"],
                "tfidf_sim": round(float(row.get("tfidf_sim", 0)), 4),
                "embed_sim": round(float(row.get("embed_sim", 0)), 4),
                "final_score": round(float(row.get("final_score", 0)), 4),
                "matching_skills": row["matching_skills"],
                "missing_skills": row["missing_skills"],
                "course_recommendations": row.get("course_recommendations", []),
                "suggestions": row.get("suggestions", []),
                "suitability": {
                    "label": suit_label,
                    "high": round(float(proba[2]) * 100, 1),
                    "medium": round(float(proba[1]) * 100, 1),
                    "low": round(float(proba[0]) * 100, 1),
                },
            })

        best_match = None
        if not top_jobs.empty:
            best_match = {
                "title": top_jobs.iloc[0]["title"],
                "company": top_jobs.iloc[0]["company"],
                "skill_match_pct": top_jobs.iloc[0]["skill_match_pct"]
            }

        # Save analysis to database if user is logged in
        if 'user_id' in session:
            try:
                import json
                skills_json = json.dumps(resume_skills)
                jobs_json = json.dumps(jobs)
                save_resume_analysis(
                    session['user_id'],
                    resume_file.filename,
                    skills_json,
                    jobs_json
                )
                log.info(f"[HISTORY] Saved analysis for user {session['user_id']}")
            except Exception as e:
                log.error(f"[HISTORY] Failed to save analysis: {e}")

        return jsonify({
            "status": "success",
            "skills_found": resume_skills,
            "synonym_hits": {k: v for k, v in synonym_hits.items()},
            "total_skills": len(resume_skills),
            "total_jobs_matched": len(top_jobs),
            "best_match": best_match,
            "jobs": jobs,
            "companies": []
        })

    except Exception as e:
        log.error(f"[RECOMMEND] FAILED: {e}\n{traceback.format_exc()}")
        return jsonify({"error": f"Server error: {type(e).__name__}: {str(e)}"}), 500
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


if __name__ == '__main__':
    print('\n' + '=' * 55)
    print('  SkillXray - Starting up...')
    print('=' * 55 + '\n')
    load_datasets()
    # Pre-load OCR engine so first image upload is fast
    try:
        from job_recommender import _get_rapidocr_engine
        _get_rapidocr_engine()
        print('[OK] OCR engine pre-loaded')
    except Exception:
        pass
    print('Server is RUNNING!')
    print('Open in browser: http://127.0.0.1:5000')
    try:
        import webbrowser
        webbrowser.open('http://127.0.0.1:5000')
    except Exception:
        pass
    app.run(debug=True, host='0.0.0.0', port=5000, use_reloader=False)
