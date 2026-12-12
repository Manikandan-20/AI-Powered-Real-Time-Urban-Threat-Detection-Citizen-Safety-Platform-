"""Pydantic schemas for Citizen Safety SOS and Emergency Reports."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.emergency_report import EmergencyCategory, EmergencyReportStatus


PROTOTYPE_DISPATCH_NOTICE = (
    "Academic prototype notice: Reports and SOS requests are sent only to the "
    "application's administrator dashboard and do not directly contact police, "
    "fire, or ambulance services."
)


class _LocationMixin(BaseModel):
    location_consent: bool = False
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)
    manual_address: Optional[str] = Field(None, max_length=512)

    @model_validator(mode="after")
    def validate_location_privacy(self):
        if not self.location_consent:
            # Enforce consent: strip or reject coordinates when consent is false
            if self.latitude is not None or self.longitude is not None:
                raise ValueError(
                    "GPS coordinates cannot be submitted when location_consent is False."
                )
        else:
            if (self.latitude is None) != (self.longitude is None):
                raise ValueError("Both latitude and longitude must be provided together.")
        return self


class SOSRequestCreate(_LocationMixin):
    category: EmergencyCategory = EmergencyCategory.PERSONAL_SAFETY
    description: str = Field(
        default="Immediate citizen SOS assistance requested.",
        min_length=3,
        max_length=2000,
    )


class EmergencyReportCreate(_LocationMixin):
    category: EmergencyCategory
    description: str = Field(..., min_length=5, max_length=2000)

    @model_validator(mode="after")
    def require_some_location_context(self):
        has_coords = self.location_consent and self.latitude is not None and self.longitude is not None
        has_manual = bool(self.manual_address and self.manual_address.strip())
        if not has_coords and not has_manual:
            raise ValueError(
                "Provide either consented GPS coordinates or a manual_address."
            )
        return self


class EmergencyReportStatusUpdate(BaseModel):
    status: EmergencyReportStatus


class EmergencyReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    is_sos: bool
    category: str
    description: str
    location_consent: bool
    latitude: Optional[float]
    longitude: Optional[float]
    manual_address: Optional[str]
    status: str
    incident_id: Optional[int]
    created_at: datetime
    updated_at: datetime
    prototype_notice: str = PROTOTYPE_DISPATCH_NOTICE
