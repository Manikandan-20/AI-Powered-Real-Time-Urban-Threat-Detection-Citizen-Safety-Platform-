"""Pydantic schemas for Camera management."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

from app.models.camera import CameraSourceType, CameraStatus


class CameraCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    location: str = Field(..., min_length=2, max_length=255)
    stream_url: Optional[str] = Field(None, max_length=512)
    source_type: CameraSourceType = CameraSourceType.UPLOAD
    status: CameraStatus = CameraStatus.ACTIVE
    is_active: bool = True


class CameraUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    location: Optional[str] = Field(None, min_length=2, max_length=255)
    stream_url: Optional[str] = Field(None, max_length=512)
    source_type: Optional[CameraSourceType] = None
    status: Optional[CameraStatus] = None
    is_active: Optional[bool] = None


class CameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    location: str
    stream_url: Optional[str]
    source_type: str
    status: str
    is_active: bool
    created_by: Optional[int]
    created_at: datetime
    updated_at: datetime
