"""Smart Alert service with cooldown deduplication and WebSocket broadcasting."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models.alert import Alert, AlertSeverity, AlertType
from app.schemas.alert import AlertResponse
from app.websocket.manager import ws_manager


class AlertService:
    """Creates, deduplicates, queries, and broadcasts threat & safety alerts."""

    @staticmethod
    def _cooldown_for_type(alert_type: AlertType) -> int:
        if alert_type == AlertType.HIGH_CROWD_DENSITY:
            return settings.CROWD_ALERT_COOLDOWN_SECONDS
        if alert_type in (AlertType.CITIZEN_SOS, AlertType.EMERGENCY_REPORT):
            # Citizen emergencies should always notify admins immediately unless exact duplicate
            return 0
        return settings.ALERT_COOLDOWN_SECONDS

    @staticmethod
    def create_alert(
        db: Session,
        alert_type: AlertType,
        severity: AlertSeverity,
        message: str,
        incident_id: Optional[int] = None,
        emergency_report_id: Optional[int] = None,
        camera_id: Optional[int] = None,
        bypass_cooldown: bool = False,
        broadcast: bool = True,
    ) -> Optional[Alert]:
        """Create an alert unless an identical type/camera alert occurred within cooldown."""
        cooldown_sec = 0 if bypass_cooldown else AlertService._cooldown_for_type(alert_type)
        now = datetime.now(timezone.utc)

        if cooldown_sec > 0:
            cutoff = now - timedelta(seconds=cooldown_sec)
            recent_query = db.query(Alert).filter(
                Alert.alert_type == alert_type.value,
                Alert.timestamp >= cutoff,
            )
            if camera_id is not None:
                recent_query = recent_query.filter(Alert.camera_id == camera_id)
            else:
                recent_query = recent_query.filter(Alert.camera_id.is_(None))

            if recent_query.first() is not None:
                return None

        alert = Alert(
            incident_id=incident_id,
            emergency_report_id=emergency_report_id,
            camera_id=camera_id,
            alert_type=alert_type.value,
            severity=severity.value,
            message=message,
            timestamp=now,
            is_read=False,
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)

        if broadcast:
            payload = {
                "event": "new_alert",
                "data": AlertResponse.model_validate(alert).model_dump(mode="json"),
            }
            ws_manager.broadcast_from_sync(payload)

        return alert

    @staticmethod
    def list_alerts(
        db: Session,
        unread_only: bool = False,
        severity: Optional[str] = None,
        alert_type: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Alert]:
        query = db.query(Alert)
        if unread_only:
            query = query.filter(Alert.is_read.is_(False))
        if severity:
            query = query.filter(Alert.severity == severity.upper())
        if alert_type:
            query = query.filter(Alert.alert_type == alert_type.upper())

        return (
            query.order_by(Alert.timestamp.desc(), Alert.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    @staticmethod
    def get_unread_count(db: Session) -> int:
        return db.query(Alert).filter(Alert.is_read.is_(False)).count()

    @staticmethod
    def mark_as_read(db: Session, alert_id: int) -> Alert:
        alert = db.query(Alert).filter(Alert.id == alert_id).first()
        if alert is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Alert {alert_id} not found.",
            )
        alert.is_read = True
        db.commit()
        db.refresh(alert)
        return alert

    @staticmethod
    def mark_all_read(db: Session) -> int:
        updated = (
            db.query(Alert)
            .filter(Alert.is_read.is_(False))
            .update({"is_read": True}, synchronize_session=False)
        )
        db.commit()
        return int(updated)
