"""Job routes — create, list, search, and manage job postings."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.job import Job
from app.models.user import User
from app.routes.auth import get_current_user
from app.services.ai_service import extract_keywords

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobCreate(BaseModel):
    title: str
    company: str = ""
    location: str = ""
    description: str
    employment_type: str = ""


class JobUpdate(BaseModel):
    title: str | None = None
    company: str | None = None
    location: str | None = None
    description: str | None = None
    employment_type: str | None = None
    is_active: bool | None = None


class JobResponse(BaseModel):
    id: str
    title: str
    company: str | None = None
    location: str | None = None
    description: str
    requirements: dict | None = None
    employment_type: str | None = None
    is_active: bool
    created_at: str | None = None
    updated_at: str | None = None


@router.post("/", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    job_data: JobCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new job posting."""
    job = Job(
        user_id=current_user.id,
        title=job_data.title,
        company=job_data.company,
        location=job_data.location,
        description=job_data.description,
        employment_type=job_data.employment_type,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return JobResponse(**job.to_dict())


@router.get("/", response_model=list[JobResponse])
async def list_jobs(
    active_only: bool = Query(default=True, description="Only show active jobs"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all job postings."""
    query = db.query(Job)
    if active_only:
        query = query.filter(Job.is_active == "1")
    if current_user.role == "recruiter":
        # Recruiters see their own jobs
        query = query.filter(Job.user_id == current_user.id)
    jobs = query.order_by(Job.created_at.desc()).all()
    return [JobResponse(**j.to_dict()) for j in jobs]


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Get a specific job posting."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return JobResponse(**job.to_dict())


@router.put("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: str,
    job_data: JobUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update a job posting."""
    job = db.query(Job).filter(Job.id == job_id, Job.user_id == current_user.id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    update_data = job_data.model_dump(exclude_unset=True)
    if "is_active" in update_data:
        update_data["is_active"] = "1" if update_data["is_active"] else "0"

    for key, value in update_data.items():
        setattr(job, key, value)

    db.commit()
    db.refresh(job)
    return JobResponse(**job.to_dict())


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a job posting."""
    job = db.query(Job).filter(Job.id == job_id, Job.user_id == current_user.id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    db.delete(job)
    db.commit()


@router.post("/{job_id}/extract-keywords")
async def extract_job_keywords(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Extract keywords from a job description using AI."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    try:
        keywords = await extract_keywords(job.description)
        return {"keywords": keywords}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Keyword extraction failed: {e}",
        )