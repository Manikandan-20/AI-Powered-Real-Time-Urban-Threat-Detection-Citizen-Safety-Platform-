"""Incident management routes (/api/incidents)."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.incident import IncidentSeverity, IncidentStatus, IncidentType
from app.models.user import User
from app.schemas.incident import (
    IncidentCreate,
    IncidentResponse,
    IncidentStatusUpdate,
    IncidentUpdate,
)
from app.services.incident_service import IncidentService
from app.utils.dependencies import require_admin, require_operator_or_admin

router = APIRouter(prefix="/incidents", tags=["Incidents"])


@router.post(
    "/",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new incident record",
)
def create_incident(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_operator_or_admin),
):
    return IncidentService.create_incident(db, payload, reported_by=current_user.id)


@router.get(
    "/",
    response_model=List[IncidentResponse],
    summary="List incidents with optional filters",
)
def list_incidents(
    incident_type: Optional[IncidentType] = Query(None),
    severity: Optional[IncidentSeverity] = Query(None),
    status_filter: Optional[IncidentStatus] = Query(None, alias="status"),
    camera_id: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return IncidentService.list_incidents(
        db=db,
        incident_type=incident_type.value if incident_type else None,
        severity=severity.value if severity else None,
        status_filter=status_filter.value if status_filter else None,
        camera_id=camera_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
    summary="Get an incident by ID",
)
def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return IncidentService.get_incident(db, incident_id)


@router.patch(
    "/{incident_id}",
    response_model=IncidentResponse,
    summary="Update incident details or status",
)
def update_incident(
    incident_id: int,
    payload: IncidentUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return IncidentService.update_incident(db, incident_id, payload)


@router.patch(
    "/{incident_id}/status",
    response_model=IncidentResponse,
    summary="Update incident workflow status",
)
def update_incident_status(
    incident_id: int,
    payload: IncidentStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return IncidentService.update_status(db, incident_id, payload.status)


@router.delete(
    "/{incident_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an incident (Admin only)",
)
def delete_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    IncidentService.delete_incident(db, incident_id)
