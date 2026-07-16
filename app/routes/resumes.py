"""Resume routes — upload, parse, tailor, list."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.resume import Resume
from app.routes.auth import get_current_user
from app.models.user import User
from app.services.resume_parser import parse_resume_basic, save_uploaded_file
from app.services.ai_service import tailor_resume, extract_keywords

router = APIRouter(prefix="/api/resumes", tags=["resumes"])


class ResumeResponse(BaseModel):
    id: str
    title: str | None = None
    original_filename: str
    file_type: str
    parsed_data: dict | None = None
    status: str
    created_at: str | None = None


class TailorRequest(BaseModel):
    resume_id: str
    job_description: str
    tone: str = "professional"
    keywords: list[str] = []


class TailorResponse(BaseModel):
    tailored_resume: str
    changes_summary: str
    ats_score: float | None = None
    matched_keywords: list[str] = []
    missing_keywords: list[str] = []


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload a resume file (PDF, DOCX, or TXT)."""
    # Validate file type
    allowed_types = {"pdf", "docx", "txt"}
    file_ext = file.filename.split(".")[-1].lower() if file.filename else ""
    if file_ext not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type: {file_ext}. Allowed: {', '.join(allowed_types)}",
        )

    # Read file content
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:  # 10MB
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File too large. Maximum size is 10MB.",
        )

    # Save file
    file_path = save_uploaded_file(content, file.filename, current_user.id)

    # Create resume record
    resume = Resume(
        user_id=current_user.id,
        title=title or None,
        original_filename=file.filename,
        file_path=file_path,
        file_type=file_ext,
        status="uploaded",
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)

    # Attempt basic parsing in background
    try:
        parsed = await parse_resume_basic(file_path, file_ext)
        resume.parsed_data = str(parsed) if isinstance(parsed, dict) else parsed
        resume.status = "parsed"
        db.commit()
    except Exception:
        resume.status = "uploaded"  # parsing failed, but file is saved
        db.commit()

    return ResumeResponse(**resume.to_dict())


@router.get("/", response_model=list[ResumeResponse])
async def list_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all resumes for the current user."""
    resumes = db.query(Resume).filter(Resume.user_id == current_user.id).order_by(Resume.created_at.desc()).all()
    return [ResumeResponse(**r.to_dict()) for r in resumes]


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get a specific resume by ID."""
    resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    return ResumeResponse(**resume.to_dict())


@router.post("/tailor", response_model=TailorResponse)
async def tailor_resume_endpoint(
    request: TailorRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Tailor a resume to a job description using AI."""
    # Get resume
    resume = db.query(Resume).filter(Resume.id == request.resume_id, Resume.user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    # Get resume text
    import json
    parsed_data = json.loads(resume.parsed_data) if isinstance(resume.parsed_data, str) else resume.parsed_data
    resume_text = parsed_data.get("full_text", "") if parsed_data else ""

    if not resume_text:
        # Re-extract text from file
        from app.services.resume_parser import extract_text
        try:
            resume_text = await extract_text(resume.file_path, resume.file_type)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to read resume: {e}",
            )

    # Perform AI tailoring
    try:
        result = await tailor_resume(
            resume_text=resume_text,
            job_description=request.job_description,
            tone=request.tone,
            keywords=request.keywords,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"AI tailoring failed: {e}",
        )

    return TailorResponse(**result)


@router.post("/{resume_id}/parse")
async def reparse_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Re-parse a resume to extract structured data."""
    resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    import json
    try:
        parsed = await parse_resume_basic(resume.file_path, resume.file_type)
        resume.parsed_data = json.dumps(parsed)
        resume.status = "parsed"
        db.commit()
        return {"status": "parsed", "data": parsed}
    except Exception as e:
        resume.status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Parsing failed: {e}",
        )