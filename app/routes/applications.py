"""Application routes — submit applications, score candidates, track status."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.application import Application
from app.models.job import Job
from app.models.resume import Resume
from app.models.user import User
from app.routes.auth import get_current_user
from app.services.ai_service import score_candidate, generate_cover_letter
from app.services.job_matcher import rank_candidates_for_job

router = APIRouter(prefix="/api/applications", tags=["applications"])


class ApplicationCreate(BaseModel):
    job_id: str
    resume_id: str
    generate_cover_letter: bool = False


class ApplicationResponse(BaseModel):
    id: str
    job_id: str
    resume_id: str
    candidate_id: str
    tailored_resume_path: str | None = None
    match_score: dict | None = None
    cover_letter_path: str | None = None
    status: str
    notes: str | None = None
    created_at: str | None = None


class ScoreResponse(BaseModel):
    overall_score: float | None
    skills_match: float | None
    experience_match: float | None
    education_match: float | None
    keyword_coverage: float | None
    strengths: list[str] = []
    gaps: list[str] = []
    recommendation: str
    explanation: str


@router.post("/", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
async def submit_application(
    request: ApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Submit a job application with a resume."""
    # Verify job exists
    job = db.query(Job).filter(Job.id == request.job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    # Verify resume belongs to user
    resume = db.query(Resume).filter(
        Resume.id == request.resume_id,
        Resume.user_id == current_user.id,
    ).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    # Check for duplicate
    existing = db.query(Application).filter(
        Application.job_id == request.job_id,
        Application.candidate_id == current_user.id,
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already applied to this job",
        )

    # Create application
    application = Application(
        job_id=request.job_id,
        resume_id=request.resume_id,
        candidate_id=current_user.id,
    )
    db.add(application)
    db.commit()
    db.refresh(application)

    # Compute match score in background
    import json
    try:
        parsed_data = json.loads(resume.parsed_data) if isinstance(resume.parsed_data, str) and resume.parsed_data else None
        resume_text = parsed_data.get("full_text", "") if parsed_data else ""

        if resume_text:
            ai_score = await score_candidate(resume_text, job.description)
            application.match_score = json.dumps(ai_score)
            db.commit()
    except Exception:
        pass  # scoring is optional

    return ApplicationResponse(**application.to_dict())


@router.get("/", response_model=list[ApplicationResponse])
async def list_applications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List applications for the current user.

    Job seekers see their own applications. Recruiters see applications to their jobs.
    """
    query = db.query(Application)
    if current_user.role == "recruiter":
        # Recruiters see applications to their jobs
        query = query.join(Job).filter(Job.user_id == current_user.id)
    else:
        query = query.filter(Application.candidate_id == current_user.id)

    applications = query.order_by(Application.created_at.desc()).all()
    return [ApplicationResponse(**a.to_dict()) for a in applications]


@router.get("/{application_id}", response_model=ApplicationResponse)
async def get_application(
    application_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get a specific application."""
    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    # Verify access
    if current_user.role != "recruiter" and application.candidate_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    return ApplicationResponse(**application.to_dict())


@router.put("/{application_id}/status")
async def update_application_status(
    application_id: str,
    status: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the status of an application (recruiter only)."""
    if current_user.role != "recruiter":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only recruiters can update status")

    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    valid_statuses = {"submitted", "reviewing", "interviewed", "rejected", "accepted"}
    if status not in valid_statuses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Must be one of: {', '.join(valid_statuses)}",
        )

    application.status = status
    db.commit()
    return {"status": "updated", "new_status": status}


@router.post("/{application_id}/score")
async def get_application_score(
    application_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Re-score an application using AI."""
    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    job = db.query(Job).filter(Job.id == application.job_id).first()
    resume = db.query(Resume).filter(Resume.id == application.resume_id).first()

    if not job or not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job or resume not found")

    import json
    parsed_data = json.loads(resume.parsed_data) if isinstance(resume.parsed_data, str) and resume.parsed_data else None
    resume_text = parsed_data.get("full_text", "") if parsed_data else ""

    if not resume_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume has no parsed text")

    try:
        score = await score_candidate(resume_text, job.description)
        application.match_score = json.dumps(score)
        db.commit()
        return ScoreResponse(**score)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scoring failed: {e}",
        )


@router.post("/rank")
async def rank_candidates(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rank all candidates for a job (recruiter only)."""
    if current_user.role != "recruiter":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only recruiters can rank candidates")

    job = db.query(Job).filter(Job.id == job_id, Job.user_id == current_user.id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    # Get all applications for this job
    applications = db.query(Application).filter(Application.job_id == job_id).all()

    candidates = []
    for app in applications:
        resume = db.query(Resume).filter(Resume.id == app.resume_id).first()
        if not resume:
            continue

        import json
        parsed_data = json.loads(resume.parsed_data) if isinstance(resume.parsed_data, str) and resume.parsed_data else None
        resume_text = parsed_data.get("full_text", "") if parsed_data else ""
        skills = parsed_data.get("skills", []) if parsed_data else []

        candidates.append({
            "id": app.id,
            "candidate_id": app.candidate_id,
            "resume_text": resume_text,
            "skills": skills,
            "application_id": app.id,
        })

    ranked = await rank_candidates_for_job(candidates, job.description, use_ai=True)
    return {"job_id": job_id, "ranked_candidates": ranked}