"""AI Worker for processing uploaded CCTV videos and extensible RTSP streams.

Run standalone from the backend directory:
    python -m ai_worker.worker
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
from threading import Lock
import time
from typing import Any, Deque, Dict, Iterator, Optional, Tuple
import uuid

import cv2
import numpy as np

# Ensure backend root is on sys.path when invoked directly as `python ai_worker\worker.py`
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.config import settings
from app.database import SessionLocal, init_db
from app.models.alert import AlertSeverity, AlertType
from app.models.incident import IncidentSeverity, IncidentType
from app.models.video_job import VideoJob, VideoJobStatus
from app.schemas.incident import IncidentCreate
from app.services.alert_service import AlertService
from app.services.detection_service import DetectionService, get_detection_service
from app.services.incident_service import IncidentService
from app.utils.file_handler import save_evidence_image

logger = logging.getLogger(__name__)


class FrameSource(ABC):
    """Abstract frame source so file uploads and future RTSP streams share the same pipeline."""

    @abstractmethod
    def open(self) -> Tuple[float, int]:
        """Open the source and return (fps, total_frames)."""

    @abstractmethod
    def iter_frames(self) -> Iterator[Tuple[int, float, np.ndarray]]:
        """Yield (frame_index, timestamp_seconds, bgr_frame)."""

    @abstractmethod
    def close(self) -> None:
        """Release underlying capture resources."""


class VideoFileFrameSource(FrameSource):
    """OpenCV frame reader for uploaded CCTV video files."""

    def __init__(self, video_path: Path) -> None:
        self.video_path = video_path
        self._cap: Optional[cv2.VideoCapture] = None
        self.fps: float = 25.0
        self.total_frames: int = 0

    def open(self) -> Tuple[float, int]:
        if not self.video_path.exists():
            raise FileNotFoundError(f"Video file not found: {self.video_path}")
        cap = cv2.VideoCapture(str(self.video_path))
        if not cap.isOpened():
            cap.release()
            raise ValueError(f"OpenCV could not open video file: {self.video_path.name}")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if fps <= 0.0 or np.isnan(fps):
            fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        self._cap = cap
        self.fps = fps
        self.total_frames = total_frames
        return self.fps, self.total_frames

    def iter_frames(self) -> Iterator[Tuple[int, float, np.ndarray]]:
        if self._cap is None:
            raise RuntimeError("FrameSource must be opened before iterating frames.")
        frame_idx = 0
        while True:
            ret, frame = self._cap.read()
            if not ret or frame is None:
                break
            timestamp_sec = frame_idx / self.fps if self.fps > 0 else 0.0
            yield frame_idx, timestamp_sec, frame
            frame_idx += 1

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


class RTSPFrameSource(FrameSource):
    """Extensible RTSP stream frame source interface for live camera integration."""

    def __init__(self, rtsp_url: str, max_frames: Optional[int] = None) -> None:
        self.rtsp_url = rtsp_url
        self.max_frames = max_frames
        self._cap: Optional[cv2.VideoCapture] = None
        self.fps: float = 25.0

    def open(self) -> Tuple[float, int]:
        cap = cv2.VideoCapture(self.rtsp_url)
        if not cap.isOpened():
            cap.release()
            raise ConnectionError(f"Unable to connect to RTSP stream: {self.rtsp_url}")
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        self.fps = fps if fps > 0 else 25.0
        self._cap = cap
        return self.fps, 0

    def iter_frames(self) -> Iterator[Tuple[int, float, np.ndarray]]:
        if self._cap is None:
            raise RuntimeError("RTSPFrameSource must be opened before iterating frames.")
        idx = 0
        while True:
            if self.max_frames is not None and idx >= self.max_frames:
                break
            ret, frame = self._cap.read()
            if not ret or frame is None:
                break
            yield idx, idx / self.fps, frame
            idx += 1

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


class VideoProcessingWorker:
    """Processes VideoJob records through configured AI modules and emits incidents/alerts."""

    _gpu_processing_lock = Lock()

    def __init__(self, detection_service: Optional[DetectionService] = None) -> None:
        self.detection_service = detection_service or get_detection_service()

    def process_job(self, job_id: int) -> bool:
        """Atomically claim and process a single PENDING VideoJob.

        Returns True if the job was claimed and processed (or failed safely),
        False if the job was not found or already claimed.
        """
        db = SessionLocal()
        try:
            claimed = (
                db.query(VideoJob)
                .filter(
                    VideoJob.id == job_id,
                    VideoJob.status == VideoJobStatus.PENDING.value,
                )
                .update(
                    {
                        "status": VideoJobStatus.PROCESSING.value,
                        "started_at": datetime.now(timezone.utc),
                        "error_message": None,
                    },
                    synchronize_session=False,
                )
            )
            db.commit()

            if not claimed:
                return False

            job = db.query(VideoJob).filter(VideoJob.id == job_id).first()
            if job is None:
                return False

            # Serialize GPU inference jobs so concurrent uploads never contend for 8 GB VRAM
            with self._gpu_processing_lock:
                self._execute_pipeline(db, job)
            return True
        except Exception as exc:
            logger.exception("Unhandled error in worker for job %s: %s", job_id, exc)
            try:
                db.rollback()
                job = db.query(VideoJob).filter(VideoJob.id == job_id).first()
                if job is not None:
                    job.status = VideoJobStatus.FAILED.value
                    job.error_message = str(exc)
                    job.completed_at = datetime.now(timezone.utc)
                    db.commit()
            except Exception:
                db.close()
                fallback_db = SessionLocal()
                try:
                    job = fallback_db.query(VideoJob).filter(VideoJob.id == job_id).first()
                    if job is not None:
                        job.status = VideoJobStatus.FAILED.value
                        job.error_message = str(exc)
                        job.completed_at = datetime.now(timezone.utc)
                        fallback_db.commit()
                finally:
                    fallback_db.close()
            return True
        finally:
            db.close()

    def _execute_pipeline(self, db, job: VideoJob) -> None:
        current_job_id = job.id
        video_path = Path(job.file_path)
        source = VideoFileFrameSource(video_path)
        source_key = f"camera_{job.camera_id}" if job.camera_id else f"job_{job.id}"
        self.detection_service.reset_video_state(source_key)

        sample_interval = max(1, settings.FRAME_SAMPLE_INTERVAL)
        clip_len = self.detection_service.violence_detector.clip_length
        clip_stride = max(1, settings.VIOLENCE_CLIP_STRIDE)
        violence_enabled = self.detection_service.violence_detector.is_configured
        clip_buffer: Deque[Tuple[float, np.ndarray]] = deque(maxlen=clip_len)

        max_persons = 0
        person_counts = []
        unique_tracked_persons = 0
        crowd_severity_counts: Dict[str, int] = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
        fire_detections_count = 0
        smoke_detections_count = 0
        violence_detections_count = 0
        analyzed_frames = 0
        total_read_frames = 0
        incidents_created = 0
        alerts_created = 0
        person_evidence_saved = False
        last_fire_incident_ts = -9999.0
        last_smoke_incident_ts = -9999.0
        last_violence_incident_ts = -9999.0
        incident_cooldown = float(settings.ALERT_COOLDOWN_SECONDS)

        annotated_writer: Optional[cv2.VideoWriter] = None
        annotated_video_abs: Optional[Path] = None
        annotated_video_rel: Optional[str] = None
        annotated_size: Optional[Tuple[int, int]] = None

        torch_mod: Any = None
        try:
            import torch  # type: ignore

            if torch.cuda.is_available():
                torch_mod = torch
                torch.cuda.reset_peak_memory_stats()
        except Exception:
            torch_mod = None

        pipeline_start = time.perf_counter()

        try:
            fps, declared_frames = source.open()
            job.fps = round(fps, 2)
            job.total_frames = declared_frames
            db.commit()

            for frame_idx, ts_sec, frame in source.iter_frames():
                total_read_frames += 1
                if frame_idx % sample_interval != 0:
                    continue

                if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
                    continue

                analyzed_frames += 1
                frame_result = self.detection_service.analyze_frame(
                    frame=frame,
                    source_key=source_key,
                    timestamp_seconds=ts_sec,
                )
                annotated_frame = frame_result["annotated_frame"]

                if settings.SAVE_ANNOTATED_VIDEO and annotated_frame is not None and annotated_frame.size > 0:
                    if annotated_writer is None and annotated_video_rel is None:
                        settings.ensure_directories()
                        fh, fw = annotated_frame.shape[:2]
                        if fw > 1280:
                            scale = 1280.0 / fw
                            out_w = 1280
                            out_h = max(2, int(round(fh * scale)) & ~1)
                        else:
                            out_w = max(2, fw & ~1 if fw >= 2 else fw)
                            out_h = max(2, fh & ~1 if fh >= 2 else fh)
                        annotated_size = (out_w, out_h)
                        out_name = (
                            f"job{job.id}_annotated_"
                            f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_"
                            f"{uuid.uuid4().hex[:8]}.mp4"
                        )
                        annotated_video_abs = settings.EVIDENCE_DIR / out_name
                        out_fps = max(1.0, min(30.0, fps / sample_interval if fps > 0 else 5.0))
                        writer = cv2.VideoWriter(
                            str(annotated_video_abs),
                            cv2.VideoWriter_fourcc(*"mp4v"),
                            out_fps,
                            annotated_size,
                        )
                        if writer.isOpened():
                            annotated_writer = writer
                            annotated_video_rel = f"evidence/{out_name}"
                        else:
                            writer.release()
                            annotated_video_abs.unlink(missing_ok=True)
                            annotated_video_abs = None

                    if annotated_writer is not None and annotated_size is not None:
                        frame_to_write = annotated_frame
                        if (frame_to_write.shape[1], frame_to_write.shape[0]) != annotated_size:
                            frame_to_write = cv2.resize(frame_to_write, annotated_size)
                        annotated_writer.write(frame_to_write)

                # Track person & crowd stats
                person_info = frame_result["person"]
                crowd_info = frame_result["crowd"]
                p_count = int(person_info["person_count"])
                person_counts.append(p_count)
                if p_count > max_persons:
                    max_persons = p_count
                unique_tracked_persons = max(
                    unique_tracked_persons,
                    int(crowd_info.get("unique_tracked_persons", 0)),
                )
                d_level = crowd_info.get("density_level", "LOW")
                if d_level in crowd_severity_counts:
                    crowd_severity_counts[d_level] += 1

                # Save a single representative person-detection evidence image if people detected
                if p_count > 0 and not person_evidence_saved:
                    evidence_rel = save_evidence_image(annotated_frame, prefix=f"job{job.id}_person")
                    top_det = max(
                        person_info["detections"],
                        key=lambda d: d.get("confidence", 0.0),
                        default=None,
                    )
                    top_conf = top_det.get("confidence") if top_det else None
                    top_bbox = json.dumps(top_det["bbox"]) if top_det and "bbox" in top_det else None
                    inc = IncidentService.create_incident(
                        db,
                        IncidentCreate(
                            incident_type=IncidentType.PERSON_DETECTED,
                            severity=IncidentSeverity.LOW,
                            confidence_score=top_conf,
                            camera_id=job.camera_id,
                            video_job_id=job.id,
                            description=(
                                f"Detected {p_count} person(s) in video '{job.original_filename}' "
                                f"at {ts_sec:.2f}s."
                            ),
                            evidence_path=evidence_rel,
                            bounding_box=top_bbox,
                        ),
                        reported_by=job.uploaded_by,
                    )
                    incidents_created += 1
                    person_evidence_saved = True
                    logger.debug("Saved person detection incident %d", inc.id)

                # High crowd density incident + alert (cooldown gated by CrowdDensityAnalyzer & AlertService)
                if crowd_info["should_alert"]:
                    evidence_rel = save_evidence_image(annotated_frame, prefix=f"job{job.id}_crowd")
                    inc = IncidentService.create_incident(
                        db,
                        IncidentCreate(
                            incident_type=IncidentType.HIGH_CROWD_DENSITY,
                            severity=IncidentSeverity.HIGH,
                            confidence_score=None,
                            camera_id=job.camera_id,
                            video_job_id=job.id,
                            description=(
                                f"High crowd density detected ({p_count} people) in '{job.original_filename}' "
                                f"at {ts_sec:.2f}s."
                            ),
                            evidence_path=evidence_rel,
                        ),
                        reported_by=job.uploaded_by,
                    )
                    incidents_created += 1
                    alert = AlertService.create_alert(
                        db,
                        alert_type=AlertType.HIGH_CROWD_DENSITY,
                        severity=AlertSeverity.HIGH,
                        message=f"High crowd density ({p_count} people) detected at {ts_sec:.1f}s.",
                        incident_id=inc.id,
                        camera_id=job.camera_id,
                    )
                    if alert is not None:
                        alerts_created += 1

                # Fire & smoke incidents + alerts
                fs_info = frame_result["fire_smoke"]
                if fs_info.get("fire_detected"):
                    fire_detections_count += 1
                if fs_info.get("smoke_detected"):
                    smoke_detections_count += 1

                if fs_info.get("fire_detected") and (ts_sec - last_fire_incident_ts) >= incident_cooldown:
                    last_fire_incident_ts = ts_sec
                    evidence_rel = save_evidence_image(annotated_frame, prefix=f"job{job.id}_fire")
                    conf = fs_info.get("max_fire_confidence")
                    fire_det = max(
                        (d for d in fs_info.get("detections", []) if d.get("label") == "fire"),
                        key=lambda d: d.get("confidence", 0.0),
                        default=None,
                    )
                    fire_bbox = json.dumps(fire_det["bbox"]) if fire_det and "bbox" in fire_det else None
                    inc = IncidentService.create_incident(
                        db,
                        IncidentCreate(
                            incident_type=IncidentType.FIRE,
                            severity=IncidentSeverity.CRITICAL,
                            confidence_score=conf,
                            camera_id=job.camera_id,
                            video_job_id=job.id,
                            description=f"Fire detected in '{job.original_filename}' at {ts_sec:.2f}s (conf={conf}).",
                            evidence_path=evidence_rel,
                            bounding_box=fire_bbox,
                        ),
                        reported_by=job.uploaded_by,
                    )
                    incidents_created += 1
                    alert = AlertService.create_alert(
                        db,
                        alert_type=AlertType.FIRE,
                        severity=AlertSeverity.CRITICAL,
                        message=f"CRITICAL: Fire detected at {ts_sec:.1f}s (confidence {conf}).",
                        incident_id=inc.id,
                        camera_id=job.camera_id,
                    )
                    if alert is not None:
                        alerts_created += 1

                if fs_info.get("smoke_detected") and (ts_sec - last_smoke_incident_ts) >= incident_cooldown:
                    last_smoke_incident_ts = ts_sec
                    evidence_rel = save_evidence_image(annotated_frame, prefix=f"job{job.id}_smoke")
                    conf = fs_info.get("max_smoke_confidence")
                    smoke_det = max(
                        (d for d in fs_info.get("detections", []) if d.get("label") == "smoke"),
                        key=lambda d: d.get("confidence", 0.0),
                        default=None,
                    )
                    smoke_bbox = json.dumps(smoke_det["bbox"]) if smoke_det and "bbox" in smoke_det else None
                    inc = IncidentService.create_incident(
                        db,
                        IncidentCreate(
                            incident_type=IncidentType.SMOKE,
                            severity=IncidentSeverity.HIGH,
                            confidence_score=conf,
                            camera_id=job.camera_id,
                            video_job_id=job.id,
                            description=f"Smoke detected in '{job.original_filename}' at {ts_sec:.2f}s (conf={conf}).",
                            evidence_path=evidence_rel,
                            bounding_box=smoke_bbox,
                        ),
                        reported_by=job.uploaded_by,
                    )
                    incidents_created += 1
                    alert = AlertService.create_alert(
                        db,
                        alert_type=AlertType.SMOKE,
                        severity=AlertSeverity.HIGH,
                        message=f"Smoke detected at {ts_sec:.1f}s (confidence {conf}).",
                        incident_id=inc.id,
                        camera_id=job.camera_id,
                    )
                    if alert is not None:
                        alerts_created += 1

                # Temporal violence clip evaluation (only buffer frames when configured)
                if violence_enabled:
                    clip_buffer.append((ts_sec, frame))
                    if len(clip_buffer) == clip_len and (analyzed_frames % clip_stride == 0):
                        start_ts = clip_buffer[0][0]
                        frames_only = [item[1] for item in clip_buffer]
                        v_res = self.detection_service.analyze_clip(
                            clip_frames=frames_only,
                            start_timestamp_sec=start_ts,
                            end_timestamp_sec=ts_sec,
                        )
                        if v_res.get("is_violence"):
                            violence_detections_count += 1
                        if v_res.get("is_violence") and (ts_sec - last_violence_incident_ts) >= incident_cooldown:
                            last_violence_incident_ts = ts_sec
                            evidence_rel = save_evidence_image(annotated_frame, prefix=f"job{job.id}_violence")
                            conf = v_res.get("confidence")
                            inc = IncidentService.create_incident(
                                db,
                                IncidentCreate(
                                    incident_type=IncidentType.VIOLENCE,
                                    severity=IncidentSeverity.CRITICAL,
                                    confidence_score=conf,
                                    camera_id=job.camera_id,
                                    video_job_id=job.id,
                                    description=(
                                        f"Violence detected in '{job.original_filename}' between "
                                        f"{start_ts:.2f}s and {ts_sec:.2f}s (conf={conf})."
                                    ),
                                    evidence_path=evidence_rel,
                                ),
                                reported_by=job.uploaded_by,
                            )
                            incidents_created += 1
                            alert = AlertService.create_alert(
                                db,
                                alert_type=AlertType.VIOLENCE,
                                severity=AlertSeverity.CRITICAL,
                                message=f"CRITICAL: Violence detected ({start_ts:.1f}s-{ts_sec:.1f}s, conf={conf}).",
                                incident_id=inc.id,
                                camera_id=job.camera_id,
                            )
                            if alert is not None:
                                alerts_created += 1

            if total_read_frames == 0:
                raise ValueError(
                    f"Video '{job.original_filename}' contained zero readable frames (corrupted or invalid stream)."
                )

            if annotated_writer is not None:
                annotated_writer.release()
                annotated_writer = None

            processing_duration = max(0.001, time.perf_counter() - pipeline_start)
            processing_fps = round(analyzed_frames / processing_duration, 2)
            effective_video_fps = round(total_read_frames / processing_duration, 2)
            peak_gpu_mb = (
                round(torch_mod.cuda.max_memory_allocated() / (1024 * 1024), 2)
                if torch_mod is not None
                else None
            )

            avg_persons = round(sum(person_counts) / len(person_counts), 2) if person_counts else 0.0
            overall_density = self.detection_service.crowd_analyzer.classify(max_persons).value
            duration_sec = round(total_read_frames / fps, 2) if fps > 0 else 0.0

            summary: Dict[str, Any] = {
                "total_frames_read": total_read_frames,
                "analyzed_frames": analyzed_frames,
                "frame_sample_interval": sample_interval,
                "fps": round(fps, 2),
                "duration_seconds": duration_sec,
                "processing_duration_seconds": round(processing_duration, 2),
                "processing_fps": processing_fps,
                "effective_video_fps": effective_video_fps,
                "peak_gpu_memory_mb": peak_gpu_mb,
                "total_person_detections": sum(person_counts),
                "max_person_count": max_persons,
                "avg_person_count": avg_persons,
                "unique_tracked_persons": unique_tracked_persons,
                "overall_crowd_density": overall_density,
                "crowd_severity_counts": crowd_severity_counts,
                "fire_detections_count": fire_detections_count if self.detection_service.fire_smoke_detector.fire_configured else None,
                "smoke_detections_count": smoke_detections_count if self.detection_service.fire_smoke_detector.smoke_configured else None,
                "violence_detections_count": violence_detections_count if violence_enabled else None,
                "annotated_video_path": annotated_video_rel,
                "incidents_created": incidents_created,
                "alerts_created": alerts_created,
                "person_inference_device": self.detection_service.person_detector.device,
                "person_inference_device_name": self.detection_service.person_detector.device_name,
                "models_status": self.detection_service.get_models_status(),
            }

            job.total_frames = total_read_frames
            job.processed_frames = analyzed_frames
            job.duration_seconds = duration_sec
            job.max_person_count = max_persons
            job.avg_person_count = avg_persons
            job.crowd_density_level = overall_density
            job.summary_json = json.dumps(summary)
            job.status = VideoJobStatus.COMPLETED.value
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            logger.info("Completed VideoJob %d (%s)", job.id, job.original_filename)

        except Exception as exc:
            logger.warning("VideoJob %d failed: %s", current_job_id, exc)
            db.rollback()
            if annotated_writer is not None:
                annotated_writer.release()
                annotated_writer = None
            if annotated_video_abs is not None and annotated_video_abs.exists():
                annotated_video_abs.unlink(missing_ok=True)
            job = db.query(VideoJob).filter(VideoJob.id == current_job_id).first()
            if job is not None:
                job.status = VideoJobStatus.FAILED.value
                job.error_message = str(exc)
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
        finally:
            if annotated_writer is not None:
                annotated_writer.release()
            source.close()


_default_worker: Optional[VideoProcessingWorker] = None


def get_worker() -> VideoProcessingWorker:
    global _default_worker
    if _default_worker is None:
        _default_worker = VideoProcessingWorker()
    return _default_worker


def process_video_job(job_id: int) -> bool:
    """Entry point used by FastAPI BackgroundTasks or manual triggers."""
    return get_worker().process_job(job_id)


def run_polling_loop() -> None:
    """Run the standalone AI worker loop polling the database for PENDING video jobs."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    init_db()
    worker = get_worker()
    logger.info("AI Worker started. Model status: %s", worker.detection_service.get_models_status())

    try:
        while True:
            db = SessionLocal()
            try:
                pending_job = (
                    db.query(VideoJob)
                    .filter(VideoJob.status == VideoJobStatus.PENDING.value)
                    .order_by(VideoJob.created_at.asc(), VideoJob.id.asc())
                    .first()
                )
                job_id = pending_job.id if pending_job else None
            finally:
                db.close()

            if job_id is not None:
                worker.process_job(job_id)
            else:
                time.sleep(settings.WORKER_POLL_INTERVAL_SECONDS)
    except KeyboardInterrupt:
        logger.info("AI Worker stopped by user.")


if __name__ == "__main__":
    run_polling_loop()
