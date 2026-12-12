"""Export Pydantic schema classes."""

from app.schemas.alert import AlertResponse, AlertUnreadCountResponse
from app.schemas.analytics import (
    AlertStatistics,
    AnalyticsSummaryResponse,
    CrowdStatistics,
    DashboardAnalyticsResponse,
    EmergencyStatistics,
    LabelCount,
    TimeBucketCount,
)
from app.schemas.camera import CameraCreate, CameraResponse, CameraUpdate
from app.schemas.emergency_report import (
    PROTOTYPE_DISPATCH_NOTICE,
    EmergencyReportCreate,
    EmergencyReportResponse,
    EmergencyReportStatusUpdate,
    SOSRequestCreate,
)
from app.schemas.incident import (
    IncidentCreate,
    IncidentResponse,
    IncidentStatusUpdate,
    IncidentUpdate,
)
from app.schemas.user import (
    TokenResponse,
    UserCreateByAdmin,
    UserLogin,
    UserResponse,
    UserRegister,
    UserUpdate,
)
from app.schemas.video import VideoJobDetailResponse, VideoJobResponse, VideoUploadResponse

__all__ = [
    "AlertResponse",
    "AlertStatistics",
    "AlertUnreadCountResponse",
    "AnalyticsSummaryResponse",
    "CameraCreate",
    "CameraResponse",
    "CameraUpdate",
    "CrowdStatistics",
    "DashboardAnalyticsResponse",
    "EmergencyReportCreate",
    "EmergencyReportResponse",
    "EmergencyReportStatusUpdate",
    "EmergencyStatistics",
    "IncidentCreate",
    "IncidentResponse",
    "IncidentStatusUpdate",
    "IncidentUpdate",
    "LabelCount",
    "PROTOTYPE_DISPATCH_NOTICE",
    "SOSRequestCreate",
    "TimeBucketCount",
    "TokenResponse",
    "UserCreateByAdmin",
    "UserLogin",
    "UserRegister",
    "UserResponse",
    "UserUpdate",
    "VideoJobDetailResponse",
    "VideoJobResponse",
    "VideoUploadResponse",
]
