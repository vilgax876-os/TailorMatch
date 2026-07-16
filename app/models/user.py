"""User model for authentication, subscription management, and Stripe integration."""

import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, String, Text

from app.database import Base


class User(Base):
    """User account model with Stripe subscription support."""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    company = Column(String(255), nullable=True)
    role = Column(String(50), nullable=False, default="job_seeker")  # job_seeker, recruiter, admin
    subscription_tier = Column(String(50), nullable=False, default="free")  # free, professional, enterprise
    subscription_status = Column(String(50), nullable=True, default=None)  # active, canceling, canceled, past_due
    stripe_customer_id = Column(String(255), nullable=True, unique=True)
    stripe_subscription_id = Column(String(255), nullable=True, unique=True)
    credits_remaining = Column(Text, nullable=True)  # JSON blob for flexible credit/usage tracking
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "full_name": self.full_name,
            "company": self.company,
            "role": self.role,
            "subscription_tier": self.subscription_tier,
            "subscription_status": self.subscription_status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }