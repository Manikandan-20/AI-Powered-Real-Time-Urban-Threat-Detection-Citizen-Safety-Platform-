"""Smart Alert ORM model and enumerations."""

from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, DateTimeUTC, utcnow


class AlertSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class AlertType(str, Enum):
    VIOLENCE = "VIOLENCE"
    HIGH_CROWD_DENSITY = "HIGH_CROWD_DENSITY"
    FIRE = "FIRE"
    SMOKE = "SMOKE"
    CITIZEN_SOS = "CITIZEN_SOS"
    EMERGENCY_REPORT = "EMERGENCY_REPORT"


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    incident_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=True, index=True
    )
    emergency_report_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("emergency_reports.id", ondelete="CASCADE"), nullable=True, index=True
    )
    camera_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True
    )
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTimeUTC, default=utcnow, nullable=False, index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTimeUTC, default=utcnow, nullable=False)

    incident = relationship("Incident", back_populates="alerts")
    emergency_report = relationship("EmergencyReport", back_populates="alerts")
    camera = relationship("Camera", back_populates="alerts")
