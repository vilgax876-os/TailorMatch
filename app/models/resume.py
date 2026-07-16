"""Resume model for storing parsed and tailored resumes."""

import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Text

from app.database import Base


class Resume(Base):
    """Resume document model."""

    __tablename__ = "resumes"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(255), nullable=True)  # e.g. "Software Engineer Resume"
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)  # path to stored file
    file_type = Column(String(10), nullable=False)  # pdf, docx, txt

    # Parsed data (stored as JSON)
    parsed_data = Column(Text, nullable=True)  # JSON: skills, experience, education, contact

    # Status
    status = Column(String(50), nullable=False, default="uploaded")  # uploaded, parsing, parsed, failed
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def to_dict(self) -> dict:
        import json
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "original_filename": self.original_filename,
            "file_type": self.file_type,
            "parsed_data": json.loads(self.parsed_data) if self.parsed_data else None,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }