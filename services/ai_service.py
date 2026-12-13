import google.generativeai as genai
import os
import json
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

JSON_CONFIG = {"response_mime_type": "application/json"}


def get_all_ai_content(resume_text, missing_skills, job_role):
    try:
        skills_text = ", ".join(missing_skills) if missing_skills else "none"
        prompt = f"""A student is targeting a {job_role} role. Missing skills: {skills_text}.

Return ONLY valid JSON in exactly this shape:
{{
  "skills": [{{"skill": "", "why": "", "learn_from": "course/channel name + platform", "project": ""}}],
  "phases": [{{"period": "Week 1-2", "focus": "", "reason": ""}}],
  "capstone": "2-sentence project idea combining the missing skills",
  "technical": [{{"question": "", "answer": "2-3 sentence sample answer"}}],
  "project_based": [{{"question": "", "answer": ""}}],
  "behavioral": [{{"question": "", "answer": ""}}]
}}

Give one entry in "skills" per missing skill, 2-3 phases, 4 technical, 3 project_based (about projects in the resume), 3 behavioral questions.

Resume:
{resume_text[:3000]}"""
        model = genai.GenerativeModel("gemini-3.6-flash")
        response = model.generate_content(prompt, generation_config=JSON_CONFIG)
        return json.loads(response.text)
    except Exception as e:
        print("AI Error (all_content):", e)
        return None