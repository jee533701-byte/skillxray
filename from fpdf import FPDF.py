from fpdf import FPDF
import os

class SkillXrayPDF(FPDF):
    def __init__(self):
        super().__init__()
        self.set_auto_page_break(auto=True, margin=25)
    
    def header(self):
        if self.page_no() > 1:
            self.set_font('Helvetica', 'I', 8)
            self.set_text_color(120, 120, 120)
            self.cell(0, 8, 'Project Report  |  Jeeva M & Tharun Kumar A  |  SkillXray', align='C')
            self.ln(12)
    
    def footer(self):
        if self.page_no() > 1:
            self.set_y(-15)
            self.set_font('Helvetica', 'I', 8)
            self.set_text_color(120, 120, 120)
            self.cell(0, 10, f'Page {self.page_no()}', align='C')
    
    def chapter_title(self, num, title):
        self.add_page()
        self.set_font('Helvetica', 'B', 16)
        self.set_text_color(31, 73, 125)
        self.cell(0, 14, f'CHAPTER {num}: {title}', ln=True)
        self.ln(4)
        self.set_draw_color(31, 73, 125)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(8)
    
    def section_title(self, num, title):
        self.ln(4)
        self.set_font('Helvetica', 'B', 13)
        self.set_text_color(31, 73, 125)
        self.cell(0, 10, f'{num}  {title}', ln=True)
        self.ln(2)
    
    def body(self, text):
        self.set_font('Times', '', 12)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 7, '    ' + text)
        self.ln(2)
    
    def bullet(self, text):
        self.set_font('Times', '', 12)
        self.set_text_color(30, 30, 30)
        x = self.get_x()
        self.cell(8, 7, '-', ln=False)
        self.multi_cell(0, 7, text)
        self.ln(1)
    
    def add_table(self, headers, rows, col_widths=None):
        if col_widths is None:
            col_widths = [190 / len(headers)] * len(headers)
        
        # Header
        self.set_font('Helvetica', 'B', 10)
        self.set_fill_color(217, 226, 243)
        self.set_text_color(30, 30, 30)
        for i, h in enumerate(headers):
            self.cell(col_widths[i], 8, h, border=1, fill=True, align='C')
        self.ln()
        
        # Rows
        self.set_font('Times', '', 10)
        for row in rows:
            max_h = 8
            for i, val in enumerate(row):
                lines = self.multi_cell(col_widths[i], 7, str(val), split_only=True)
                h = len(lines) * 7
                if h > max_h:
                    max_h = h
            
            y_start = self.get_y()
            if y_start + max_h > 270:
                self.add_page()
                y_start = self.get_y()
            
            x_start = self.get_x()
            for i, val in enumerate(row):
                self.set_xy(x_start + sum(col_widths[:i]), y_start)
                self.rect(x_start + sum(col_widths[:i]), y_start, col_widths[i], max_h)
                self.set_xy(x_start + sum(col_widths[:i]) + 1, y_start + 1)
                self.multi_cell(col_widths[i] - 2, 7, str(val))
            self.set_y(y_start + max_h)
        self.ln(4)
    
    def page_title(self, title):
        self.set_font('Helvetica', 'B', 16)
        self.set_text_color(31, 73, 125)
        self.cell(0, 14, title, ln=True, align='C')
        self.ln(8)


pdf = SkillXrayPDF()

# ============================================================
# COVER PAGE
# ============================================================
pdf.add_page()
pdf.ln(30)
pdf.set_font('Helvetica', 'B', 20)
pdf.set_text_color(31, 73, 125)
pdf.cell(0, 12, 'PROJECT REPORT', ln=True, align='C')
pdf.ln(8)
pdf.set_font('Helvetica', 'B', 28)
pdf.cell(0, 14, 'SkillXray', ln=True, align='C')
pdf.ln(4)
pdf.set_font('Helvetica', '', 16)
pdf.set_text_color(74, 74, 74)
pdf.cell(0, 10, 'Resume Analyzer & Career Roadmap', ln=True, align='C')
pdf.ln(15)

cover = [
    ('Submitted by', 'Jeeva M & Tharun Kumar A'),
    ('Department', 'Computer Science and Engineering'),
    ('Institution', '[Institution Name]'),
    ('Supervisor', '[Supervisor Name]'),
    ('Academic Year', '2025 - 2026'),
    ('Report Date', 'July 2026'),
]
for label, value in cover:
    pdf.set_font('Helvetica', 'B', 12)
    pdf.set_text_color(30, 30, 30)
    pdf.cell(50, 8, label, align='R')
    pdf.set_font('Helvetica', '', 12)
    pdf.cell(0, 8, '   ' + value, ln=True)

pdf.ln(15)
pdf.set_font('Helvetica', 'B', 13)
pdf.set_text_color(31, 73, 125)
pdf.cell(0, 8, 'Department of Computer Science and Engineering', ln=True, align='C')
pdf.set_font('Helvetica', '', 12)
pdf.cell(0, 8, '[Institution Name]', ln=True, align='C')
pdf.ln(5)
pdf.set_font('Helvetica', 'B', 14)
pdf.cell(0, 8, '2026', ln=True, align='C')

# ============================================================
# DECLARATION
# ============================================================
pdf.add_page()
pdf.page_title('DECLARATION')
pdf.body('We, Jeeva M and Tharun Kumar A, students of Computer Science and Engineering at [Institution Name], hereby declare that this Project Report titled "SkillXray - Resume Analyzer & Career Roadmap" is an original record of work carried out by us under the guidance of our supervisor during the academic year 2025-2026.')
pdf.body('This report has been prepared in partial fulfilment of the requirements for the award of the degree of Bachelor of Technology in Computer Science and Engineering and has not been submitted to any other University or Institute for the award of any degree or diploma.')
pdf.ln(15)
pdf.set_font('Times', '', 12)
pdf.cell(0, 7, 'Name: Jeeva M', ln=True)
pdf.cell(0, 7, 'Name: Tharun Kumar A', ln=True)
pdf.cell(0, 7, 'Date: __________', ln=True)
pdf.ln(10)
pdf.cell(0, 7, 'Signature of Students:  _____________________________', ln=True)
pdf.cell(0, 7, 'Countersigned by Supervisor:  _____________________________', ln=True)

# ============================================================
# BONAFIDE CERTIFICATE
# ============================================================
pdf.add_page()
pdf.page_title('BONAFIDE CERTIFICATE')
pdf.body('This is to certify that the project report titled "SkillXray - Resume Analyzer & Career Roadmap" is a bonafide record of work carried out by Jeeva M and Tharun Kumar A in partial fulfilment of the requirements for the award of the degree of Bachelor of Technology in Computer Science and Engineering during the academic year 2025-2026.')
pdf.ln(20)
pdf.set_font('Times', '', 12)
pdf.cell(0, 7, 'Supervisor Name: ____________________', ln=True)
pdf.cell(0, 7, 'Designation: ____________________', ln=True)
pdf.cell(0, 7, 'Department: Computer Science and Engineering', ln=True)
pdf.cell(0, 7, 'Date: __________', ln=True)
pdf.ln(15)
pdf.cell(0, 7, 'Head of Department: ____________________', ln=True)
pdf.cell(0, 7, 'Department of Computer Science and Engineering', ln=True)
pdf.ln(15)
pdf.cell(0, 7, 'Submitted for the Viva-Voce examination held on ______________', ln=True)
pdf.ln(5)
pdf.cell(0, 7, 'Internal Examiner:  _____________________________', ln=True)
pdf.cell(0, 7, 'External Examiner:  _____________________________', ln=True)

# ============================================================
# ACKNOWLEDGEMENT
# ============================================================
pdf.add_page()
pdf.page_title('ACKNOWLEDGEMENT')
pdf.body('We express our sincere gratitude to our project supervisor for the valuable guidance, encouragement, and constructive feedback provided throughout the course of this project. We are also thankful to the Head of the Department of Computer Science and Engineering and all the faculty members who supported us with their knowledge and resources.')
pdf.body('We would like to thank our institution for providing the infrastructure and environment necessary to carry out this project successfully. Finally, we thank our family and friends for their continuous support and encouragement during the completion of this work.')
pdf.ln(15)
pdf.set_font('Times', '', 12)
pdf.cell(0, 7, 'Jeeva M', ln=True)
pdf.cell(0, 7, 'Tharun Kumar A', ln=True)
pdf.cell(0, 7, 'Place: __________', ln=True)
pdf.cell(0, 7, 'Date: __________', ln=True)

# ============================================================
# ABSTRACT
# ============================================================
pdf.add_page()
pdf.page_title('ABSTRACT')
pdf.body('The rapid growth of the technology employment sector has created a persistent gap between the skills that job seekers possess and the skills that employers demand. Manual resume screening and self-assessment of skill gaps are time-consuming and often imprecise, leaving candidates without clear direction on how to align their profile with target job roles. SkillXray is a web-based Resume Analyzer and Career Roadmap system designed to address this problem by automating resume evaluation, job-role matching, skill-gap identification, and personalized learning-resource recommendation.')
pdf.body('The system accepts resumes in multiple formats, including PDF, DOCX, TXT, and image files, and extracts textual content using a combination of pdfplumber, PyMuPDF, python-docx, and Optical Character Recognition (OCR) engines such as RapidOCR and Tesseract. Extracted text is processed through an NLP-based keyword extraction module that identifies more than fifty-seven technical skills, including synonym resolution for common variants (for example, mapping "sklearn" to "scikit-learn" and "k8s" to "kubernetes"). The identified skill set is compared against a curated dataset of ninety technology job roles using TF-IDF vectorization and Cosine Similarity to compute a Role Match percentage for each role.')
pdf.body('A Random Forest Classifier, trained on a synthetic dataset of one thousand samples, further predicts a suitability level (High, Medium, or Low) for each matched role based on the match score, matched-skill count, and skill-gap count. For every identified skill gap, the system recommends a relevant course from platforms such as Coursera, Udemy, Simplilearn, Great Learning, DeepLearning.AI, SWAYAM, Cisco Skills for All, and NVIDIA, along with a computed priority level that reflects how many job roles require that skill.')
pdf.body('SkillXray is implemented using Flask for the backend, SQLite for persistent storage of users and analysis history, and a responsive HTML5/CSS3/JavaScript frontend with dark and light themes. The application provides four primary dashboards - Home, Resume Upload, Learning Paths, and History - supported by secure user authentication using PBKDF2-SHA256 password hashing.')
pdf.ln(5)
pdf.set_font('Times', 'B', 11)
pdf.write(7, 'Keywords: ')
pdf.set_font('Times', 'I', 11)
pdf.write(7, 'Resume Analysis, Natural Language Processing, TF-IDF, Cosine Similarity, Random Forest, Optical Character Recognition, Skill Gap Analysis, Career Recommendation System, Flask, Machine Learning.')

# ============================================================
# TABLE OF CONTENTS
# ============================================================
pdf.add_page()
pdf.page_title('TABLE OF CONTENTS')
toc = [
    ('Chapter 1', 'Introduction'),
    ('Chapter 2', 'Literature Survey'),
    ('Chapter 3', 'System Requirements'),
    ('Chapter 4', 'System Architecture'),
    ('Chapter 5', 'Module Description'),
    ('Chapter 6', 'ML Techniques & Algorithms'),
    ('Chapter 7', 'Implementation Details'),
    ('Chapter 8', 'Results & Screenshots'),
    ('Chapter 9', 'Conclusion & Future Enhancements'),
    ('', 'References'),
    ('', 'Appendices'),
]
for ch, title in toc:
    if ch:
        pdf.set_font('Helvetica', 'B', 12)
    else:
        pdf.set_font('Helvetica', '', 12)
    pdf.set_text_color(30, 30, 30)
    pdf.cell(35, 8, ch)
    pdf.cell(0, 8, title, ln=True)

# ============================================================
# CHAPTER 1: INTRODUCTION
# ============================================================
pdf.chapter_title(1, 'INTRODUCTION')

pdf.section_title('1.1', 'Background')
pdf.body('The technology job market evolves at a pace that makes it difficult for job seekers, particularly students and early-career professionals, to know exactly which skills are expected for a given role and where their own profile falls short. Resumes are typically evaluated manually by recruiters or Applicant Tracking Systems (ATS) that rely on rigid keyword matching, offering little constructive feedback to the candidate.')
pdf.body('As a result, candidates frequently apply to roles that do not match their skill set, or remain unaware of specific, learnable gaps that would make them competitive for roles they are close to qualifying for.')

pdf.section_title('1.2', 'Motivation')
pdf.body('SkillXray was conceived to bridge this information gap by combining resume parsing, natural language processing, and machine learning into a single, accessible web platform. Rather than simply telling a user whether their resume is a match or not, the system quantifies the match, explains which skills are aligned, identifies precisely which skills are missing, and links each missing skill to a concrete, ranked learning resource. This transforms a passive resume check into an actionable career roadmap.')

pdf.section_title('1.3', 'Objectives')
pdf.bullet('To design a system capable of extracting text reliably from resumes in PDF, DOCX, TXT, and image formats, including scanned or Canva-style image-based resumes.')
pdf.bullet('To identify technical skills from unstructured resume text using NLP-based keyword extraction with synonym resolution.')
pdf.bullet('To match extracted skills against a curated database of technology job roles using vector-space similarity techniques.')
pdf.bullet('To classify the overall suitability of a candidate for each matched role using a supervised machine learning model.')
pdf.bullet('To recommend prioritized, direct-link learning resources for every identified skill gap.')
pdf.bullet('To provide a secure, responsive, and user-friendly web interface with authentication and historical tracking.')

pdf.section_title('1.4', 'Scope of the Project')
pdf.body('The current scope of SkillXray is limited to technology-oriented job roles and technical skills; the system explicitly detects and flags resumes belonging to non-technical domains such as medicine, agriculture, or law. The skill database covers fifty-seven technical skills and the job-role database covers ninety roles, both of which are extensible.')

pdf.section_title('1.5', 'Report Structure')
pdf.body('Chapter 2 reviews existing literature. Chapter 3 lists system requirements. Chapter 4 describes the system architecture. Chapter 5 details each functional module. Chapter 6 explains the ML techniques used. Chapter 7 covers implementation details. Chapter 8 discusses results. Chapter 9 concludes and outlines future enhancements.')

# ============================================================
# CHAPTER 2: LITERATURE SURVEY
# ============================================================
pdf.chapter_title(2, 'LITERATURE SURVEY')

pdf.section_title('2.1', 'Applicant Tracking Systems (ATS)')
pdf.body('Traditional ATS platforms used by recruiters rely primarily on exact keyword matching between a resume and a job description. While effective for high-volume filtering, these systems provide binary pass/fail outcomes and rarely offer the candidate any diagnostic feedback about missing qualifications.')

pdf.section_title('2.2', 'TF-IDF and Cosine Similarity in Text Matching')
pdf.body('Term Frequency-Inverse Document Frequency (TF-IDF) combined with Cosine Similarity is a well-established technique in information retrieval for measuring textual similarity between documents. Numerous academic studies have applied TF-IDF-based vector space models to resume-to-job-description matching, demonstrating that it outperforms simple keyword overlap by weighting terms according to their discriminative value across a corpus.')

pdf.section_title('2.3', 'Machine Learning for Candidate Suitability Prediction')
pdf.body('Classification algorithms such as Random Forest, Support Vector Machines, and Logistic Regression have been explored in prior research for predicting candidate-role fit from structured features such as match scores and skill counts. Random Forests are particularly attractive due to their robustness to noisy features and resistance to overfitting on moderate-sized datasets.')

pdf.section_title('2.4', 'OCR-Based Document Processing')
pdf.body('Optical Character Recognition engines such as Tesseract and, more recently, lightweight ONNX-based engines like RapidOCR, have made it feasible to extract text from image-based and scanned documents with reasonable accuracy. This is particularly relevant for resumes exported as images from design tools such as Canva.')

pdf.section_title('2.5', 'Learning Path Recommendation Systems')
pdf.body('Recommendation systems in e-learning contexts typically map identified competency gaps to specific course offerings. SkillXray extends this idea by tying gap-based recommendations directly to the outcome of a resume-to-job matching pipeline rather than to a generic skills questionnaire.')

pdf.section_title('2.6', 'Research Gap Addressed by SkillXray')
pdf.body('While individual components have each been studied independently, few accessible systems integrate all of them into a single end-to-end pipeline. SkillXray addresses this gap by combining multi-format resume ingestion, similarity-based job matching, ML-based suitability prediction, and prioritized course recommendation within one cohesive web application.')

# ============================================================
# CHAPTER 3: SYSTEM REQUIREMENTS
# ============================================================
pdf.chapter_title(3, 'SYSTEM REQUIREMENTS')

pdf.section_title('3.1', 'Hardware Requirements')
pdf.add_table(
    ['Component', 'Minimum Requirement'],
    [
        ['Processor', 'Dual-core CPU, 2.0 GHz or higher'],
        ['RAM', '4 GB (8 GB recommended for OCR)'],
        ['Storage', '2 GB free disk space'],
        ['Display', '1366 x 768 resolution or higher'],
        ['Internet', 'Required for course links and OCR packages'],
    ],
    col_widths=[50, 140]
)

pdf.section_title('3.2', 'Software Requirements')
pdf.add_table(
    ['Category', 'Technology / Tool'],
    [
        ['Operating System', 'Windows 10/11, Linux, or macOS'],
        ['Language', 'Python 3.9+'],
        ['Backend', 'Flask'],
        ['Database', 'SQLite'],
        ['ML', 'scikit-learn (TF-IDF, Cosine Similarity, Random Forest)'],
        ['Text Extraction', 'pdfplumber, PyMuPDF, python-docx'],
        ['OCR', 'RapidOCR (ONNX), Tesseract, Pillow'],
        ['Frontend', 'HTML5, CSS3, Vanilla JavaScript'],
        ['Auth', 'PBKDF2-SHA256 hashing, Flask sessions'],
    ],
    col_widths=[50, 140]
)

pdf.section_title('3.3', 'Functional Requirements')
pdf.bullet('Accept resume uploads in PDF, DOCX, TXT, and image formats.')
pdf.bullet('Extract text and detect skills automatically.')
pdf.bullet('Compute and display Role Match percentages for top matching roles.')
pdf.bullet('Identify skill gaps with corresponding course recommendations.')
pdf.bullet('Allow registered users to view historical analyses.')

pdf.section_title('3.4', 'Non-Functional Requirements')
pdf.bullet('Usability: Intuitive, responsive, dark/light theme support.')
pdf.bullet('Performance: Single analysis completes within seconds.')
pdf.bullet('Security: Passwords stored using salted PBKDF2-SHA256 hashes.')
pdf.bullet('Reliability: Graceful handling of unsupported file types.')
pdf.bullet('Scalability: Easy addition of new job roles and skills.')

# ============================================================
# CHAPTER 4: SYSTEM ARCHITECTURE
# ============================================================
pdf.chapter_title(4, 'SYSTEM ARCHITECTURE')

pdf.section_title('4.1', 'Architectural Overview')
pdf.body('SkillXray follows a layered, modular architecture comprising a Presentation Layer (frontend dashboards), an Application Layer (Flask backend), a Processing Layer (text extraction, NLP, and ML pipelines), and a Data Layer (SQLite database and CSV datasets). This separation allows each layer to evolve independently.')

pdf.section_title('4.2', 'High-Level Data Flow')
pdf.bullet('Step 1: User uploads a resume through the Resume Upload dashboard.')
pdf.bullet('Step 2: Flask routes the file to the appropriate text-extraction handler.')
pdf.bullet('Step 3: Extracted text is passed to the NLP Skill Extraction module.')
pdf.bullet('Step 4: Job Matching Engine computes TF-IDF + Cosine Similarity scores against 90 job roles.')
pdf.bullet('Step 5: Random Forest Classifier predicts suitability label for each role.')
pdf.bullet('Step 6: Skill Gap module cross-references missing skills against courses dataset.')
pdf.bullet('Step 7: Results are rendered and persisted to SQLite for logged-in users.')

pdf.section_title('4.3', 'Architecture Layers')
pdf.add_table(
    ['Layer', 'Components'],
    [
        ['Presentation', 'Home, Upload, Learning Paths, History dashboards'],
        ['Application', 'Flask routes, sessions, authentication'],
        ['Processing', 'Text extraction, NLP, TF-IDF, Random Forest'],
        ['Data', 'SQLite, jobs_dataset.csv, courses_dataset.csv'],
    ],
    col_widths=[40, 150]
)

pdf.section_title('4.4', 'Deployment View')
pdf.body('The application runs as a single Flask process serving API endpoints and frontend assets, backed by a local SQLite file. OCR packages (PyMuPDF, RapidOCR) are auto-installed on first use.')

# ============================================================
# CHAPTER 5: MODULE DESCRIPTION
# ============================================================
pdf.chapter_title(5, 'MODULE DESCRIPTION')

pdf.section_title('5.1', 'Authentication Module')
pdf.body('Handles user registration and login through dedicated pages. Passwords are hashed using PBKDF2-SHA256 with per-user salting. Flask sessions maintain login state.')

pdf.section_title('5.2', 'Text Extraction Module')
pdf.body('Converts uploaded files into plain text:')
pdf.bullet('PDF (text-based): pdfplumber')
pdf.bullet('PDF (scanned/image): PyMuPDF rasterization + OCR')
pdf.bullet('DOCX: python-docx')
pdf.bullet('TXT: direct read')
pdf.bullet('Images (PNG/JPG): RapidOCR or Tesseract fallback')

pdf.section_title('5.3', 'NLP Skill Extraction Module')
pdf.body('Scans extracted text against 57+ technical skills using regex pattern matching with synonym resolution (e.g., "sklearn" to "scikit-learn", "k8s" to "kubernetes").')

pdf.section_title('5.4', 'Job Matching Engine')
pdf.body('Converts skill sets into TF-IDF vectors and computes Cosine Similarity to produce Role Match percentages. Filters zero-percent matches and duplicates, returning top 10 roles.')

pdf.section_title('5.5', 'Suitability Classification Module')
pdf.body('Feeds match score, matched-skill count, and gap count into a Random Forest Classifier (trained on 1000 synthetic samples) to predict High, Medium, or Low suitability.')

pdf.section_title('5.6', 'Skill Gap and Recommendation Module')
pdf.body('For each missing skill, retrieves course title, platform, and direct link from the courses dataset. Priority is computed based on how many roles require the skill (High = 3+, Medium = 2, Low = 1).')

pdf.section_title('5.7', 'Dashboard Modules')
pdf.bullet('Home: Platform intro, workflow guide, feature overview.')
pdf.bullet('Resume Upload: Drag-and-drop, real-time analysis, skills + matches + gaps.')
pdf.bullet('Learning Paths: Course cards with priority levels and direct links.')
pdf.bullet('History: Past analyses with "View Full Analysis" restore button.')

pdf.section_title('5.8', 'Non-Tech Field Detection')
pdf.body('Detects non-technical domain indicators (medicine, agriculture, law) and warns users when the resume does not belong to a technology domain.')

# ============================================================
# CHAPTER 6: ML TECHNIQUES
# ============================================================
pdf.chapter_title(6, 'ML TECHNIQUES & ALGORITHMS')

pdf.section_title('6.1', 'TF-IDF Vectorization')
pdf.body('Term Frequency-Inverse Document Frequency converts skill text into weighted numerical vectors. Terms frequent in a specific document but rare across the corpus receive higher weight, emphasizing distinctive skills.')

pdf.section_title('6.2', 'Cosine Similarity')
pdf.body('Measures the cosine of the angle between two TF-IDF vectors (resume vs. job role), producing a 0-to-1 score scaled to a percentage as the Role Match %.')

pdf.section_title('6.3', 'Random Forest Classifier')
pdf.body('An ensemble of decision trees trained on 1000 synthetic samples with 3 features (match score, matched count, gap count). Outputs High/Medium/Low suitability. Robust to overfitting and noisy features.')

pdf.section_title('6.4', 'OCR-Based Text Extraction')
pdf.body('RapidOCR (ONNX Runtime) is the primary OCR engine for its speed and lightweight footprint, with Tesseract as fallback. Applied to image files and scanned PDF pages.')

pdf.section_title('6.5', 'NLP Keyword Extraction')
pdf.body('Regex-based scanning against 57+ skills with synonym resolution for abbreviations and alternate spellings.')

pdf.section_title('6.6', 'ML Pipeline Summary')
pdf.add_table(
    ['Stage', 'Technique', 'Purpose'],
    [
        ['Detection', 'Regex + Synonyms', 'Identify skills from text'],
        ['Vectorization', 'TF-IDF', 'Convert to numerical vectors'],
        ['Scoring', 'Cosine Similarity', 'Compute Role Match %'],
        ['Prediction', 'Random Forest', 'Predict suitability level'],
        ['Digitization', 'RapidOCR/Tesseract', 'Extract text from images'],
    ],
    col_widths=[40, 50, 100]
)

# ============================================================
# CHAPTER 7: IMPLEMENTATION
# ============================================================
pdf.chapter_title(7, 'IMPLEMENTATION DETAILS')

pdf.section_title('7.1', 'Backend Implementation')
pdf.body('Python + Flask micro-framework. Routes handle uploads, trigger analysis pipeline, manage sessions, and serve JSON/HTML responses. SQLite stores users (hashed credentials) and analysis history.')

pdf.section_title('7.2', 'Dataset Preparation')
pdf.bullet('jobs_dataset.csv: 90 tech job roles with required skills.')
pdf.bullet('courses_dataset.csv: 57 skills mapped to courses with platform and link.')

pdf.section_title('7.3', 'Text Extraction Pipeline')
pdf.body('File extension and structure inspection determines the extraction method. PyMuPDF and RapidOCR auto-install on first OCR invocation.')

pdf.section_title('7.4', 'Skill Extraction and Matching')
pdf.body('Text is lower-cased, normalized, scanned against skill dictionary with synonym resolution, then vectorized with TF-IDF and matched via Cosine Similarity.')

pdf.section_title('7.5', 'Suitability Prediction')
pdf.body('Match score, matched count, and gap count are fed to the Random Forest for High/Medium/Low classification.')

pdf.section_title('7.6', 'Frontend Implementation')
pdf.body('Vanilla HTML5/CSS3/JavaScript with drag-and-drop upload, animated overlay, dynamic result cards, dark/light theme, custom cursor, and responsive design.')

pdf.section_title('7.7', 'Security')
pdf.body('PBKDF2-SHA256 hashing with per-user salt. Flask sessions for auth state. Route-level checks for protected endpoints.')

# ============================================================
# CHAPTER 8: RESULTS
# ============================================================
pdf.chapter_title(8, 'RESULTS & SCREENSHOTS')

pdf.section_title('8.1', 'Home Dashboard')
pdf.body('[Insert Screenshot: Home Dashboard] - Displays platform introduction, workflow guide, and feature overview.')

pdf.section_title('8.2', 'Resume Upload and Analysis')
pdf.body('[Insert Screenshot: Resume Upload] - Shows upload area, analyzing overlay, and results:')
pdf.bullet('All identified skills from the resume.')
pdf.bullet('Top 10 matching job roles ranked by Role Match %.')
pdf.bullet('Aligned skills and skill gaps for each role.')

pdf.section_title('8.3', 'Learning Paths Dashboard')
pdf.body('[Insert Screenshot: Learning Paths] - Course cards with priority levels and direct enrollment links.')

pdf.section_title('8.4', 'History Dashboard')
pdf.body('[Insert Screenshot: History] - Past analyses with date, skills, best match, and restore button.')

pdf.section_title('8.5', 'Authentication Pages')
pdf.body('[Insert Screenshot: Login & Register] - Separate pages with validation and secure handling.')

pdf.section_title('8.6', 'Observations')
pdf.bullet('Synonym resolution improved skill-detection recall for abbreviated names.')
pdf.bullet('OCR successfully extracted skills from image-based and Canva resumes.')
pdf.bullet('Random Forest suitability labels aligned intuitively with match scores.')

# ============================================================
# CHAPTER 9: CONCLUSION
# ============================================================
pdf.chapter_title(9, 'CONCLUSION & FUTURE ENHANCEMENTS')

pdf.section_title('9.1', 'Conclusion')
pdf.body('SkillXray successfully demonstrates an end-to-end pipeline that transforms a raw resume into a structured, actionable career analysis. By combining multi-format text extraction, NLP-based skill detection, TF-IDF + Cosine Similarity matching, Random Forest classification, and prioritized course recommendation, the system addresses a genuine gap between generic ATS screening and diagnostic resume analysis.')
pdf.body('OCR support ensures accessibility for image-based resumes, while secure authentication and history tracking enable longitudinal self-assessment.')

pdf.section_title('9.2', 'Future Enhancements')
pdf.bullet('Expand databases beyond 90 roles and 57 skills.')
pdf.bullet('Incorporate BERT-family embeddings for context-aware matching.')
pdf.bullet('Integrate live job-board APIs for current openings.')
pdf.bullet('Add multi-language resume support.')
pdf.bullet('Resume improvement suggestions beyond skill gaps.')
pdf.bullet('Export analysis as downloadable PDF.')
pdf.bullet('Cloud deployment with Docker/Kubernetes for scale.')

# ============================================================
# REFERENCES
# ============================================================
pdf.add_page()
pdf.set_font('Helvetica', 'B', 16)
pdf.set_text_color(31, 73, 125)
pdf.cell(0, 14, 'REFERENCES', ln=True)
pdf.ln(6)

refs = [
    '[1] Salton, G., & Buckley, C. (1988). Term-weighting approaches in automatic text retrieval. Information Processing & Management, 24(5), 513-523.',
    '[2] Breiman, L. (2001). Random Forests. Machine Learning, 45(1), 5-32.',
    '[3] Pedregosa, F., et al. (2011). Scikit-learn: Machine Learning in Python. JMLR, 12, 2825-2830.',
    '[4] Smith, R. (2007). An Overview of the Tesseract OCR Engine. ICDAR.',
    '[5] Grinberg, M. (2018). Flask Web Development (2nd ed.). O\'Reilly Media.',
    '[6] Manning, C. D., et al. (2008). Introduction to Information Retrieval. Cambridge University Press.',
    '[7] Flask Documentation. https://flask.palletsprojects.com/',
    '[8] scikit-learn Documentation. https://scikit-learn.org/',
    '[9] pdfplumber. https://github.com/jsvine/pdfplumber',
    '[10] PyMuPDF. https://pymupdf.readthedocs.io/',
    '[11] RapidOCR. https://github.com/RapidAI/RapidOCR',
    '[12] Course platforms: Coursera, Udemy, Simplilearn, Great Learning, DeepLearning.AI, SWAYAM, Cisco, NVIDIA.',
]
for ref in refs:
    pdf.set_font('Times', '', 11)
    pdf.set_text_color(30, 30, 30)
    pdf.multi_cell(0, 6, ref)
    pdf.ln(2)

# ============================================================
# APPENDIX A
# ============================================================
pdf.add_page()
pdf.set_font('Helvetica', 'B', 16)
pdf.set_text_color(31, 73, 125)
pdf.cell(0, 14, 'APPENDIX A - DELIVERABLES', ln=True)
pdf.ln(6)

pdf.add_table(
    ['Deliverable', 'Description', 'Status'],
    [
        ['app.py', 'Flask application (backend + frontend)', 'Completed'],
        ['job_recommender.py', 'ML pipeline (extraction, matching)', 'Completed'],
        ['jobs_dataset.csv', '90 tech job roles', 'Completed'],
        ['courses_dataset.csv', '57 skills mapped to courses', 'Completed'],
        ['skillxray.db', 'SQLite (users + history)', 'Completed'],
        ['Presentation', '10-slide PPT', 'Completed'],
        ['Project Report', 'This document', 'Completed'],
    ],
    col_widths=[50, 100, 40]
)

# ============================================================
# APPENDIX B
# ============================================================
pdf.add_page()
pdf.set_font('Helvetica', 'B', 16)
pdf.set_text_color(31, 73, 125)
pdf.cell(0, 14, 'APPENDIX B - ABBREVIATIONS', ln=True)
pdf.ln(6)

pdf.add_table(
    ['Abbreviation', 'Full Form'],
    [
        ['NLP', 'Natural Language Processing'],
        ['TF-IDF', 'Term Frequency - Inverse Document Frequency'],
        ['OCR', 'Optical Character Recognition'],
        ['ONNX', 'Open Neural Network Exchange'],
        ['ML', 'Machine Learning'],
        ['ATS', 'Applicant Tracking System'],
        ['CSV', 'Comma-Separated Values'],
        ['PDF', 'Portable Document Format'],
        ['API', 'Application Programming Interface'],
        ['UI/UX', 'User Interface / User Experience'],
        ['PBKDF2', 'Password-Based Key Derivation Function 2'],
        ['SHA-256', 'Secure Hash Algorithm 256-bit'],
    ],
    col_widths=[50, 140]
)

# ============================================================
# SAVE
# ============================================================
output = 'SkillXray_Project_Report.pdf'
pdf.output(output)
print(f'PDF saved: {output}')
print(f'Pages: {pdf.page_no()}')
