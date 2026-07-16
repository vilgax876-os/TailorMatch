"""Job model for storing job descriptions and requirements."""

import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Text

from app.database import Base


class Job(Base):
    """Job posting model."""

    __tablename__ = "jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)  # recruiter who posted
    title = Column(String(255), nullable=False)
    company = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)
    description = Column(Text, nullable=False)  # full job description
    requirements = Column(Text, nullable=True)  # JSON: extracted requirements
    employment_type = Column(String(50), nullable=True)  # full-time, part-time, contract
    is_active = Column(Text, nullable=False, default="1")  # SQLite has no bool
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def to_dict(self) -> dict:
        import json
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "description": self.description,
            "requirements": json.loads(self.requirements) if self.requirements else None,
            "employment_type": self.employment_type,
            "is_active": bool(int(self.is_active)),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }