"""Pydantic schemas for Analytics and Reporting."""

from typing import Dict, List
from pydantic import BaseModel


class LabelCount(BaseModel):
    label: str
    count: int


class TimeBucketCount(BaseModel):
    period: str
    count: int


class CrowdStatistics(BaseModel):
    total_processed_videos: int
    max_person_count_recorded: int
    average_person_count: float
    density_distribution: Dict[str, int]


class EmergencyStatistics(BaseModel):
    total_reports: int
    sos_count: int
    by_category: List[LabelCount]
    by_status: List[LabelCount]


class AlertStatistics(BaseModel):
    total_alerts: int
    unread_alerts: int
    read_alerts: int
    by_severity: List[LabelCount]
    by_type: List[LabelCount]


class AnalyticsSummaryResponse(BaseModel):
    total_incidents: int
    open_incidents: int
    total_cameras: int
    active_cameras: int
    total_video_jobs: int
    total_emergency_reports: int
    total_alerts: int
    unread_alerts: int


class DashboardAnalyticsResponse(BaseModel):
    summary: AnalyticsSummaryResponse
    incidents_by_category: List[LabelCount]
    incidents_by_severity: List[LabelCount]
    daily_incident_counts: List[TimeBucketCount]
    weekly_incident_counts: List[TimeBucketCount]
    crowd_statistics: CrowdStatistics
    emergency_statistics: EmergencyStatistics
    alert_statistics: AlertStatistics
