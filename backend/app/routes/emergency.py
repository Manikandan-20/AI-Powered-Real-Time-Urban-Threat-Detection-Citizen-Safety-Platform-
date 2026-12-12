"""Citizen Safety & Emergency Reporting routes (/api/emergency)."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.emergency_report import EmergencyCategory, EmergencyReportStatus
from app.models.user import User, UserRole
from app.schemas.emergency_report import (
    EmergencyReportCreate,
    EmergencyReportResponse,
    EmergencyReportStatusUpdate,
    SOSRequestCreate,
)
from app.services.emergency_service import EmergencyService
from app.utils.dependencies import get_current_user, require_operator_or_admin

router = APIRouter(prefix="/emergency", tags=["Citizen Emergency & SOS"])


@router.post(
    "/sos",
    response_model=EmergencyReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a citizen SOS request (routes to admin dashboard only)",
)
def submit_sos(
    payload: SOSRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return EmergencyService.submit_sos(db, user_id=current_user.id, payload=payload)


@router.post(
    "/report",
    response_model=EmergencyReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a citizen emergency report",
)
def submit_emergency_report(
    payload: EmergencyReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return EmergencyService.submit_report(db, user_id=current_user.id, payload=payload)


@router.get(
    "/my-reports",
    response_model=List[EmergencyReportResponse],
    summary="View reports submitted by the current user",
)
def get_my_reports(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return EmergencyService.list_user_reports(db, user_id=current_user.id, skip=skip, limit=limit)


@router.get(
    "/reports",
    response_model=List[EmergencyReportResponse],
    summary="List all citizen emergency & SOS reports (Admin/Operator)",
)
def list_all_reports(
    category: Optional[EmergencyCategory] = Query(None),
    status_filter: Optional[EmergencyReportStatus] = Query(None, alias="status"),
    sos_only: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return EmergencyService.list_all_reports(
        db=db,
        category=category.value if category else None,
        status_filter=status_filter.value if status_filter else None,
        sos_only=sos_only,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/reports/{report_id}",
    response_model=EmergencyReportResponse,
    summary="Get an emergency report by ID (owner or Admin/Operator)",
)
def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    report = EmergencyService.get_report(db, report_id)
    if report.user_id != current_user.id and current_user.role not in (
        UserRole.ADMIN.value,
        UserRole.OPERATOR.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view this emergency report.",
        )
    return report


@router.patch(
    "/reports/{report_id}/status",
    response_model=EmergencyReportResponse,
    summary="Update emergency report status (Admin/Operator)",
)
def update_report_status(
    report_id: int,
    payload: EmergencyReportStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return EmergencyService.update_status(db, report_id, payload.status)
