"""Video processing job ORM model."""

from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import BigInteger, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, DateTimeUTC, utcnow


class VideoJobStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class VideoJob(Base):
    __tablename__ = "video_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=VideoJobStatus.PENDING.value, nullable=False, index=True
    )
    camera_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True
    )
    uploaded_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    total_frames: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_frames: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_person_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    avg_person_count: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    crowd_density_level: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    summary_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTimeUTC, default=utcnow, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTimeUTC, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTimeUTC, nullable=True)

    camera = relationship("Camera", back_populates="video_jobs")
    uploader = relationship("User", back_populates="video_jobs")
    incidents = relationship("Incident", back_populates="video_job")
