"""Resume parsing service — extracts structured data from PDF, DOCX, and TXT files."""

import json
import os
import re
from pathlib import Path
from typing import Optional

from app.config import settings


async def extract_text_from_pdf(file_path: str) -> str:
    """Extract text from a PDF file using PyPDF2."""
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(file_path)
        text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text.strip()
    except Exception as e:
        raise ValueError(f"Failed to parse PDF: {e}")


async def extract_text_from_docx(file_path: str) -> str:
    """Extract text from a DOCX file using python-docx."""
    try:
        from docx import Document
        doc = Document(file_path)
        text = "\n".join([p.text for p in doc.paragraphs])
        return text.strip()
    except Exception as e:
        raise ValueError(f"Failed to parse DOCX: {e}")


async def extract_text_from_txt(file_path: str) -> str:
    """Extract text from a plain text file."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except Exception as e:
        raise ValueError(f"Failed to read text file: {e}")


async def extract_text(file_path: str, file_type: str) -> str:
    """Extract text from a resume file based on its type."""
    if file_type == "pdf":
        return await extract_text_from_pdf(file_path)
    elif file_type == "docx":
        return await extract_text_from_docx(file_path)
    elif file_type == "txt":
        return await extract_text_from_txt(file_path)
    else:
        raise ValueError(f"Unsupported file type: {file_type}")


def _extract_email(text: str) -> Optional[str]:
    """Extract email address from text."""
    match = re.search(r'[\w.+-]+@[\w-]+\.[\w.-]+', text)
    return match.group(0) if match else None


def _extract_phone(text: str) -> Optional[str]:
    """Extract phone number from text."""
    match = re.search(r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', text)
    return match.group(0) if match else None


def _extract_linkedin(text: str) -> Optional[str]:
    """Extract LinkedIn URL from text."""
    match = re.search(r'https?://(www\.)?linkedin\.com/\S+', text)
    return match.group(0) if match else None


def _extract_skills(text: str) -> list[str]:
    """Extract likely skills from resume text using keyword heuristics."""
    # Common skill keywords
    skill_patterns = [
        r'\b(JavaScript|TypeScript|Python|Java|Go|Rust|C\+\+|C#|Ruby|PHP|Swift|Kotlin|Scala)\b',
        r'\b(React|Angular|Vue|Next\.?js|Nuxt|Svelte|Node\.?js|Express|Django|Flask|FastAPI|Spring|Laravel|Rails)\b',
        r'\b(PostgreSQL|MySQL|MongoDB|Redis|SQLite|DynamoDB|Cassandra|Elasticsearch)\b',
        r'\b(AWS|Azure|GCP|Docker|Kubernetes|Terraform|CI/CD|Jenkins|GitHub Actions)\b',
        r'\b(Machine Learning|Deep Learning|NLP|Computer Vision|LLM|GPT|AI)\b',
        r'\b(Agile|Scrum|Kanban|JIRA|Confluence|Git|Linux|REST|GraphQL|gRPC)\b',
    ]
    skills = set()
    for pattern in skill_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for m in matches:
            skills.add(m.strip())
    return sorted(skills)


async def parse_resume_basic(file_path: str, file_type: str) -> dict:
    """Parse a resume file and extract basic structured information.

    Returns a dict with: full_text, contact_info, skills, and a summary.
    For richer parsing, use the AI-powered parse_resume_ai() instead.
    """
    text = await extract_text(file_path, file_type)
    if not text:
        return {"error": "No text could be extracted from the resume"}

    # Extract contact info
    contact = {
        "email": _extract_email(text),
        "phone": _extract_phone(text),
        "linkedin": _extract_linkedin(text),
    }

    # Extract skills
    skills = _extract_skills(text)

    return {
        "full_text": text,
        "contact": contact,
        "skills": skills,
        "word_count": len(text.split()),
        "line_count": len(text.splitlines()),
    }


def save_uploaded_file(file_bytes: bytes, filename: str, user_id: str) -> str:
    """Save an uploaded file to disk and return the path."""
    upload_dir = Path(settings.upload_dir) / user_id
    upload_dir.mkdir(parents=True, exist_ok=True)

    # Ensure unique filename
    base, ext = os.path.splitext(filename)
    save_path = upload_dir / filename
    counter = 1
    while save_path.exists():
        save_path = upload_dir / f"{base}_{counter}{ext}"
        counter += 1

    save_path.write_bytes(file_bytes)
    return str(save_path)