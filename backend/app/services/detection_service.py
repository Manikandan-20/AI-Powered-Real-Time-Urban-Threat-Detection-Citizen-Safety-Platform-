"""Unified AI Detection orchestrator combining Person, Crowd, Fire, Smoke, and Violence."""

from threading import Lock
from typing import Any, Dict, List, Optional
import numpy as np

from app.ai.crowd_detection import CrowdDensityAnalyzer
from app.ai.fire_smoke_detection import FireSmokeDetector
from app.ai.person_detection import PersonDetector
from app.ai.violence_detection import ViolenceDetector


class DetectionService:
    """Coordinates all AI detection modules cleanly with model-status reporting."""

    def __init__(self) -> None:
        self.person_detector = PersonDetector()
        self.crowd_analyzer = CrowdDensityAnalyzer()
        self.violence_detector = ViolenceDetector()
        self.fire_smoke_detector = FireSmokeDetector()

    def reset_video_state(self, source_key: str) -> None:
        """Reset per-video tracking and crowd cooldown state without reloading models."""
        self.crowd_analyzer.reset_source(source_key)
        self.person_detector.reset_tracker()

    def get_models_status(self) -> Dict[str, Any]:
        person_status = self.person_detector.get_status()
        person_ready = self.person_detector.is_configured
        return {
            "person_detection": person_status,
            "crowd_detection": {
                "module": "crowd_detection",
                "model_name": f"YOLO11 + CrowdDensityAnalyzer ({person_status['model_name']})",
                "model_configured": person_ready,
                "loaded": person_ready,
                "model_path": person_status["model_path"],
                "device": person_status["device"],
                "device_name": person_status["device_name"],
                "cuda_available": person_status["cuda_available"],
                "status": "ready" if person_ready else person_status["status"],
                "readiness": "READY" if person_ready else person_status["readiness"],
                "low_max": self.crowd_analyzer.low_max,
                "medium_max": self.crowd_analyzer.medium_max,
                "cooldown_seconds": self.crowd_analyzer.cooldown_seconds,
                "detail": (
                    f"Crowd density analyzer ready on {person_status['device_name']} "
                    f"(LOW <= {self.crowd_analyzer.low_max}, MED <= {self.crowd_analyzer.medium_max})."
                    if person_ready
                    else "Waiting for person detection model."
                ),
            },
            "fire_detection": self.fire_smoke_detector.get_fire_status(),
            "smoke_detection": self.fire_smoke_detector.get_smoke_status(),
            "fire_smoke_detection": self.fire_smoke_detector.get_status(),
            "violence_detection": self.violence_detector.get_status(),
        }

    def analyze_frame(
        self,
        frame: np.ndarray,
        source_key: str,
        timestamp_seconds: float,
    ) -> Dict[str, Any]:
        """Run single-frame detectors (person, crowd density, fire/smoke)."""
        person_res = self.person_detector.detect_frame(
            frame,
            timestamp_seconds=timestamp_seconds,
            use_tracking=True,
            draw_boxes=True,
        )
        annotated = person_res["annotated_frame"]

        crowd_res = self.crowd_analyzer.evaluate_frame(
            source_key=source_key,
            person_count=person_res["person_count"],
            timestamp_seconds=timestamp_seconds,
            track_ids=person_res["track_ids"],
        )

        fire_smoke_res = self.fire_smoke_detector.detect_frame(
            annotated,
            timestamp_seconds=timestamp_seconds,
            draw_boxes=True,
        )
        annotated = fire_smoke_res["annotated_frame"]

        return {
            "timestamp_seconds": round(timestamp_seconds, 3),
            "person": {k: v for k, v in person_res.items() if k != "annotated_frame"},
            "crowd": crowd_res,
            "fire_smoke": {k: v for k, v in fire_smoke_res.items() if k != "annotated_frame"},
            "annotated_frame": annotated,
        }

    def analyze_clip(
        self,
        clip_frames: List[np.ndarray],
        start_timestamp_sec: float,
        end_timestamp_sec: float,
    ) -> Dict[str, Any]:
        """Run temporal violence detection on a sliding frame window."""
        return self.violence_detector.analyze_clip(
            clip_frames=clip_frames,
            start_timestamp_sec=start_timestamp_sec,
            end_timestamp_sec=end_timestamp_sec,
        )


_detection_service_instance: Optional[DetectionService] = None
_detection_service_lock = Lock()


def get_detection_service() -> DetectionService:
    """Return a shared DetectionService singleton so AI models load once and are reused."""
    global _detection_service_instance
    if _detection_service_instance is None:
        with _detection_service_lock:
            if _detection_service_instance is None:
                _detection_service_instance = DetectionService()
    return _detection_service_instance
