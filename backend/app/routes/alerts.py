"""Smart Alert management routes (/api/alerts)."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.alert import AlertSeverity, AlertType
from app.models.user import User
from app.schemas.alert import AlertResponse, AlertUnreadCountResponse
from app.services.alert_service import AlertService
from app.utils.dependencies import require_operator_or_admin

router = APIRouter(prefix="/alerts", tags=["Smart Alerts"])


@router.get(
    "/",
    response_model=List[AlertResponse],
    summary="List alerts with optional read/severity/type filters",
)
def list_alerts(
    unread_only: bool = Query(False),
    severity: Optional[AlertSeverity] = Query(None),
    alert_type: Optional[AlertType] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AlertService.list_alerts(
        db=db,
        unread_only=unread_only,
        severity=severity.value if severity else None,
        alert_type=alert_type.value if alert_type else None,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/unread-count",
    response_model=AlertUnreadCountResponse,
    summary="Get unread alert count",
)
def get_unread_count(
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AlertUnreadCountResponse(unread_count=AlertService.get_unread_count(db))


@router.patch(
    "/read-all",
    summary="Mark all unread alerts as read",
)
def mark_all_alerts_read(
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    updated_count = AlertService.mark_all_read(db)
    return {"marked_read": updated_count}


@router.patch(
    "/{alert_id}/read",
    response_model=AlertResponse,
    summary="Mark a specific alert as read",
)
def mark_alert_read(
    alert_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AlertService.mark_as_read(db, alert_id)
