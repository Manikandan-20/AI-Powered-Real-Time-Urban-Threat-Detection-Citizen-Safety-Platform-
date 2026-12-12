"""Pydantic schemas for Smart Alerts."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: Optional[int]
    emergency_report_id: Optional[int]
    camera_id: Optional[int]
    alert_type: str
    severity: str
    message: str
    timestamp: datetime
    is_read: bool
    created_at: datetime


class AlertUnreadCountResponse(BaseModel):
    unread_count: int
