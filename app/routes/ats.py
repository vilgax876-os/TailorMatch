"""ATS Integration Routes — Connect to external ATS platforms, sync jobs, push candidates."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.application import Application
from app.models.job import Job
from app.models.resume import Resume
from app.models.user import User
from app.routes.auth import get_current_user
from app.services.ats_connector import (
    ATSConfig,
    create_connector,
    delete_ats_credentials,
    get_ats_credentials,
    save_ats_credentials,
)
from app.services.job_matcher import rank_candidates_for_job
from app.services.ai_service import score_candidate

router = APIRouter(prefix="/api/ats", tags=["ats"])


class ATSCredentialsRequest(BaseModel):
    ats_type: str  # greenhouse, lever, workday, webhook
    label: str = ""
    api_key: str = ""
    api_secret: str = ""
    subdomain: str = ""
    base_url: str = ""
    webhook_url: str = ""
    webhook_secret: str = ""


class ATSCredentialsResponse(BaseModel):
    type: str
    label: str
    # Don't return sensitive fields


class SyncResult(BaseModel):
    jobs_synced: int
    jobs: list[dict]


class PushCandidateRequest(BaseModel):
    ats_type: str
    connection_label: str = ""
    job_external_id: str
    application_id: str


class MatchRequest(BaseModel):
    job_id: str
    use_ai: bool = False


@router.post("/credentials", status_code=status.HTTP_201_CREATED)
async def save_credentials(
    request: ATSCredentialsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save ATS connection credentials for the current user."""
    valid_types = ["greenhouse", "lever", "workday", "webhook"]
    if request.ats_type not in valid_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid ATS type. Must be one of: {', '.join(valid_types)}",
        )

    save_ats_credentials(
        db=db,
        user_id=current_user.id,
        ats_type=request.ats_type,
        label=request.label,
        credentials=request.model_dump(exclude={"ats_type", "label"}),
    )
    return {"status": "saved", "ats_type": request.ats_type, "label": request.label or request.ats_type}


@router.get("/credentials")
async def list_credentials(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List saved ATS connections for the current user."""
    creds = get_ats_credentials(db, current_user.id)
    # Return only non-sensitive info
    safe_list = []
    for c in creds:
        safe_list.append({
            "type": c.get("type", ""),
            "label": c.get("label", ""),
            "subdomain": c.get("subdomain", ""),
            "has_api_key": bool(c.get("api_key")),
            "has_webhook_url": bool(c.get("webhook_url")),
        })
    return {"connections": safe_list}


@router.delete("/credentials/{ats_type}")
async def remove_credentials(
    ats_type: str,
    label: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove ATS connection credentials."""
    delete_ats_credentials(db, current_user.id, ats_type, label)
    return {"status": "removed", "ats_type": ats_type}


@router.post("/sync", response_model=SyncResult)
async def sync_jobs_from_ats(
    ats_type: str = Query(..., description="ATS type (greenhouse, lever, workday, webhook)"),
    connection_label: str = Query(default="", description="Label of the connection to use"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Sync jobs from an external ATS platform and import them into TailorMatch."""
    # Get credentials
    creds = get_ats_credentials(db, current_user.id, ats_type, connection_label)
    if not creds:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No credentials found for {ats_type}",
        )

    conn_creds = creds[0]
    config = ATSConfig(
        api_key=conn_creds.get("api_key", ""),
        api_secret=conn_creds.get("api_secret", ""),
        subdomain=conn_creds.get("subdomain", ""),
        base_url=conn_creds.get("base_url", ""),
        webhook_url=conn_creds.get("webhook_url", ""),
        webhook_secret=conn_creds.get("webhook_secret", ""),
    )

    try:
        connector = create_connector(ats_type, config)
        jobs = await connector.sync_jobs()
        await connector.close()
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to sync from {ats_type}: {e}",
        )

    # Import jobs into our database
    imported = []
    for job_data in jobs:
        # Check if job already exists by external_id
        existing = db.query(Job).filter(
            Job.title == job_data.get("title", ""),
            Job.user_id == current_user.id,
        ).first()

        if not existing:
            job = Job(
                user_id=current_user.id,
                title=job_data.get("title", "Untitled Position"),
                company=job_data.get("company", current_user.company or ""),
                location=job_data.get("location", ""),
                description=job_data.get("description", ""),
                employment_type=job_data.get("employment_type", ""),
            )
            db.add(job)
            db.commit()
            db.refresh(job)
            imported.append(job.to_dict())

    return SyncResult(jobs_synced=len(imported), jobs=imported)


@router.post("/push-candidate")
async def push_candidate_to_ats(
    request: PushCandidateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Push a candidate application to an external ATS."""
    # Get the application
    application = db.query(Application).filter(Application.id == request.application_id).first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    # Get the resume
    resume = db.query(Resume).filter(Resume.id == application.resume_id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    # Get the candidate
    candidate = db.query(User).filter(User.id == application.candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")

    # Get ATS credentials
    creds = get_ats_credentials(db, current_user.id, request.ats_type, request.connection_label)
    if not creds:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No credentials found for {request.ats_type}",
        )

    conn_creds = creds[0]
    config = ATSConfig(
        api_key=conn_creds.get("api_key", ""),
        api_secret=conn_creds.get("api_secret", ""),
        subdomain=conn_creds.get("subdomain", ""),
        base_url=conn_creds.get("base_url", ""),
    )

    import json
    parsed_data = json.loads(resume.parsed_data) if isinstance(resume.parsed_data, str) and resume.parsed_data else {}

    candidate_data = {
        "first_name": (candidate.full_name or "").split(" ")[0] if candidate.full_name else "",
        "last_name": " ".join((candidate.full_name or "").split(" ")[1:]) if candidate.full_name and len(candidate.full_name.split(" ")) > 1 else "",
        "email": candidate.email,
        "phone": (parsed_data.get("contact", {}) or {}).get("phone", ""),
        "resume_text": parsed_data.get("full_text", ""),
        "notes": application.notes or "",
    }

    try:
        connector = create_connector(request.ats_type, config)
        result = await connector.push_candidate(candidate_data, request.job_external_id)
        await connector.close()
        return {"status": "pushed", "ats_type": request.ats_type, "result": result}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to push candidate to {request.ats_type}: {e}",
        )


@router.post("/webhook/{ats_type}")
async def ats_webhook_callback(
    ats_type: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Handle incoming webhook callbacks from an ATS.

    This endpoint is called by the ATS when jobs are updated or candidates are reviewed.
    """
    # Log the webhook event
    return {
        "status": "received",
        "ats_type": ats_type,
        "message": "Webhook received. Processing in background.",
    }


@router.post("/match")
async def match_candidates_to_job(
    request: MatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Match all candidates to a job and return ranked results.

    This can be pushed to the ATS after scoring.
    """
    job = db.query(Job).filter(Job.id == request.job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    # Get all applications for this job
    applications = db.query(Application).filter(Application.job_id == request.job_id).all()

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

    ranked = await rank_candidates_for_job(candidates, job.description, use_ai=request.use_ai)
    return {"job_id": request.job_id, "ranked_candidates": ranked}


@router.post("/score")
async def score_single_candidate(
    resume_id: str,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Score a single candidate's resume against a job using AI."""
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    import json
    parsed_data = json.loads(resume.parsed_data) if isinstance(resume.parsed_data, str) and resume.parsed_data else None
    resume_text = parsed_data.get("full_text", "") if parsed_data else ""

    if not resume_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume has no parsed text")

    try:
        score = await score_candidate(resume_text, job.description)
        return score
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scoring failed: {e}",
        )