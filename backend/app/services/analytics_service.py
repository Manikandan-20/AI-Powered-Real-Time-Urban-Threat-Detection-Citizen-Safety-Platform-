"""Analytics and reporting aggregation service."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Dict, List
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.alert import Alert
from app.models.camera import Camera
from app.models.emergency_report import EmergencyReport
from app.models.incident import Incident, IncidentStatus
from app.models.video_job import VideoJob, VideoJobStatus
from app.schemas.analytics import (
    AlertStatistics,
    AnalyticsSummaryResponse,
    CrowdStatistics,
    DashboardAnalyticsResponse,
    EmergencyStatistics,
    LabelCount,
    TimeBucketCount,
)


class AnalyticsService:
    """Computes structured JSON analytics for frontend charts and dashboards."""

    @staticmethod
    def get_summary(db: Session) -> AnalyticsSummaryResponse:
        total_incidents = db.query(Incident).count()
        open_incidents = (
            db.query(Incident)
            .filter(Incident.status.in_([IncidentStatus.OPEN.value, IncidentStatus.IN_PROGRESS.value]))
            .count()
        )
        total_cameras = db.query(Camera).count()
        active_cameras = db.query(Camera).filter(Camera.is_active.is_(True)).count()
        total_video_jobs = db.query(VideoJob).count()
        total_emergency_reports = db.query(EmergencyReport).count()
        total_alerts = db.query(Alert).count()
        unread_alerts = db.query(Alert).filter(Alert.is_read.is_(False)).count()

        return AnalyticsSummaryResponse(
            total_incidents=total_incidents,
            open_incidents=open_incidents,
            total_cameras=total_cameras,
            active_cameras=active_cameras,
            total_video_jobs=total_video_jobs,
            total_emergency_reports=total_emergency_reports,
            total_alerts=total_alerts,
            unread_alerts=unread_alerts,
        )

    @staticmethod
    def incidents_by_category(db: Session) -> List[LabelCount]:
        rows = (
            db.query(Incident.incident_type, func.count(Incident.id))
            .group_by(Incident.incident_type)
            .order_by(func.count(Incident.id).desc())
            .all()
        )
        return [LabelCount(label=row[0], count=int(row[1])) for row in rows]

    @staticmethod
    def incidents_by_severity(db: Session) -> List[LabelCount]:
        rows = (
            db.query(Incident.severity, func.count(Incident.id))
            .group_by(Incident.severity)
            .order_by(func.count(Incident.id).desc())
            .all()
        )
        return [LabelCount(label=row[0], count=int(row[1])) for row in rows]

    @staticmethod
    def daily_incident_counts(db: Session, days: int = 14) -> List[TimeBucketCount]:
        now = datetime.now(timezone.utc)
        start_date = (now - timedelta(days=days - 1)).date()
        start_dt = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)

        incidents = db.query(Incident.timestamp).filter(Incident.timestamp >= start_dt).all()
        counts: Counter[str] = Counter()
        for (ts,) in incidents:
            if ts is not None:
                counts[ts.date().isoformat()] += 1

        series: List[TimeBucketCount] = []
        for offset in range(days):
            day_str = (start_date + timedelta(days=offset)).isoformat()
            series.append(TimeBucketCount(period=day_str, count=counts.get(day_str, 0)))
        return series

    @staticmethod
    def weekly_incident_counts(db: Session, weeks: int = 8) -> List[TimeBucketCount]:
        now = datetime.now(timezone.utc)
        current_week_start = (now - timedelta(days=now.weekday())).date()
        first_week_start = current_week_start - timedelta(weeks=weeks - 1)
        start_dt = datetime(
            first_week_start.year, first_week_start.month, first_week_start.day, tzinfo=timezone.utc
        )

        incidents = db.query(Incident.timestamp).filter(Incident.timestamp >= start_dt).all()
        counts: Counter[str] = Counter()
        for (ts,) in incidents:
            if ts is not None:
                iso_year, iso_week, _ = ts.date().isocalendar()
                counts[f"{iso_year}-W{iso_week:02d}"] += 1

        series: List[TimeBucketCount] = []
        for offset in range(weeks):
            wk_date = first_week_start + timedelta(weeks=offset)
            iso_year, iso_week, _ = wk_date.isocalendar()
            label = f"{iso_year}-W{iso_week:02d}"
            series.append(TimeBucketCount(period=label, count=counts.get(label, 0)))
        return series

    @staticmethod
    def crowd_statistics(db: Session) -> CrowdStatistics:
        completed_jobs = (
            db.query(VideoJob)
            .filter(VideoJob.status == VideoJobStatus.COMPLETED.value)
            .all()
        )
        density_dist: Dict[str, int] = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
        max_count = 0
        avg_values: List[float] = []

        for job in completed_jobs:
            if job.max_person_count > max_count:
                max_count = job.max_person_count
            avg_values.append(float(job.avg_person_count or 0.0))
            if job.crowd_density_level in density_dist:
                density_dist[job.crowd_density_level] += 1

        overall_avg = round(sum(avg_values) / len(avg_values), 2) if avg_values else 0.0
        return CrowdStatistics(
            total_processed_videos=len(completed_jobs),
            max_person_count_recorded=max_count,
            average_person_count=overall_avg,
            density_distribution=density_dist,
        )

    @staticmethod
    def emergency_statistics(db: Session) -> EmergencyStatistics:
        total = db.query(EmergencyReport).count()
        sos_count = db.query(EmergencyReport).filter(EmergencyReport.is_sos.is_(True)).count()
        cat_rows = (
            db.query(EmergencyReport.category, func.count(EmergencyReport.id))
            .group_by(EmergencyReport.category)
            .all()
        )
        status_rows = (
            db.query(EmergencyReport.status, func.count(EmergencyReport.id))
            .group_by(EmergencyReport.status)
            .all()
        )
        return EmergencyStatistics(
            total_reports=total,
            sos_count=sos_count,
            by_category=[LabelCount(label=r[0], count=int(r[1])) for r in cat_rows],
            by_status=[LabelCount(label=r[0], count=int(r[1])) for r in status_rows],
        )

    @staticmethod
    def alert_statistics(db: Session) -> AlertStatistics:
        total = db.query(Alert).count()
        unread = db.query(Alert).filter(Alert.is_read.is_(False)).count()
        sev_rows = (
            db.query(Alert.severity, func.count(Alert.id))
            .group_by(Alert.severity)
            .all()
        )
        type_rows = (
            db.query(Alert.alert_type, func.count(Alert.id))
            .group_by(Alert.alert_type)
            .all()
        )
        return AlertStatistics(
            total_alerts=total,
            unread_alerts=unread,
            read_alerts=total - unread,
            by_severity=[LabelCount(label=r[0], count=int(r[1])) for r in sev_rows],
            by_type=[LabelCount(label=r[0], count=int(r[1])) for r in type_rows],
        )

    @staticmethod
    def get_dashboard(db: Session, days: int = 14, weeks: int = 8) -> DashboardAnalyticsResponse:
        return DashboardAnalyticsResponse(
            summary=AnalyticsService.get_summary(db),
            incidents_by_category=AnalyticsService.incidents_by_category(db),
            incidents_by_severity=AnalyticsService.incidents_by_severity(db),
            daily_incident_counts=AnalyticsService.daily_incident_counts(db, days=days),
            weekly_incident_counts=AnalyticsService.weekly_incident_counts(db, weeks=weeks),
            crowd_statistics=AnalyticsService.crowd_statistics(db),
            emergency_statistics=AnalyticsService.emergency_statistics(db),
            alert_statistics=AnalyticsService.alert_statistics(db),
        )
