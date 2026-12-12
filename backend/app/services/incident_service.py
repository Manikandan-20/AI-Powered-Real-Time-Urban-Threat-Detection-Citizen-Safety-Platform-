"""Incident management service."""

from datetime import datetime, timezone
from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.incident import Incident, IncidentStatus
from app.schemas.incident import IncidentCreate, IncidentUpdate


class IncidentService:
    """CRUD and filtering operations for detected or reported incidents."""

    @staticmethod
    def create_incident(
        db: Session,
        data: IncidentCreate,
        reported_by: Optional[int] = None,
    ) -> Incident:
        incident = Incident(
            incident_type=data.incident_type.value,
            severity=data.severity.value,
            confidence_score=data.confidence_score,
            camera_id=data.camera_id,
            video_job_id=data.video_job_id,
            timestamp=data.timestamp or datetime.now(timezone.utc),
            description=data.description,
            evidence_path=data.evidence_path,
            bounding_box=data.bounding_box,
            status=IncidentStatus.OPEN.value,
            reported_by=reported_by,
        )
        db.add(incident)
        db.commit()
        db.refresh(incident)
        return incident

    @staticmethod
    def list_incidents(
        db: Session,
        incident_type: Optional[str] = None,
        severity: Optional[str] = None,
        status_filter: Optional[str] = None,
        camera_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Incident]:
        query = db.query(Incident)
        if incident_type:
            query = query.filter(Incident.incident_type == incident_type.upper())
        if severity:
            query = query.filter(Incident.severity == severity.upper())
        if status_filter:
            query = query.filter(Incident.status == status_filter.upper())
        if camera_id is not None:
            query = query.filter(Incident.camera_id == camera_id)

        return (
            query.order_by(Incident.timestamp.desc(), Incident.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    @staticmethod
    def get_incident(db: Session, incident_id: int) -> Incident:
        incident = db.query(Incident).filter(Incident.id == incident_id).first()
        if incident is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Incident {incident_id} not found.",
            )
        return incident

    @staticmethod
    def update_incident(db: Session, incident_id: int, data: IncidentUpdate) -> Incident:
        incident = IncidentService.get_incident(db, incident_id)
        if data.severity is not None:
            incident.severity = data.severity.value
        if data.status is not None:
            incident.status = data.status.value
        if data.description is not None:
            incident.description = data.description
        db.commit()
        db.refresh(incident)
        return incident

    @staticmethod
    def update_status(db: Session, incident_id: int, new_status: IncidentStatus) -> Incident:
        incident = IncidentService.get_incident(db, incident_id)
        incident.status = new_status.value
        db.commit()
        db.refresh(incident)
        return incident

    @staticmethod
    def delete_incident(db: Session, incident_id: int) -> None:
        incident = IncidentService.get_incident(db, incident_id)
        db.delete(incident)
        db.commit()
