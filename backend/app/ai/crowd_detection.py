"""Module 3: Crowd Density Detection & Alert Cooldown Analyzer."""

from enum import Enum
from typing import Any, Dict, Iterable, Optional, Set

from app.config import settings


class CrowdDensityLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class CrowdDensityAnalyzer:
    """Classifies crowd density from YOLO11 person counts/tracks with cooldown gating."""

    def __init__(
        self,
        low_max: Optional[int] = None,
        medium_max: Optional[int] = None,
        cooldown_seconds: Optional[int] = None,
    ) -> None:
        self.low_max = low_max if low_max is not None else settings.CROWD_LOW_MAX
        self.medium_max = medium_max if medium_max is not None else settings.CROWD_MEDIUM_MAX
        self.cooldown_seconds = (
            cooldown_seconds
            if cooldown_seconds is not None
            else settings.CROWD_ALERT_COOLDOWN_SECONDS
        )
        # Tracks last alert media/wall-clock timestamp per source key to prevent frame-by-frame spam
        self._last_alert_timestamp: Dict[str, float] = {}
        self._unique_tracks_by_source: Dict[str, Set[int]] = {}

    def classify(self, person_count: int) -> CrowdDensityLevel:
        """Classify a person count into LOW, MEDIUM, or HIGH density."""
        if person_count <= self.low_max:
            return CrowdDensityLevel.LOW
        if person_count <= self.medium_max:
            return CrowdDensityLevel.MEDIUM
        return CrowdDensityLevel.HIGH

    def evaluate_frame(
        self,
        source_key: str,
        person_count: int,
        timestamp_seconds: float,
        track_ids: Optional[Iterable[int]] = None,
    ) -> Dict[str, Any]:
        """Evaluate crowd density for a frame and apply cooldown gating for HIGH alerts."""
        level = self.classify(person_count)

        if track_ids:
            seen = self._unique_tracks_by_source.setdefault(source_key, set())
            for tid in track_ids:
                seen.add(int(tid))

        should_alert = False
        cooldown_active = False

        if level == CrowdDensityLevel.HIGH:
            last_ts = self._last_alert_timestamp.get(source_key)
            if last_ts is None or (timestamp_seconds - last_ts) >= self.cooldown_seconds:
                should_alert = True
                self._last_alert_timestamp[source_key] = timestamp_seconds
            else:
                cooldown_active = True

        return {
            "source_key": source_key,
            "person_count": person_count,
            "unique_tracked_persons": len(self._unique_tracks_by_source.get(source_key, set())),
            "density_level": level.value,
            "should_alert": should_alert,
            "cooldown_active": cooldown_active,
            "thresholds": {
                "low_max": self.low_max,
                "medium_max": self.medium_max,
                "cooldown_seconds": self.cooldown_seconds,
            },
        }

    def reset_source(self, source_key: str) -> None:
        self._last_alert_timestamp.pop(source_key, None)
        self._unique_tracks_by_source.pop(source_key, None)
