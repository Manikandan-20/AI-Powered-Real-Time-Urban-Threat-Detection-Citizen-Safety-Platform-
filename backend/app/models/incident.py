"""Incident ORM model and incident enumerations."""

from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, DateTimeUTC, utcnow


class IncidentType(str, Enum):
    PERSON_DETECTED = "PERSON_DETECTED"
    VIOLENCE = "VIOLENCE"
    HIGH_CROWD_DENSITY = "HIGH_CROWD_DENSITY"
    FIRE = "FIRE"
    SMOKE = "SMOKE"
    EMERGENCY = "EMERGENCY"
    SUSPICIOUS_ACTIVITY = "SUSPICIOUS_ACTIVITY"
    OTHER = "OTHER"


class IncidentSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class IncidentStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    incident_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    camera_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True
    )
    video_job_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("video_jobs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTimeUTC, default=utcnow, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    bounding_box: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default=IncidentStatus.OPEN.value, nullable=False, index=True
    )
    reported_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTimeUTC, default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTimeUTC, default=utcnow, onupdate=utcnow, nullable=False
    )

    camera = relationship("Camera", back_populates="incidents")
    video_job = relationship("VideoJob", back_populates="incidents")
    reporter = relationship("User", back_populates="reported_incidents")
    alerts = relationship("Alert", back_populates="incident", cascade="all, delete-orphan")
    emergency_reports = relationship("EmergencyReport", back_populates="incident")
