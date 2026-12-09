import re
import os
import sys
import pdfplumber
import pandas as pd
import numpy as np

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

# ============================================================
# CACHE SETTINGS
# ============================================================
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".job_recommender_cache")
CACHE_JOBS = os.path.join(CACHE_DIR, "jobs_dataset.pkl")
CACHE_COURSES = os.path.join(CACHE_DIR, "courses_dataset.pkl")
CACHE_META = os.path.join(CACHE_DIR, "cache_meta.txt")


def cache_exists():
    return os.path.exists(CACHE_JOBS) and os.path.exists(CACHE_COURSES)


def save_cache(df_jobs, df_courses, original_jobs_path="", original_courses_path=""):
    os.makedirs(CACHE_DIR, exist_ok=True)
    df_jobs.to_pickle(CACHE_JOBS)
    df_courses.to_pickle(CACHE_COURSES)
    with open(CACHE_META, "w", encoding="utf-8") as f:
        f.write(f"jobs_path={original_jobs_path}\n")
        f.write(f"courses_path={original_courses_path}\n")
        f.write(f"cached_on={pd.Timestamp.now()}\n")
    print("  [OK] Cached datasets for future runs.")


def load_cache():
    try:
        df_jobs = pd.read_pickle(CACHE_JOBS)
        df_courses = pd.read_pickle(CACHE_COURSES)
        return df_jobs, df_courses
    except Exception as e:
        print(f"  [WARN] Could not load cache: {e}")
        return None, None


def clear_cache():
    for f in [CACHE_JOBS, CACHE_COURSES, CACHE_META]:
        if os.path.exists(f):
            os.remove(f)
    if os.path.exists(CACHE_DIR) and not os.listdir(CACHE_DIR):
        os.rmdir(CACHE_DIR)


# ============================================================
# SKILL DATABASE
# ============================================================
SKILLS_DB = [
    "python", "sql", "excel", "power bi", "tableau", "statistics",
    "pandas", "numpy", "machine learning", "deep learning",
    "tensorflow", "pytorch", "html", "css", "javascript", "react",
    "typescript", "node.js", "mongodb", "aws", "azure", "gcp",
    "docker", "kubernetes", "linux", "git", "airflow", "spark",
    "etl", "kafka", "nlp", "langchain", "rag", "llms",
    "vector databases", "mlops", "scikit-learn", "java",
    "oop", "dbms", "dsa", "apis", "microservices", "networking",
    "terraform", "ci/cd", "jenkins", "siem", "security tools",
    "risk analysis", "communication", "requirement analysis",
    "ui/ux", "prompt engineering", "computer vision", "cuda",
    "ethical hacking",
]


# ============================================================
# SYNONYMS
# ============================================================
SYNONYMS = {
    "ml": "machine learning", "dl": "deep learning",
    "js": "javascript", "ts": "typescript", "py": "python",
    "k8s": "kubernetes", "tf": "tensorflow", "reactjs": "react",
    "nodejs": "node.js", "vuejs": "vue", "nextjs": "next.js",
    "sklearn": "scikit-learn",
    "spring boot": "java", "spring": "java", "hibernate": "java",
    "fastapi": "python", "flask": "python", "django": "python",
    "streamlit": "python", "matplotlib": "python", "seaborn": "python",
    "plotly": "python", "pyspark": "spark", "hadoop": "spark",
    "amazon web services": "aws", "google cloud": "gcp",
    "ms azure": "azure", "eks": "kubernetes", "aks": "kubernetes",
    "gke": "kubernetes",
    "postgres": "sql", "postgresql": "sql", "mysql": "sql",
    "mssql": "sql", "ms sql": "sql", "pl/sql": "sql",
    "powerbi": "power bi", "ms excel": "excel",
    "googlesheets": "excel", "google sheets": "excel",
    "rest": "apis", "restful": "apis", "rest api": "apis",
    "graphql": "apis",
    "cicd": "ci/cd", "ci-cd": "ci/cd",
    "bash": "linux", "shell scripting": "linux",
    "oops": "oop", "data structures": "dsa", "algorithms": "dsa",
    "system design": "microservices",
    "nltk": "nlp", "spacy": "nlp", "huggingface": "nlp",
    "transformers": "nlp",
    "cv": "computer vision", "opencv": "computer vision",
}


try:
    import PIL._typing as _pt
    if not hasattr(_pt, "_Ink"):
        _pt._Ink = type("_Ink", (), {})
except Exception:
    pass


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt", ".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"}


def _pip_install(package_name):
    """Auto-install a pip package at runtime."""
    import subprocess
    print(f"[AUTO-INSTALL] Installing {package_name}... (this may take a minute)")
    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", package_name, "-q"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"[AUTO-INSTALL] {package_name} installed successfully!")
        return True
    except Exception as e:
        print(f"[AUTO-INSTALL] Failed to install {package_name}: {e}")
        return False


def _ensure_package(module_name, pip_name):
    """Import a module, auto-installing it if missing."""
    try:
        return __import__(module_name)
    except ImportError:
        if _pip_install(pip_name):
            return __import__(module_name)
        raise


def extract_text_from_txt(file_path):
    encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252", "ascii"]
    for enc in encodings:
        try:
            with open(file_path, "r", encoding=enc) as f:
                text = f.read()
            if text.strip():
                return text.lower()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return ""


def extract_text_from_docx(file_path):
    try:
        from docx import Document
        doc = Document(file_path)
        text = "\n".join(para.text for para in doc.paragraphs if para.text.strip())
        return text.lower() if text.strip() else ""
    except Exception:
        return ""


def extract_text_from_pdf(pdf_path):
    text = ""
    # Method 1: pdfplumber (text-based PDFs)
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text += t + "\n"
    except Exception:
        text = ""

    if len(text.strip()) > 50:
        return text.lower()

    # Method 2: PyPDF2 (alternative text extractor)
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(pdf_path)
        text = ""
        for p in reader.pages:
            t = p.extract_text() or ""
            text += t + "\n"
        if len(text.strip()) > 50:
            return text.lower()
    except Exception:
        pass

    # Method 3: PyMuPDF render → OCR (for image-based/scanned PDFs, e.g. Canva exports)
    try:
        fitz = _ensure_package("fitz", "PyMuPDF")
        import tempfile
        print("[OCR-PDF] Image-based PDF detected — rendering pages for OCR...")
        doc = fitz.open(pdf_path)
        text = ""
        for page_num in range(len(doc)):
            page = doc[page_num]
            pix = page.get_pixmap(dpi=120)
            tmp_img = os.path.join(tempfile.gettempdir(), f'_pdf_page_{page_num}.png')
            pix.save(tmp_img)
            # Run OCR on the rendered page image
            page_text = _ocr_with_rapidocr(tmp_img)
            if not page_text:
                page_text = _ocr_with_tesseract(tmp_img)
            if page_text:
                text += page_text + "\n"
            try:
                os.remove(tmp_img)
            except:
                pass
        doc.close()
        if text.strip():
            print(f"[OCR-PDF] Extracted {len(text.strip())} chars from scanned PDF.")
            return text.lower()
    except ImportError:
        print("[OCR-PDF] Could not install PyMuPDF.")
    except Exception as e:
        print(f"[OCR-PDF] PyMuPDF OCR fallback failed: {e}")

    return text.lower()


def extract_text_from_image(file_path):
    """Extract text from a resume image (PNG, JPG, JPEG, BMP, TIFF, WEBP) using OCR."""
    # Try RapidOCR first (fast, lightweight)
    text = _ocr_with_rapidocr(file_path)
    if text and len(text.strip()) > 10:
        return text.lower()

    # Try Tesseract (if installed on system)
    text = _ocr_with_tesseract(file_path)
    if text and len(text.strip()) > 10:
        return text.lower()

    print("[OCR] WARNING: Could not extract text with any OCR engine.")
    print("[OCR] Please install rapidocr-onnxruntime: pip install rapidocr-onnxruntime")
    return ""


def _setup_tesseract_path():
    """Auto-detect Tesseract on Windows and set the path."""
    import pytesseract
    import platform

    if platform.system() == "Windows":
        # Common Windows install paths for Tesseract
        possible_paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.expanduser(r"~\AppData\Local\Tesseract-OCR\tesseract.exe"),
            r"C:\Users\{}\AppData\Local\Programs\Tesseract-OCR\tesseract.exe".format(os.getlogin() if hasattr(os, 'getlogin') else ""),
        ]
        for path in possible_paths:
            if os.path.isfile(path):
                pytesseract.pytesseract.tesseract_cmd = path
                print(f"[OCR] Found Tesseract at: {path}")
                return True

        # Check if it's already in PATH
        import shutil
        if shutil.which("tesseract"):
            print("[OCR] Tesseract found in PATH")
            return True

        print("[OCR] Tesseract NOT found on this Windows system.")
        return False
    else:
        # Linux/Mac - check if in PATH
        import shutil
        if shutil.which("tesseract"):
            return True
        return False


def _ocr_with_tesseract(file_path):
    """Try OCR using Tesseract. Auto-installs pytesseract if missing."""
    try:
        _ensure_package("pytesseract", "pytesseract")
        import pytesseract
        from PIL import Image, ImageEnhance, ImageFilter
    except ImportError:
        print("[OCR] Could not install pytesseract.")
        return ""

    try:
        # Auto-configure Tesseract path on Windows
        if not _setup_tesseract_path():
            print("[OCR] Tesseract engine not installed on system, skipping...")
            return ""

        print(f"[OCR-Tesseract] Processing image: {file_path}")
        img = Image.open(file_path)
        print(f"[OCR-Tesseract] Image size: {img.size}, mode: {img.mode}")

        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        gray = img.convert("L")
        enhancer = ImageEnhance.Contrast(gray)
        gray = enhancer.enhance(2.0)
        gray = gray.filter(ImageFilter.SHARPEN)

        text = pytesseract.image_to_string(gray)
        print(f"[OCR-Tesseract] Raw text length: {len(text)}")
        if text.strip():
            print(f"[OCR-Tesseract] Extracted {len(text.strip())} chars.")
            return text.lower()
        return ""
    except Exception as e:
        print(f"[OCR-Tesseract] Failed: {e}")
        return ""


# Global OCR engine cache (avoid reloading model on every request)
_RAPIDOCR_ENGINE = None


def _get_rapidocr_engine():
    """Get or create a cached RapidOCR engine instance."""
    global _RAPIDOCR_ENGINE
    if _RAPIDOCR_ENGINE is not None:
        return _RAPIDOCR_ENGINE
    try:
        rapidocr_mod = _ensure_package("rapidocr_onnxruntime", "rapidocr-onnxruntime")
        from rapidocr_onnxruntime import RapidOCR
        print("[OCR-RapidOCR] Loading OCR engine (first time only)...")
        _RAPIDOCR_ENGINE = RapidOCR()
        print("[OCR-RapidOCR] Engine ready.")
        return _RAPIDOCR_ENGINE
    except Exception as e:
        print(f"[OCR-RapidOCR] Could not load engine: {e}")
        return None


def _ocr_with_rapidocr(file_path):
    """Try OCR using RapidOCR (fast, lightweight, pure pip install)."""
    try:
        engine = _get_rapidocr_engine()
        if engine is None:
            return ""

        print(f"[OCR-RapidOCR] Processing: {file_path}")

        # Resize large images for faster OCR (optimal: ~1500px width)
        try:
            from PIL import Image
            img = Image.open(file_path)
            max_width = 1500
            if img.width > max_width:
                ratio = max_width / img.width
                new_size = (max_width, int(img.height * ratio))
                img = img.resize(new_size, Image.LANCZOS)
                resized_path = file_path + '_resized.png'
                img.save(resized_path)
                print(f"[OCR-RapidOCR] Resized from {img.width}x{img.height} to {max_width}x{int(img.height * ratio)}")
                file_path = resized_path
        except Exception as e:
            print(f"[OCR-RapidOCR] Resize skipped: {e}")

        result, _ = engine(file_path)

        # Clean up resized file
        try:
            if file_path.endswith('_resized.png'):
                import os
                os.remove(file_path)
        except:
            pass

        if result:
            text = " ".join([line[1] for line in result])
            print(f"[OCR-RapidOCR] Extracted {len(text.strip())} chars.")
            return text.lower() if text.strip() else ""
        return ""
    except ImportError:
        print("[OCR] rapidocr-onnxruntime not installed.")
        return ""
    except Exception as e:
        print(f"[OCR-RapidOCR] Failed: {e}")
        return ""


def extract_text_from_resume(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    elif ext == ".docx":
        return extract_text_from_docx(file_path)
    elif ext == ".doc":
        text = extract_text_from_docx(file_path)
        if text.strip():
            return text
        try:
            import subprocess
            result = subprocess.run(["antiword", file_path], capture_output=True, text=True, timeout=10)
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.lower()
        except Exception:
            pass
        print("  [WARN] .doc format is hard to read.")
        return ""
    elif ext == ".txt":
        return extract_text_from_txt(file_path)
    elif ext in IMAGE_EXTENSIONS:
        return extract_text_from_image(file_path)
    else:
        print(f"  [WARN] Unsupported file type: '{ext}'")
        return ""


NON_TECH_FIELDS = {
    "medical": [
        "patient care", "clinical", "nursing", "pharmacology", "anatomy",
        "surgery", "diagnosis", "medical", "hospital", "healthcare",
        "physician", "dentist", "pharmacy", "physiotherapy", "radiology",
        "pathology", "cardiology", "neurology", "oncology", "pediatrics",
    ],
    "agriculture": [
        "agronomy", "crop", "soil science", "horticulture", "livestock",
        "irrigation", "fertilizer", "pesticide", "agriculture", "farming",
        "dairy", "poultry", "agri", "seed", "harvest", "cultivation",
    ],
    "civil_engineering": [
        "construction", "surveying", "reinforced concrete", "structural analysis",
        "autocad civil", "staad pro", "building materials", "estimation",
        "highway", "survey", "civil engineering", "rcc", "steel structures",
    ],
    "mechanical_engineering": [
        "thermodynamics", "manufacturing", "cad/cam", "cnc", "welding",
        "hydraulics", "pneumatics", "solidworks", "catia", "heat transfer",
        "mechanical engineering", "motor", "engine", "turbine", "gear",
    ],
    "electrical_engineering": [
        "circuit design", "power systems", "transformer", "relay",
        "electrical engineering", "voltage", "alternator", "switchgear",
        "control systems", " plc ", "scada", "motor drive",
    ],
    "finance_accounts": [
        "accounting", "auditing", "taxation", "bookkeeping", "tally",
        "gst", "financial reporting", "balance sheet", "invoice",
        "payroll", "ca ", "chartered accountant", "banking", "investment banking",
    ],
    "law": [
        "litigation", "legal research", "contract law", "corporate law",
        "advocate", "barrister", "jurisprudence", "court", "legal counsel",
        "ip law", "intellectual property",
    ],
    "education_teaching": [
        "lesson planning", "curriculum development", "pedagogy",
        "classroom management", "teaching", "school", "student assessment",
        "educational", "professor", "lecturer",
    ],
    "arts_design": [
        "illustration", "painting", "sculpture", "graphic design",
        "fine arts", "photography", "animation", "adobe photoshop",
        "interior design", "fashion design", "textile",
    ],
}

GENERIC_SKILLS = {
    "communication", "excel", "risk analysis", "requirement analysis", "statistics",
}


def detect_resume_field(text):
    text_lower = text.lower()
    best_field = None
    best_keywords = []
    for field, keywords in NON_TECH_FIELDS.items():
        hits = [kw for kw in keywords if kw in text_lower]
        if len(hits) > len(best_keywords):
            best_field = field
            best_keywords = hits
    if best_field and len(best_keywords) >= 2:
        return best_field, best_keywords
    return None, []


def count_core_tech_skills(skills_list):
    return len([s for s in skills_list if s not in GENERIC_SKILLS])


def extract_skills(text, return_synonyms=False):
    text = text.lower()
    found = []
    synonym_map = {}

    for skill in SKILLS_DB:
        if re.search(r"\b" + re.escape(skill) + r"\b", text):
            found.append(skill)

    for short, canonical in SYNONYMS.items():
        if canonical not in SKILLS_DB:
            continue
        if re.search(r"\b" + re.escape(short) + r"\b", text):
            found.append(canonical)
            synonym_map.setdefault(canonical, []).append(short)

    found = sorted(set(found))
    if return_synonyms:
        return found, synonym_map
    return found


def prompt_file_path(prompt_text, must_exist=True):
    while True:
        path = input(prompt_text).strip().strip('"').strip("'")
        if not path:
            print("  Please enter a path.")
            continue
        if must_exist and not os.path.exists(path):
            print(f"  File not found: {path}")
            continue
        return path


def ask_yes_no(question):
    while True:
        ans = input(question + " (y/n): ").strip().lower()
        if ans in ("y", "yes"):
            return True
        if ans in ("n", "no"):
            return False
        print("  Please answer y or n.")


def _skills_to_text(skill_str):
    if pd.isna(skill_str):
        return ""
    parts = re.split(r"[,\n;]", str(skill_str))
    cleaned = []
    for p in parts:
        p = p.strip().lower().replace(".", " ").replace("/", " ")
        p = re.sub(r"\s+", " ", p)
        if p:
            cleaned.append(p)
    return " ".join(cleaned)


def _skill_match_pct(resume, required):
    if not required:
        return 0.0
    matched = set(resume) & set(required)
    return round(100 * len(matched) / len(required), 2)


EMBED_MODEL = None
EMBED_STATUS = "not_loaded"


def get_embedding_model():
    global EMBED_MODEL, EMBED_STATUS
    if EMBED_STATUS == "loaded":
        return EMBED_MODEL
    if EMBED_STATUS == "failed":
        return None
    try:
        from sentence_transformers import SentenceTransformer
        EMBED_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
        EMBED_STATUS = "loaded"
        return EMBED_MODEL
    except Exception as e:
        print(f"\n[Heads up] Semantic matching could not load ({type(e).__name__}).")
        print("Using TF-IDF + skill matching only.")
        EMBED_STATUS = "failed"
        return None


def hybrid_match_jobs(df_jobs, resume_skills, top_k=10, w_tfidf=0.35, w_embed=0.35, w_match=0.30):
    if not resume_skills:
        return pd.DataFrame(columns=list(df_jobs.columns) + ["tfidf_sim", "embed_sim", "skill_match_pct", "final_score"])

    job_texts = df_jobs["required_skills"].apply(_skills_to_text).tolist()
    resume_text = " ".join(s.replace(".", " ") for s in resume_skills)

    vec = TfidfVectorizer(lowercase=True)
    tfidf = vec.fit_transform(job_texts + [resume_text])
    tfidf_sim = cosine_similarity(tfidf[-1:], tfidf[:-1]).flatten()

    model = get_embedding_model()
    if model is not None:
        try:
            job_emb = model.encode(job_texts, show_progress_bar=False, convert_to_numpy=True)
            res_emb = model.encode([resume_text], show_progress_bar=False, convert_to_numpy=True)
            embed_sim = cosine_similarity(res_emb, job_emb).flatten()
        except Exception:
            embed_sim = np.zeros(len(df_jobs))
    else:
        embed_sim = np.zeros(len(df_jobs))
        w_tfidf, w_embed, w_match = 0.5, 0.0, 0.5

    df_ranked = df_jobs.copy()
    df_ranked["tfidf_sim"] = tfidf_sim
    df_ranked["embed_sim"] = embed_sim
    df_ranked["skill_match_pct"] = df_ranked["required_skills"].apply(
        lambda r: _skill_match_pct(
            resume_skills,
            [s.strip().lower() for s in str(r).split(",") if s.strip()],
        )
    ).fillna(0.0)

    df_ranked["final_score"] = (
        w_tfidf * df_ranked["tfidf_sim"]
        + w_embed * df_ranked["embed_sim"]
        + w_match * (df_ranked["skill_match_pct"] / 100.0)
    )
    return df_ranked.sort_values("final_score", ascending=False).head(top_k)


def recommend_companies(df_top, top_k=5):
    if df_top.empty:
        return pd.DataFrame()
    grp = df_top.groupby("company").agg(
        avg_match=("skill_match_pct", "mean"),
        jobs_count=("job_id", "count"),
        top_role=("title", "first"),
    ).reset_index().sort_values("avg_match", ascending=False)
    return grp.head(top_k)


def analyse_gap(df_top, df_courses, resume_skills):
    rows = []
    for _, r in df_top.iterrows():
        req = [s.strip().lower() for s in str(r["required_skills"]).split(",") if s.strip()]
        missing = sorted(set(req) - set(resume_skills))
        matching = sorted(set(req) & set(resume_skills))
        suggestions = []
        for s in missing:
            course_row = df_courses[df_courses["skill"].str.lower() == s]
            if not course_row.empty:
                course_name = course_row.iloc[0]["course"]
                platform = course_row.iloc[0]["platform"]
                suggestions.append({
                    "skill": s.title(),
                    "course": course_name,
                    "platform": platform,
                    "link": course_row.iloc[0].get('link', ''),
                    "certificate": course_row.iloc[0].get('certificate', ''),
                    "message": f"Learn {s.title()} - \"{course_name}\" on {platform}"
                })
            else:
                suggestions.append({
                    "skill": s.title(),
                    "course": None,
                    "platform": None,
                    "message": f"Learn {s.title()} - Search online for '{s} basics'"
                })
        rows.append({
            "title": r["title"],
            "company": r["company"],
            "skill_match_pct": r["skill_match_pct"],
            "tfidf_sim": r.get("tfidf_sim", 0.0),
            "embed_sim": r.get("embed_sim", 0.0),
            "final_score": r.get("final_score", 0.0),
            "matching_skills": matching,
            "missing_skills": missing,
            "course_recommendations": [s["message"] for s in suggestions],
            "suggestions": suggestions,
        })
    return pd.DataFrame(rows)


def train_suitability_model():
    np.random.seed(42)
    N = 1000
    synth = pd.DataFrame({
        "skill_match_pct": np.random.uniform(5, 100, N),
        "matching_skills": np.random.randint(1, 10, N),
        "missing_skills": np.random.randint(0, 8, N),
        "similarity": np.random.uniform(0.0, 1.0, N),
        "total_required": np.random.randint(4, 10, N),
    })
    labels = []
    for _, r in synth.iterrows():
        if r["skill_match_pct"] >= 75 and r["similarity"] >= 0.5 and r["missing_skills"] <= 2:
            labels.append(2)
        elif r["skill_match_pct"] >= 45 and r["similarity"] >= 0.25:
            labels.append(1)
        else:
            labels.append(0)
    synth["label"] = labels

    X = synth.drop(columns="label")
    y = synth["label"]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)
    rf = RandomForestClassifier(n_estimators=200, random_state=42)
    rf.fit(X_train, y_train)
    return rf


RF_MODEL = train_suitability_model()


def predict_suitability(row):
    feats = pd.DataFrame([{
        "skill_match_pct": row["skill_match_pct"],
        "matching_skills": len(row.get("matching_skills", [])),
        "missing_skills": len(row["missing_skills"]),
        "similarity": row.get("similarity", 0.5),
        "total_required": len(row["matching_skills"]) + len(row["missing_skills"]),
    }])
    pred = int(RF_MODEL.predict(feats)[0])
    proba = RF_MODEL.predict_proba(feats)[0]
    return {0: "LOW", 1: "MEDIUM", 2: "HIGH"}[pred], proba


def display_results(resume_skills, df_jobs, df_courses):
    print("\n" + "-" * 70)
    print(" STEP 5 - Finding best matching jobs")
    print("-" * 70)
    top_jobs = hybrid_match_jobs(df_jobs, resume_skills, top_k=10)
    print(f"  [OK] Found {len(top_jobs)} matching jobs")

    print("\n" + "#" * 70)
    print(" YOUR TOP JOB RECOMMENDATIONS")
    print("#" * 70 + "\n")

    df_gap = analyse_gap(top_jobs, df_courses, resume_skills)
    for i, row in df_gap.iterrows():
        suit_label, proba = predict_suitability(row)
        print(f"{i+1}. {row['title']}  @  {row['company']}")
        print(f"   Skill Match : {row['skill_match_pct']}%")
        print(f"   TF-IDF Sim  : {row.get('tfidf_sim', 0):.3f}")
        print(f"   Embed Sim   : {row.get('embed_sim', 0):.3f}")
        print(f"   Final Score : {row.get('final_score', 0):.3f}")
        print(f"   Matching    : {row['matching_skills']}")
        print(f"   Missing     : {row['missing_skills']}")
        print(f"   ML Verdict  : {suit_label} (H={proba[2]*100:.1f}% M={proba[1]*100:.1f}% L={proba[0]*100:.1f}%)")
        if row['missing_skills']:
            print("   Suggested Courses:")
            for c in row['course_recommendations']:
                print(f"     - {c}")
        else:
            print("   Suggested Courses: None needed - perfect match!")
        print()

    print("\n" + "#" * 70)
    print(" TOP RECOMMENDED COMPANIES")
    print("#" * 70 + "\n")
    top_companies = recommend_companies(top_jobs, top_k=5)
    if not top_companies.empty:
        for _, r in top_companies.iterrows():
            company = str(r['company'])
            avg = round(float(r['avg_match']), 1)
            count = int(r['jobs_count'])
            role = str(r['top_role'])
            print(f"   {company:<25s}  avg_match={avg}%   open_roles={count}   top_role={role}")
    else:
        print("   (none)")


def main():
    print("\n" + "=" * 70)
    print(" Welcome! SkillXray — AI-Based Job & Company Recommendation System")
    print("=" * 70 + "\n")

    if "--reset" in sys.argv:
        print(" [RESET] Clearing cached datasets...")
        clear_cache()
        print("  [OK] Cache cleared.\n")

    df_jobs = None
    df_courses = None

    if cache_exists():
        df_jobs, df_courses = load_cache()
        if df_jobs is not None and df_courses is not None:
            print(f" [CACHE] Using saved jobs & courses datasets ({len(df_jobs)} jobs, {len(df_courses)} courses)")
            print()
            print(f"  Supported formats: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")
            resume_path = prompt_file_path("Path to your RESUME file: ")
        else:
            df_jobs = None

    if df_jobs is None:
        print("You'll need 3 files:")
        print("  1. Resume")
        print("  2. jobs_dataset.csv")
        print("  3. courses_dataset.csv\n")
        resume_path = prompt_file_path("Path to your RESUME file: ")
        jobs_path = prompt_file_path("Path to jobs_dataset.csv: ")
        courses_path = prompt_file_path("Path to courses_dataset.csv: ")
        try:
            df_jobs = pd.read_csv(jobs_path)
            df_courses = pd.read_csv(courses_path)
        except Exception as e:
            print(f"  [ERROR] {e}")
            sys.exit(1)
        save_cache(df_jobs, df_courses, jobs_path, courses_path)

    print("\n" + "-" * 70)
    print(" STEP 3 - Reading your resume")
    print("-" * 70)
    resume_text = extract_text_from_resume(resume_path)
    if not resume_text or len(resume_text.strip()) < 20:
        print("  [WARN] Could not extract text from resume.")
        sys.exit(1)

    print("\n" + "-" * 70)
    print(" STEP 4 - Extracting skills from your resume")
    print("-" * 70)
    resume_skills, synonym_hits = extract_skills(resume_text, return_synonyms=True)

    detected_field, field_keywords = detect_resume_field(resume_text)
    core_tech_count = count_core_tech_skills(resume_skills)

    if detected_field and core_tech_count < 2:
        field_display = detected_field.replace("_", " ").title()
        print(f"Your resume appears to be from the {field_display} field.")
        print("This system is mainly designed for IT / Technology roles.")
        sys.exit(0)

    if not resume_skills:
        print("  [ERROR] No recognizable tech skills detected in your resume.")
        sys.exit(0)

    print(f"  [OK] Found {len(resume_skills)} skills:")
    for i in range(0, len(resume_skills), 5):
        row = resume_skills[i:i+5]
        print("    " + "  ".join(row))

    if synonym_hits:
        print("\n  [INFO] Recognized short forms:")
        for canon, shorts in synonym_hits.items():
            print(f"    {', '.join(shorts)} -> {canon}")

    display_results(resume_skills, df_jobs, df_courses)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  Cancelled by user. Goodbye!")
        sys.exit(0)
    except Exception as e:
        print(f"\n[ERROR] {e}")
        print("Please check your input files and try again.")
        sys.exit(1)
