"""Export all SQLAlchemy ORM models so metadata registration is automatic."""

from app.models.alert import Alert, AlertSeverity, AlertType
from app.models.camera import Camera, CameraSourceType, CameraStatus
from app.models.emergency_report import (
    EmergencyCategory,
    EmergencyReport,
    EmergencyReportStatus,
)
from app.models.incident import (
    Incident,
    IncidentSeverity,
    IncidentStatus,
    IncidentType,
)
from app.models.user import User, UserRole
from app.models.video_job import VideoJob, VideoJobStatus

__all__ = [
    "Alert",
    "AlertSeverity",
    "AlertType",
    "Camera",
    "CameraSourceType",
    "CameraStatus",
    "EmergencyCategory",
    "EmergencyReport",
    "EmergencyReportStatus",
    "Incident",
    "IncidentSeverity",
    "IncidentStatus",
    "IncidentType",
    "User",
    "UserRole",
    "VideoJob",
    "VideoJobStatus",
]
