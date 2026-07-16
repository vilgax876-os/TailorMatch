"""AI service — integrates with Anthropic Claude for resume tailoring, job matching, and analysis."""

import json
import os
from typing import Optional

from app.config import settings


def _get_anthropic_client():
    """Get an Anthropic client instance."""
    try:
        from anthropic import Anthropic
        api_key = settings.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError(
                "Anthropic API key not configured. "
                "Set ANTHROPIC_API_KEY in .env or environment variables."
            )
        return Anthropic(api_key=api_key)
    except ImportError:
        raise ImportError("anthropic package not installed. Run: pip install anthropic")


async def tailor_resume(
    resume_text: str,
    job_description: str,
    tone: str = "professional",
    keywords: Optional[list[str]] = None,
) -> dict:
    """Use Claude to tailor a resume to a specific job description.

    Args:
        resume_text: The full text of the candidate's resume.
        job_description: The job description to tailor for.
        tone: The desired tone (professional, concise, detailed).
        keywords: Optional list of keywords to emphasize.

    Returns:
        Dict with tailored_resume, changes_summary, and ats_score.
    """
    client = _get_anthropic_client()

    keyword_instruction = ""
    if keywords:
        keyword_instruction = f"Emphasize these keywords: {', '.join(keywords)}"

    prompt = f"""You are an expert resume writer and ATS optimization specialist.

Your task is to tailor the following resume to match the job description below.

RESUME:
{resume_text}

JOB DESCRIPTION:
{job_description}

INSTRUCTIONS:
1. Rewrite the resume to highlight the skills and experience most relevant to this job.
2. Use ATS-friendly formatting (standard section headers, no columns/tables).
3. Incorporate relevant keywords from the job description naturally.
4. Keep the same factual information — do not fabricate experience.
5. Tone: {tone}.
{keyword_instruction}

Return your response as a JSON object with these fields:
- "tailored_resume": The full rewritten resume text
- "changes_summary": A brief summary of what was changed and why
- "ats_score": An estimated ATS compatibility score (0-100)
- "matched_keywords": List of keywords from the JD found in the resume
- "missing_keywords": List of important keywords from the JD not found in the resume
"""

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=4000,
        temperature=0.3,
        messages=[{"role": "user", "content": prompt}],
    )

    content = response.content[0].text if response.content else ""

    # Parse JSON from response
    try:
        # Try to find JSON block in the response
        json_start = content.find("{")
        json_end = content.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            result = json.loads(content[json_start:json_end])
        else:
            result = json.loads(content)
    except json.JSONDecodeError:
        result = {
            "tailored_resume": content,
            "changes_summary": "AI processing completed (raw output)",
            "ats_score": None,
            "matched_keywords": [],
            "missing_keywords": [],
        }

    return result


async def score_candidate(
    resume_text: str,
    job_description: str,
) -> dict:
    """Score a candidate's resume against a job description.

    Returns a detailed match score with breakdown.
    """
    client = _get_anthropic_client()

    prompt = f"""You are an expert hiring manager and ATS analyst.

Evaluate how well the following resume matches the job description.

RESUME:
{resume_text}

JOB DESCRIPTION:
{job_description}

Return a JSON object with:
- "overall_score": Overall match score (0-100)
- "skills_match": Skills alignment score (0-100)
- "experience_match": Experience relevance score (0-100)
- "education_match": Education requirements score (0-100)
- "keyword_coverage": Percentage of JD keywords found (0-100)
- "strengths": List of top strengths the candidate brings
- "gaps": List of gaps or missing requirements
- "recommendation": hire, maybe, or pass
- "explanation": A brief explanation of the score
"""

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=2000,
        temperature=0.2,
        messages=[{"role": "user", "content": prompt}],
    )

    content = response.content[0].text if response.content else ""

    try:
        json_start = content.find("{")
        json_end = content.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            result = json.loads(content[json_start:json_end])
        else:
            result = json.loads(content)
    except json.JSONDecodeError:
        result = {
            "overall_score": None,
            "skills_match": None,
            "experience_match": None,
            "education_match": None,
            "keyword_coverage": None,
            "strengths": [],
            "gaps": [],
            "recommendation": "unknown",
            "explanation": "Could not parse AI response",
        }

    return result


async def generate_cover_letter(
    resume_text: str,
    job_description: str,
    company_name: str = "",
    tone: str = "professional",
) -> str:
    """Generate a tailored cover letter using Claude."""
    client = _get_anthropic_client()

    company_context = f" at {company_name}" if company_name else ""

    prompt = f"""Write a tailored cover letter{company_context} based on the following resume and job description.

RESUME:
{resume_text}

JOB DESCRIPTION:
{job_description}

Tone: {tone}

Write a compelling cover letter that:
1. Opens with enthusiasm for the role
2. Highlights 2-3 key achievements from the resume relevant to the job
3. Connects the candidate's experience to the company's needs
4. Closes with a call to action

Keep it to 3-4 paragraphs. Do not include placeholders in brackets.
"""

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1500,
        temperature=0.5,
        messages=[{"role": "user", "content": prompt}],
    )

    return response.content[0].text if response.content else ""


async def extract_keywords(job_description: str) -> list[str]:
    """Extract key skills and requirements from a job description."""
    client = _get_anthropic_client()

    prompt = f"""Extract the top 20 most important keywords, skills, and requirements from this job description.
Return as a JSON array of strings only.

JOB DESCRIPTION:
{job_description}
"""

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1000,
        temperature=0.1,
        messages=[{"role": "user", "content": prompt}],
    )

    content = response.content[0].text if response.content else "[]"

    try:
        json_start = content.find("[")
        json_end = content.rfind("]") + 1
        if json_start >= 0 and json_end > json_start:
            return json.loads(content[json_start:json_end])
        return json.loads(content)
    except json.JSONDecodeError:
        return []