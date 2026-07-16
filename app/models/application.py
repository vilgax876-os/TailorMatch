"""Application model for tracking job applications and candidate scoring."""

import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Text

from app.database import Base


class Application(Base):
    """Job application model — connects a candidate's resume to a job."""

    __tablename__ = "applications"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id = Column(String(36), ForeignKey("jobs.id"), nullable=False, index=True)
    resume_id = Column(String(36), ForeignKey("resumes.id"), nullable=False, index=True)
    candidate_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    # AI-generated data
    tailored_resume_path = Column(String(500), nullable=True)  # path to tailored resume file
    match_score = Column(Text, nullable=True)  # JSON: overall score + breakdown
    cover_letter_path = Column(String(500), nullable=True)

    # Status tracking
    status = Column(String(50), nullable=False, default="submitted")  # submitted, reviewing, interviewed, rejected, accepted
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def to_dict(self) -> dict:
        import json
        return {
            "id": self.id,
            "job_id": self.job_id,
            "resume_id": self.resume_id,
            "candidate_id": self.candidate_id,
            "tailored_resume_path": self.tailored_resume_path,
            "match_score": json.loads(self.match_score) if self.match_score else None,
            "cover_letter_path": self.cover_letter_path,
            "status": self.status,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }