"""Tests for YOLO11 GPU/CPU person detection, video processing, and AI safety fallbacks."""

from pathlib import Path
import cv2
import numpy as np
import pytest
import torch

import ai_worker.worker as worker_mod
from app.ai.crowd_detection import CrowdDensityAnalyzer, CrowdDensityLevel
from app.ai.fire_smoke_detection import FireSmokeDetector
from app.ai.person_detection import PERSON_CLASS_ID, PersonDetector
from app.ai.violence_detection import ViolenceDetector
from app.config import settings
from app.models.incident import Incident
from app.models.video_job import VideoJob
from app.services.detection_service import get_detection_service


SAMPLE_BUS_IMAGE = Path(__file__).resolve().parent.parent / "models" / "bus.jpg"
YOLO11_WEIGHTS = Path(__file__).resolve().parent.parent / "models" / "yolo11n.pt"


def test_yolo11_model_loading_and_singleton_reuse():
    assert YOLO11_WEIGHTS.exists(), f"Expected weights at {YOLO11_WEIGHTS}"
    detector = PersonDetector()
    assert detector.is_configured is True
    status = detector.get_status()
    assert status["status"] == "ready"
    assert status["model_configured"] is True

    if torch.cuda.is_available():
        assert status["device"] == 0
        assert status["cuda_available"] is True
    else:
        assert status["device"] == "cpu"

    svc1 = get_detection_service()
    svc2 = get_detection_service()
    assert svc1 is svc2
    assert svc1.person_detector is svc2.person_detector


def test_yolo11_person_detection_on_sample_image_gpu_and_class_filtering(
    tmp_path: Path, monkeypatch
):
    assert SAMPLE_BUS_IMAGE.exists(), f"Expected sample image at {SAMPLE_BUS_IMAGE}"
    monkeypatch.setattr(settings, "EVIDENCE_DIR", tmp_path / "evidence")

    frame = cv2.imread(str(SAMPLE_BUS_IMAGE))
    assert frame is not None

    detector = PersonDetector(device="auto")
    assert detector.is_configured is True
    if torch.cuda.is_available():
        assert detector.device == 0

    result = detector.detect_frame(
        frame,
        timestamp_seconds=1.25,
        use_tracking=False,
        draw_boxes=True,
    )
    assert result["status"] == "ok"
    assert result["timestamp_seconds"] == 1.25
    assert result["person_count"] == 4
    assert len(result["detections"]) == 4

    for det in result["detections"]:
        assert det["class_id"] == PERSON_CLASS_ID
        assert det["label"] == "person"
        assert 0.0 < det["confidence"] <= 1.0
        assert len(det["bbox"]) == 4
        x1, y1, x2, y2 = det["bbox"]
        assert x2 > x1 and y2 > y1
        assert det["timestamp_seconds"] == 1.25

    evidence_rel = detector.save_detection_evidence(
        result["annotated_frame"], prefix="test_bus_person"
    )
    assert evidence_rel is not None
    saved_name = Path(evidence_rel).name
    assert (tmp_path / "evidence" / saved_name).exists()


def test_yolo11_cpu_fallback(monkeypatch):
    assert SAMPLE_BUS_IMAGE.exists()
    frame = cv2.imread(str(SAMPLE_BUS_IMAGE))
    assert frame is not None

    # Explicit CPU device
    cpu_detector = PersonDetector(device="cpu")
    assert cpu_detector.is_configured is True
    assert cpu_detector.device == "cpu"
    res_cpu = cpu_detector.detect_frame(frame, timestamp_seconds=0.5, use_tracking=False)
    assert res_cpu["status"] == "ok"
    assert res_cpu["person_count"] == 4
    assert all(d["class_id"] == 0 for d in res_cpu["detections"])

    # Automatic fallback when CUDA reports unavailable
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    auto_fallback = PersonDetector(device="auto")
    assert auto_fallback.is_configured is True
    assert auto_fallback.device == "cpu"
    res_auto = auto_fallback.detect_frame(frame, timestamp_seconds=0.75, use_tracking=False)
    assert res_auto["status"] == "ok"
    assert res_auto["person_count"] == 4


def test_missing_model_weights_handling():
    missing = PersonDetector(model_path="models/does_not_exist_yolo11.pt")
    assert missing.is_configured is False
    assert missing.get_status()["status"] == "model_not_configured"
    dummy_frame = np.zeros((120, 160, 3), dtype=np.uint8)
    res = missing.detect_frame(dummy_frame, timestamp_seconds=0.0)
    assert res["status"] == "model_not_configured"
    assert res["model_configured"] is False
    assert res["person_count"] == 0
    assert res["detections"] == []


def test_violence_and_fire_models_report_not_configured_when_missing():
    violence = ViolenceDetector(model_path="")
    assert violence.is_configured is False
    dummy_clip = [np.zeros((64, 64, 3), dtype=np.uint8) for _ in range(16)]
    v_res = violence.analyze_clip(dummy_clip)
    assert v_res["status"] == "model_not_configured"
    assert v_res["is_violence"] is False

    fire_smoke = FireSmokeDetector(model_path="")
    assert fire_smoke.is_configured is False
    fs_res = fire_smoke.detect_frame(np.zeros((64, 64, 3), dtype=np.uint8))
    assert fs_res["status"] == "model_not_configured"
    assert fs_res["fire_detected"] is False
    assert fs_res["smoke_detected"] is False


def test_crowd_density_classification_and_cooldown():
    analyzer = CrowdDensityAnalyzer(low_max=3, medium_max=8, cooldown_seconds=30)
    assert analyzer.classify(2) == CrowdDensityLevel.LOW
    assert analyzer.classify(6) == CrowdDensityLevel.MEDIUM
    assert analyzer.classify(12) == CrowdDensityLevel.HIGH

    first = analyzer.evaluate_frame("cam_1", person_count=12, timestamp_seconds=1.0)
    assert first["should_alert"] is True
    assert first["cooldown_active"] is False

    second = analyzer.evaluate_frame("cam_1", person_count=14, timestamp_seconds=10.0)
    assert second["should_alert"] is False
    assert second["cooldown_active"] is True

    third = analyzer.evaluate_frame("cam_1", person_count=14, timestamp_seconds=35.0)
    assert third["should_alert"] is True


def test_video_upload_and_yolo11_worker_pipeline(
    client, db_session, admin_headers, citizen_headers, tmp_path: Path, monkeypatch
):
    assert SAMPLE_BUS_IMAGE.exists()
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(settings, "EVIDENCE_DIR", tmp_path / "evidence")
    monkeypatch.setattr(settings, "AUTO_PROCESS_UPLOADS", False)
    monkeypatch.setattr(settings, "FRAME_SAMPLE_INTERVAL", 3)

    # Citizen forbidden from uploading CCTV video
    cit_resp = client.post(
        "/api/video/upload",
        headers=citizen_headers,
        files={"file": ("clip.mp4", b"fake", "video/mp4")},
    )
    assert cit_resp.status_code == 403

    # Invalid extension rejected
    bad_ext = client.post(
        "/api/video/upload",
        headers=admin_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    # Build a local MP4 test video from bus.jpg frames using OpenCV
    sample_frame = cv2.imread(str(SAMPLE_BUS_IMAGE))
    assert sample_frame is not None
    h, w = sample_frame.shape[:2]

    vid_path = tmp_path / "local_people_test.mp4"
    writer = cv2.VideoWriter(
        str(vid_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        10.0,
        (w, h),
    )
    for _ in range(9):
        writer.write(sample_frame)
    writer.release()

    with vid_path.open("rb") as f:
        upload_resp = client.post(
            "/api/video/upload",
            headers=admin_headers,
            files={"file": ("local_people_test.mp4", f, "video/mp4")},
        )
    assert upload_resp.status_code == 202
    job_id = upload_resp.json()["job"]["id"]

    worker = worker_mod.VideoProcessingWorker(detection_service=get_detection_service())
    job_record = db_session.query(VideoJob).filter(VideoJob.id == job_id).first()
    assert job_record is not None

    worker._execute_pipeline(db_session, job_record)
    db_session.refresh(job_record)

    assert job_record.status == "COMPLETED"
    assert job_record.total_frames == 9
    assert job_record.processed_frames == 3
    assert job_record.max_person_count == 4

    # Verify PERSON_DETECTED incident and evidence file were created
    incidents = db_session.query(Incident).filter(Incident.video_job_id == job_id).all()
    assert len(incidents) >= 1
    assert incidents[0].incident_type == "PERSON_DETECTED"
    assert incidents[0].evidence_path is not None
    evidence_file = tmp_path / "evidence" / Path(incidents[0].evidence_path).name
    assert evidence_file.exists()

    # Check API reflects completed job and parsed summary
    job_resp = client.get(f"/api/video/jobs/{job_id}", headers=admin_headers)
    assert job_resp.status_code == 200
    payload = job_resp.json()
    assert payload["status"] == "COMPLETED"
    assert payload["parsed_summary"]["max_person_count"] == 4


def test_corrupted_video_fails_safely(
    client, db_session, admin_headers, tmp_path: Path, monkeypatch
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(settings, "EVIDENCE_DIR", tmp_path / "evidence")
    monkeypatch.setattr(settings, "AUTO_PROCESS_UPLOADS", False)

    upload_resp = client.post(
        "/api/video/upload",
        headers=admin_headers,
        files={"file": ("corrupted.mp4", b"not-a-valid-mp4-stream", "video/mp4")},
    )
    assert upload_resp.status_code == 202
    job_id = upload_resp.json()["job"]["id"]

    worker = worker_mod.VideoProcessingWorker(detection_service=get_detection_service())
    job_record = db_session.query(VideoJob).filter(VideoJob.id == job_id).first()
    worker._execute_pipeline(db_session, job_record)
    db_session.refresh(job_record)

    assert job_record.status == "FAILED"
    assert job_record.error_message is not None
