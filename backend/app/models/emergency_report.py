"""Citizen Emergency Report and SOS ORM model."""

from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import Boolean, Double, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, DateTimeUTC, utcnow


class EmergencyCategory(str, Enum):
    PERSONAL_SAFETY = "Personal safety"
    ACCIDENT = "Accident"
    FIRE = "Fire"
    MEDICAL_EMERGENCY = "Medical emergency"
    SUSPICIOUS_ACTIVITY = "Suspicious activity"
    OTHER = "Other"


class EmergencyReportStatus(str, Enum):
    PENDING = "PENDING"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class EmergencyReport(Base):
    __tablename__ = "emergency_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_sos: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Double, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Double, nullable=True)
    manual_address: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default=EmergencyReportStatus.PENDING.value, nullable=False, index=True
    )
    incident_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTimeUTC, default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTimeUTC, default=utcnow, onupdate=utcnow, nullable=False
    )

    user = relationship("User", back_populates="emergency_reports")
    incident = relationship("Incident", back_populates="emergency_reports")
    alerts = relationship("Alert", back_populates="emergency_report", cascade="all, delete-orphan")
