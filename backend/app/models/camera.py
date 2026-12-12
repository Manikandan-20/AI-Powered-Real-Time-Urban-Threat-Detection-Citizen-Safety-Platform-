"""Camera ORM model for CCTV upload sources and future RTSP streams."""

from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, DateTimeUTC, utcnow


class CameraStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    MAINTENANCE = "MAINTENANCE"


class CameraSourceType(str, Enum):
    UPLOAD = "UPLOAD"
    RTSP = "RTSP"


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(255), nullable=False)
    stream_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(32), default=CameraSourceType.UPLOAD.value, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default=CameraStatus.ACTIVE.value, nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTimeUTC, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTimeUTC, default=utcnow, onupdate=utcnow, nullable=False
    )

    creator = relationship("User", back_populates="cameras")
    video_jobs = relationship("VideoJob", back_populates="camera")
    incidents = relationship("Incident", back_populates="camera")
    alerts = relationship("Alert", back_populates="camera")
