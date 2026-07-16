"""Job matching engine — ranks candidates against job descriptions with explainable scores."""

from typing import Optional


async def match_candidates(candidates: list[dict], job_description: str) -> list[dict]:
    """Rank a list of candidates against a job description.

    Args:
        candidates: List of candidate dicts, each with at least 'id', 'resume_text', 'skills'
        job_description: The job description text to match against.

    Returns:
        List of candidates sorted by match score (highest first), with scores added.
    """
    scored = []
    for candidate in candidates:
        score = await _compute_match_score(candidate, job_description)
        scored.append({**candidate, "match_score": score})

    scored.sort(key=lambda c: c["match_score"]["overall_score"], reverse=True)
    return scored


async def _compute_match_score(candidate: dict, job_description: str) -> dict:
    """Compute a match score for a single candidate.

    Performs a lightweight local heuristic score first, then optionally
    enhances with AI-powered analysis via the ai_service.
    """
    candidate_skills = set(s.lower() for s in candidate.get("skills", []))
    candidate_text = (candidate.get("resume_text") or "").lower()
    jd_lower = job_description.lower()

    # Extract likely keywords from JD (simple heuristic)
    import re
    # Common tech/role keywords
    common_words = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
                    "of", "with", "by", "is", "are", "was", "were", "be", "been", "being",
                    "have", "has", "had", "do", "does", "did", "will", "would", "could",
                    "should", "may", "might", "shall", "can", "need", "must", "able",
                    "experience", "years", "work", "job", "role", "position", "team",
                    "company", "including", "such", "etc", "etc.", "e.g.", "i.e."}

    # Extract words that look like skills/requirements (capitalized or technical terms)
    words = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', job_description)
    # Also grab anything in backticks or quotes
    technical_terms = re.findall(r'[`"\' ]([A-Za-z0-9#+.\-]+(?:[/\s][A-Za-z0-9#+.\-]+)*)[`"\']', job_description)

    all_terms = set(w.lower() for w in words + technical_terms)
    all_terms = {t for t in all_terms if t not in common_words and len(t) > 2}

    # Calculate keyword coverage
    matched_keywords = [kw for kw in all_terms if kw in candidate_text]
    keyword_coverage = len(matched_keywords) / len(all_terms) * 100 if all_terms else 50

    # Skills match
    jd_skills_found = set()
    for skill in candidate_skills:
        if skill in jd_lower:
            jd_skills_found.add(skill)
    skills_match_pct = len(jd_skills_found) / max(len(candidate_skills), 1) * 100

    # Overall heuristic score
    overall = (keyword_coverage * 0.4 + skills_match_pct * 0.6)

    return {
        "overall_score": round(overall, 1),
        "keyword_coverage": round(keyword_coverage, 1),
        "skills_match": round(skills_match_pct, 1),
        "matched_keywords": matched_keywords[:20],
        "total_keywords": len(all_terms),
        "matched_keyword_count": len(matched_keywords),
    }


async def rank_candidates_for_job(
    candidates: list[dict],
    job_description: str,
    use_ai: bool = False,
) -> list[dict]:
    """Rank candidates for a job, optionally using AI enhancement.

    Args:
        candidates: List of candidate dicts
        job_description: The job description
        use_ai: If True, uses Claude AI for deeper analysis

    Returns:
        Sorted list of candidates with match scores
    """
    scored = await match_candidates(candidates, job_description)

    if use_ai:
        try:
            from app.services.ai_service import score_candidate
            # Enhance top candidates with AI
            for i, candidate in enumerate(scored[:5]):
                ai_score = await score_candidate(
                    candidate.get("resume_text", ""), job_description
                )
                scored[i]["ai_score"] = ai_score
                scored[i]["match_score"]["ai_enhanced"] = ai_score.get("overall_score")
        except Exception:
            # If AI service is unavailable, use heuristic scores
            pass

    return scored