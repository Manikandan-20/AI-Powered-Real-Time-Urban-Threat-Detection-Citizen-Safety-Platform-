"""Analytics and Reporting routes (/api/analytics)."""

from typing import List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.analytics import (
    AlertStatistics,
    AnalyticsSummaryResponse,
    CrowdStatistics,
    DashboardAnalyticsResponse,
    EmergencyStatistics,
    LabelCount,
    TimeBucketCount,
)
from app.services.analytics_service import AnalyticsService
from app.utils.dependencies import require_operator_or_admin

router = APIRouter(prefix="/analytics", tags=["Analytics & Reports"])


@router.get(
    "/dashboard",
    response_model=DashboardAnalyticsResponse,
    summary="Get full dashboard analytics payload",
)
def get_dashboard_analytics(
    days: int = Query(14, ge=1, le=90),
    weeks: int = Query(8, ge=1, le=52),
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.get_dashboard(db, days=days, weeks=weeks)


@router.get(
    "/summary",
    response_model=AnalyticsSummaryResponse,
    summary="Get high-level KPI summary counts",
)
def get_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.get_summary(db)


@router.get(
    "/incidents-by-category",
    response_model=List[LabelCount],
    summary="Get incident counts grouped by category",
)
def get_incidents_by_category(
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.incidents_by_category(db)


@router.get(
    "/incidents-by-severity",
    response_model=List[LabelCount],
    summary="Get incident counts grouped by severity",
)
def get_incidents_by_severity(
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.incidents_by_severity(db)


@router.get(
    "/daily-incidents",
    response_model=List[TimeBucketCount],
    summary="Get daily incident time-series counts",
)
def get_daily_incidents(
    days: int = Query(14, ge=1, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.daily_incident_counts(db, days=days)


@router.get(
    "/weekly-incidents",
    response_model=List[TimeBucketCount],
    summary="Get weekly incident time-series counts",
)
def get_weekly_incidents(
    weeks: int = Query(8, ge=1, le=52),
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.weekly_incident_counts(db, weeks=weeks)


@router.get(
    "/crowd-density",
    response_model=CrowdStatistics,
    summary="Get crowd density statistics across processed videos",
)
def get_crowd_stats(
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.crowd_statistics(db)


@router.get(
    "/emergency-reports",
    response_model=EmergencyStatistics,
    summary="Get citizen emergency and SOS report statistics",
)
def get_emergency_stats(
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.emergency_statistics(db)


@router.get(
    "/alerts",
    response_model=AlertStatistics,
    summary="Get alert statistics",
)
def get_alert_stats(
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return AnalyticsService.alert_statistics(db)
