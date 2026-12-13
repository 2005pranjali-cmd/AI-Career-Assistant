from flask import Flask, render_template, request, redirect, url_for, session
import os
from docx import Document
import pdfplumber
from config.db import db
import hashlib
from services.ai_service import get_all_ai_content
from bson import ObjectId

import re


def clean_ai_text(text):
    text = str(text or "")
    text = text.replace("\\n", "\n")
    text = text.replace("\\\n", "\n")
    text = re.sub(r"\\([.!?])", r"\1", text)
    return text.strip()


def parse_skill_suggestions(text):
    text = clean_ai_text(text)
    pattern = re.compile(
        r"(?is)(.*?)\s+Why it matters:\s*(.*?)"
        r"\s+Learn from:\s*(.*?)"
        r"\s+Practice project:\s*(.*?)"
        r"(?=\s+[A-Z][A-Za-z0-9 .+#/&()-]{1,45}\s+Why it matters:|$)"
    )

    skills = []
    for match in pattern.finditer(text):
        skill, why, learn_from, project = match.groups()
        skills.append({
            "skill": skill.strip(),
            "why": why.strip(),
            "learn_from": learn_from.strip(),
            "project": project.strip()
        })

    return {"skills": skills}


def parse_interview_questions(text):
    text = clean_ai_text(text)
    result = {
        "technical": [],
        "project_based": [],
        "behavioral": []
    }

    sections = {
        "TECHNICAL": "technical",
        "PROJECT-BASED": "project_based",
        "BEHAVIORAL": "behavioral"
    }

    matches = list(re.finditer(
        r"(?im)^\s*(TECHNICAL|PROJECT-BASED|BEHAVIORAL)\s*$",
        text
    ))

    for index, match in enumerate(matches):
        section_name = sections[match.group(1).upper()]
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        section_text = text[match.end():end]

        questions = re.findall(
            r"(?m)^\s*\d+[.)]\s*(.+?)\s*$",
            section_text
        )

        result[section_name] = [
            {"question": q.strip(), "answer": ""}
            for q in questions
        ]

    return result

app = Flask(__name__)
app.secret_key = "mysecretkey123"

UPLOAD_FOLDER = "uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

ROLE_SKILLS = {
    "Backend Developer": ["python", "flask", "django", "sql", "rest api", "git", "database", "postman", "authentication", "docker"],
    "Frontend Developer": ["html", "css", "javascript", "react", "responsive design", "git", "tailwind", "figma", "typescript", "api integration"],
    "Full Stack Developer": ["html", "css", "javascript", "python", "sql", "git", "api", "react", "node", "database design"],
    "Data Analyst": ["sql", "excel", "python", "power bi", "statistics", "data visualization", "pandas", "tableau", "data cleaning", "reporting"],
    "Data Scientist": ["python", "machine learning", "pandas", "numpy", "statistics", "sql", "scikit-learn", "data visualization", "deep learning", "model evaluation"],
    "DevOps Engineer": ["docker", "kubernetes", "ci/cd", "linux", "aws", "git", "jenkins", "terraform", "monitoring", "shell scripting"],
}



def extract_docx(path):
    doc = Document(path)
    text = ""
    for para in doc.paragraphs:
        text += para.text + "\n"
    return text


def extract_pdf(path):
    text = ""
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    return text


def calculate_score(resume_text, job_role):
    resume_text_lower = resume_text.lower()
    required_skills = ROLE_SKILLS.get(job_role, [])

    found = [skill for skill in required_skills if skill in resume_text_lower]
    missing = [skill for skill in required_skills if skill not in resume_text_lower]

    score = int((len(found) / len(required_skills)) * 100) if required_skills else 0
    return score, missing


def get_ai_cache():
    key = session.get('ai_key')
    return db.ai_cache.find_one({"_id": key}) if key else None

def compute_formatting_score(resume_text):
    text = resume_text
    word_count = len(text.split())

    has_email = bool(re.search(r'[\w\.-]+@[\w\.-]+\.\w+', text))
    has_phone = bool(re.search(r'(\+?\d[\d\-\s]{8,}\d)', text))
    has_sections = any(k in text.lower() for k in ['experience', 'education', 'skills', 'projects'])
    reasonable_length = 150 <= word_count <= 1500

    checks_passed = sum([has_email, has_phone, has_sections, reasonable_length])
    score = int((checks_passed / 4) * 100)

    details = []
    details.append("✓ Email found" if has_email else "⚠ No email detected")
    details.append("✓ Phone number found" if has_phone else "⚠ No phone number detected")
    details.append("✓ Standard sections found" if has_sections else "⚠ Missing standard section headers (Experience/Education/Skills)")
    details.append("✓ Good length" if reasonable_length else "⚠ Resume length may be too short or too long")

    return score, details


def compute_impact_score(resume_text):
    lines = [l.strip() for l in resume_text.split('\n') if l.strip()]
    if not lines:
        return 0, ["No content found"]

    quantified = sum(1 for l in lines if any(ch.isdigit() for ch in l))
    ratio = quantified / len(lines)
    score = min(int(ratio * 200), 100)

    details = [f"{quantified} of {len(lines)} lines contain numbers/metrics"]
    if score < 40:
        details.append("⚠ Add more quantified achievements (e.g. 'reduced load time by 30%')")
    else:
        details.append("✓ Good use of quantified achievements")

    return score, details
    
    resume_text_lower = resume_text.lower()
    required_skills = ROLE_SKILLS.get(job_role, [])

    found = [skill for skill in required_skills if skill in resume_text_lower]
    missing = [skill for skill in required_skills if skill not in resume_text_lower]

    score = int((len(found) / len(required_skills)) * 100) if required_skills else 0
    return score, missing


@app.route('/')
def home():
    return render_template('landing.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')

        db.users.insert_one({
            "name": name,
            "email": email,
            "password": password
        })

        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        user = db.users.find_one({
            "email": email,
            "password": password
        })

        if user:
            session.clear() 
            session['user_id'] = email
            session['user_name'] = user.get('name', 'User')
            return redirect(url_for('select_role'))
        return "Invalid Email or Password ❌"

    return render_template('login.html')


@app.route('/select-role', methods=['GET', 'POST'])
def select_role():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        job_role = request.form.get('job_role')
        session['job_role'] = job_role
        return redirect(url_for('dashboard'))

    return render_template('select_role.html')


@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if 'job_role' not in session:
        return redirect(url_for('select_role'))

    data = get_ai_cache() or {}
    phases_count = len(data.get("phases", []))
    questions_count = (
        len(data.get("technical", []))
        + len(data.get("project_based", []))
        + len(data.get("behavioral", []))
    )

    return render_template(
        'dashboard.html',
        user_name=session.get('user_name', 'User'),
        job_role=session.get('job_role'),
        score=session.get('last_score', 0),
        missing_skills=session.get('missing_skills', []),
        resume_filename=session.get('resume_filename'),
        phases_count=phases_count,
        questions_count=questions_count
    )

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/upload', methods=['POST'])
def upload_resume():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    file = request.files['resume']
    if not file:
        return "No file selected"

    path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
    file.save(path)

    if file.filename.lower().endswith('.pdf'):
        resume_text = extract_pdf(path)
    elif file.filename.lower().endswith('.docx'):
        resume_text = extract_docx(path)
    else:
        return "Only PDF or DOCX files are supported"

    job_role = session.get('job_role', 'Backend Developer')
    score, missing_skills = calculate_score(resume_text, job_role)

    session['last_score'] = score
    session['missing_skills'] = missing_skills
    session['resume_filename'] = file.filename

    cache_key = hashlib.sha256((resume_text + job_role).encode()).hexdigest()
    if not db.ai_cache.find_one({"_id": cache_key}):
        data = get_all_ai_content(resume_text, missing_skills, job_role)
        if data:
            data["_id"] = cache_key
            db.ai_cache.insert_one(data)
    session['ai_key'] = cache_key

    db.resume_history.insert_one({
        "email": session['user_id'],
        "filename": file.filename,
        "role": job_role,
        "score": score,
        "missing_skills": missing_skills
    })

    return redirect(url_for('dashboard'))

@app.route('/resume-history')
def resume_history():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    history = list(
        db.resume_history.find({"email": session['user_id']}).sort("_id", -1)
    )
    return render_template(
        'resume_history.html',
        user_name=session.get('user_name', 'User'),
        job_role=session.get('job_role'),
        history=history
    )
@app.route('/ats-score')
def ats_score():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    job_role = session.get('job_role')
    missing_skills = session.get('missing_skills', [])
    all_skills = ROLE_SKILLS.get(job_role, [])
    found_skills = [s for s in all_skills if s not in missing_skills]

    return render_template(
        'ats_score.html',
        user_name=session.get('user_name', 'User'),
        job_role=job_role,
        score=session.get('last_score', 0),
        found_skills=found_skills,
        missing_skills=missing_skills
    )



@app.route('/skill-gap')
def skill_gap():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    data = get_ai_cache() or {}
    return render_template('skill_gap.html',
        user_name=session.get('user_name', 'User'),
        job_role=session.get('job_role'),
        missing_skills=session.get('missing_skills', []),
        ai_suggestions={"skills": data.get("skills", [])})


@app.route('/roadmap')
def roadmap():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    data = get_ai_cache() or {}
    return render_template('roadmap.html',
        user_name=session.get('user_name', 'User'),
        job_role=session.get('job_role'),
        roadmap_content={"phases": data.get("phases", []),
                         "capstone": data.get("capstone", "AI content unavailable right now. Please re-upload later.")})


@app.route('/interview-questions')
def interview_questions():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    data = get_ai_cache() or {}
    return render_template('interview_questions.html',
        user_name=session.get('user_name', 'User'),
        job_role=session.get('job_role'),
        interview_questions={"technical": data.get("technical", []),
                             "project_based": data.get("project_based", []),
                             "behavioral": data.get("behavioral", [])})



@app.route('/settings')
def settings():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    return render_template(
        'settings.html',
        user_name=session.get('user_name', 'User'),
        job_role=session.get('job_role')
    )


if __name__ == '__main__':
    app.run(debug=True)