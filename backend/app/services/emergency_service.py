"""Citizen safety SOS and emergency reporting service."""

from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.alert import AlertSeverity, AlertType
from app.models.emergency_report import (
    EmergencyCategory,
    EmergencyReport,
    EmergencyReportStatus,
)
from app.models.incident import IncidentSeverity, IncidentType
from app.schemas.emergency_report import EmergencyReportCreate, SOSRequestCreate
from app.schemas.incident import IncidentCreate
from app.services.alert_service import AlertService
from app.services.incident_service import IncidentService


class EmergencyService:
    """Handles citizen SOS requests, emergency reports, and admin-dashboard alerts."""

    @staticmethod
    def _map_category_to_incident_type(category: EmergencyCategory) -> IncidentType:
        if category == EmergencyCategory.FIRE:
            return IncidentType.FIRE
        if category == EmergencyCategory.SUSPICIOUS_ACTIVITY:
            return IncidentType.SUSPICIOUS_ACTIVITY
        return IncidentType.EMERGENCY

    @staticmethod
    def _location_summary(report: EmergencyReport) -> str:
        parts = []
        if report.location_consent and report.latitude is not None and report.longitude is not None:
            parts.append(f"GPS({report.latitude:.5f}, {report.longitude:.5f})")
        if report.manual_address:
            parts.append(f"Address: {report.manual_address}")
        return "; ".join(parts) if parts else "Location not shared"

    @staticmethod
    def submit_sos(
        db: Session,
        user_id: int,
        payload: SOSRequestCreate,
    ) -> EmergencyReport:
        report = EmergencyReport(
            user_id=user_id,
            is_sos=True,
            category=payload.category.value,
            description=payload.description.strip(),
            location_consent=payload.location_consent,
            latitude=payload.latitude if payload.location_consent else None,
            longitude=payload.longitude if payload.location_consent else None,
            manual_address=payload.manual_address.strip() if payload.manual_address else None,
            status=EmergencyReportStatus.PENDING.value,
        )
        db.add(report)
        db.commit()
        db.refresh(report)

        loc_text = EmergencyService._location_summary(report)
        incident = IncidentService.create_incident(
            db,
            IncidentCreate(
                incident_type=EmergencyService._map_category_to_incident_type(payload.category),
                severity=IncidentSeverity.CRITICAL,
                description=f"[Citizen SOS] {report.category}: {report.description} ({loc_text})",
            ),
            reported_by=user_id,
        )
        report.incident_id = incident.id
        db.commit()
        db.refresh(report)

        AlertService.create_alert(
            db,
            alert_type=AlertType.CITIZEN_SOS,
            severity=AlertSeverity.CRITICAL,
            message=f"Citizen SOS ({report.category}): {report.description} | {loc_text}",
            incident_id=incident.id,
            emergency_report_id=report.id,
            bypass_cooldown=True,
        )
        return report

    @staticmethod
    def submit_report(
        db: Session,
        user_id: int,
        payload: EmergencyReportCreate,
    ) -> EmergencyReport:
        report = EmergencyReport(
            user_id=user_id,
            is_sos=False,
            category=payload.category.value,
            description=payload.description.strip(),
            location_consent=payload.location_consent,
            latitude=payload.latitude if payload.location_consent else None,
            longitude=payload.longitude if payload.location_consent else None,
            manual_address=payload.manual_address.strip() if payload.manual_address else None,
            status=EmergencyReportStatus.PENDING.value,
        )
        db.add(report)
        db.commit()
        db.refresh(report)

        severity = (
            IncidentSeverity.HIGH
            if payload.category in (EmergencyCategory.FIRE, EmergencyCategory.MEDICAL_EMERGENCY, EmergencyCategory.ACCIDENT)
            else IncidentSeverity.MEDIUM
        )
        alert_severity = (
            AlertSeverity.HIGH if severity == IncidentSeverity.HIGH else AlertSeverity.MEDIUM
        )

        loc_text = EmergencyService._location_summary(report)
        incident = IncidentService.create_incident(
            db,
            IncidentCreate(
                incident_type=EmergencyService._map_category_to_incident_type(payload.category),
                severity=severity,
                description=f"[Citizen Report] {report.category}: {report.description} ({loc_text})",
            ),
            reported_by=user_id,
        )
        report.incident_id = incident.id
        db.commit()
        db.refresh(report)

        AlertService.create_alert(
            db,
            alert_type=AlertType.EMERGENCY_REPORT,
            severity=alert_severity,
            message=f"Emergency Report ({report.category}): {report.description} | {loc_text}",
            incident_id=incident.id,
            emergency_report_id=report.id,
            bypass_cooldown=True,
        )
        return report

    @staticmethod
    def list_user_reports(
        db: Session,
        user_id: int,
        skip: int = 0,
        limit: int = 100,
    ) -> List[EmergencyReport]:
        return (
            db.query(EmergencyReport)
            .filter(EmergencyReport.user_id == user_id)
            .order_by(EmergencyReport.created_at.desc(), EmergencyReport.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    @staticmethod
    def list_all_reports(
        db: Session,
        category: Optional[str] = None,
        status_filter: Optional[str] = None,
        sos_only: bool = False,
        skip: int = 0,
        limit: int = 100,
    ) -> List[EmergencyReport]:
        query = db.query(EmergencyReport)
        if category:
            query = query.filter(EmergencyReport.category == category)
        if status_filter:
            query = query.filter(EmergencyReport.status == status_filter.upper())
        if sos_only:
            query = query.filter(EmergencyReport.is_sos.is_(True))
        return (
            query.order_by(EmergencyReport.created_at.desc(), EmergencyReport.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    @staticmethod
    def get_report(db: Session, report_id: int) -> EmergencyReport:
        report = db.query(EmergencyReport).filter(EmergencyReport.id == report_id).first()
        if report is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Emergency report {report_id} not found.",
            )
        return report

    @staticmethod
    def update_status(
        db: Session,
        report_id: int,
        new_status: EmergencyReportStatus,
    ) -> EmergencyReport:
        report = EmergencyService.get_report(db, report_id)
        report.status = new_status.value
        db.commit()
        db.refresh(report)
        return report
