"""Pydantic schemas for Incidents."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

from app.models.incident import IncidentSeverity, IncidentStatus, IncidentType


class IncidentCreate(BaseModel):
    incident_type: IncidentType
    severity: IncidentSeverity = IncidentSeverity.MEDIUM
    confidence_score: Optional[float] = Field(None, ge=0.0, le=1.0)
    camera_id: Optional[int] = None
    video_job_id: Optional[int] = None
    timestamp: Optional[datetime] = None
    description: str = Field(..., min_length=3, max_length=2000)
    evidence_path: Optional[str] = Field(None, max_length=512)
    bounding_box: Optional[str] = Field(None, max_length=128)


class IncidentUpdate(BaseModel):
    severity: Optional[IncidentSeverity] = None
    status: Optional[IncidentStatus] = None
    description: Optional[str] = Field(None, min_length=3, max_length=2000)


class IncidentStatusUpdate(BaseModel):
    status: IncidentStatus


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_type: str
    severity: str
    confidence_score: Optional[float]
    camera_id: Optional[int]
    video_job_id: Optional[int]
    timestamp: datetime
    description: str
    evidence_path: Optional[str]
    bounding_box: Optional[str] = None
    status: str
    reported_by: Optional[int]
    created_at: datetime
    updated_at: datetime
