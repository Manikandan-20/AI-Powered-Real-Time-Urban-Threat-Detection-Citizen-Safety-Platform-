"""User ORM model and role enumeration."""

from datetime import datetime
from enum import Enum
from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, DateTimeUTC, utcnow


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    OPERATOR = "OPERATOR"
    CITIZEN = "CITIZEN"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default=UserRole.CITIZEN.value, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTimeUTC, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTimeUTC, default=utcnow, onupdate=utcnow, nullable=False
    )

    cameras = relationship("Camera", back_populates="creator")
    video_jobs = relationship("VideoJob", back_populates="uploader")
    reported_incidents = relationship("Incident", back_populates="reporter")
    emergency_reports = relationship("EmergencyReport", back_populates="user")
