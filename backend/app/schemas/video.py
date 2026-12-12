"""Pydantic schemas for Video upload and processing jobs."""

from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict


class VideoJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    original_filename: str
    file_path: str
    file_size_bytes: int
    status: str
    camera_id: Optional[int]
    uploaded_by: Optional[int]
    total_frames: int
    processed_frames: int
    fps: float
    duration_seconds: float
    max_person_count: int
    avg_person_count: float
    crowd_density_level: Optional[str]
    summary_json: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]


class VideoUploadResponse(BaseModel):
    message: str
    job: VideoJobResponse
    processing_mode: str


class VideoJobDetailResponse(VideoJobResponse):
    parsed_summary: Optional[Dict[str, Any]] = None
