"""Extended unit and integration tests for AI detection modules, alerts, and WebSocket."""

import json
from pathlib import Path
from types import SimpleNamespace
import cv2
import numpy as np
import pytest
import torch

import ai_worker.worker as worker_mod
from app.ai.fire_smoke_detection import FireSmokeDetector
from app.ai.person_detection import PersonDetector
from app.ai.violence_detection import BaseViolenceModelBackend, ViolenceDetector
from app.config import settings
from app.models.alert import Alert, AlertSeverity, AlertType
from app.models.incident import Incident
from app.models.video_job import VideoJob
from app.services.alert_service import AlertService
from app.services.detection_service import DetectionService
from app.utils.security import create_access_token


SAMPLE_BUS_IMAGE = Path(__file__).resolve().parent.parent / "models" / "bus.jpg"


class _FakeBoxes:
    def __init__(self, xyxy, conf, cls_ids):
        self.xyxy = torch.tensor(xyxy, dtype=torch.float32)
        self.conf = torch.tensor(conf, dtype=torch.float32)
        self.cls = torch.tensor(cls_ids, dtype=torch.int64)

    def __len__(self):
        return len(self.xyxy)


class _FakeYOLO:
    def __init__(self, names, detections):
        self.names = names
        self._detections = detections

    def predict(self, _frame, conf=0.5, device=0, verbose=False):
        filtered = [d for d in self._detections if d[1] >= conf]
        if not filtered:
            return [SimpleNamespace(boxes=None)]
        xyxy = [d[0] for d in filtered]
        confs = [d[1] for d in filtered]
        cls_ids = [d[2] for d in filtered]
        return [SimpleNamespace(boxes=_FakeBoxes(xyxy, confs, cls_ids))]


class _MockViolenceBackend(BaseViolenceModelBackend):
    def __init__(self, prob: float) -> None:
        self.prob = prob
        self.device_label = "cpu"
        self.device_name = "cpu"
        self.cuda_available = False

    def load(self, weights_path: Path) -> None:
        return None

    def predict_clip(self, clip_frames):
        return self.prob


def test_bytetrack_across_frames_and_reset_between_videos():
    assert SAMPLE_BUS_IMAGE.exists()
    frame = cv2.imread(str(SAMPLE_BUS_IMAGE))
    assert frame is not None

    detector = PersonDetector(device="auto")
    r1 = detector.detect_frame(frame, timestamp_seconds=0.0, use_tracking=True)
    r2 = detector.detect_frame(frame, timestamp_seconds=0.2, use_tracking=True)
    assert r1["status"] == "ok"
    assert r2["status"] == "ok"
    assert r1["person_count"] == 4
    assert r2["person_count"] == 4
    assert len(r1["track_ids"]) == 4
    assert r1["track_ids"] == r2["track_ids"]

    detector.reset_tracker()
    r3 = detector.detect_frame(frame, timestamp_seconds=0.0, use_tracking=True)
    assert r3["track_ids"] == [1, 2, 3, 4]


def test_corrupt_weights_report_model_load_failed(tmp_path: Path):
    corrupt_pt = tmp_path / "corrupt_weights.pt"
    corrupt_pt.write_bytes(b"not-a-valid-pytorch-checkpoint")

    person_det = PersonDetector(model_path=str(corrupt_pt))
    assert person_det.is_configured is False
    p_status = person_det.get_status()
    assert p_status["status"] == "model_load_failed"
    assert p_status["readiness"] == "MODEL_LOAD_FAILED"

    fs_det = FireSmokeDetector(model_path=str(corrupt_pt))
    assert fs_det.is_configured is False
    assert fs_det.get_status()["status"] == "model_load_failed"
    assert fs_det.get_fire_status()["status"] == "model_load_failed"
    assert fs_det.get_smoke_status()["status"] == "model_load_failed"

    v_det = ViolenceDetector(model_path=str(corrupt_pt))
    assert v_det.is_configured is False
    assert v_det.get_status()["status"] == "model_load_failed"
    assert v_det.get_status()["readiness"] == "MODEL_LOAD_FAILED"


def test_fire_only_model_does_not_enable_smoke_detection(tmp_path: Path, monkeypatch):
    dummy_pt = tmp_path / "fire_only.pt"
    dummy_pt.write_bytes(b"placeholder")

    import ultralytics  # type: ignore

    monkeypatch.setattr(
        ultralytics,
        "YOLO",
        lambda _path: _FakeYOLO(names={0: "fire"}, detections=[([10, 10, 80, 90], 0.88, 0)]),
    )

    det = FireSmokeDetector(model_path=str(dummy_pt), confidence_threshold=0.5)
    assert det.fire_configured is True
    assert det.smoke_configured is False
    assert det.get_fire_status()["status"] == "ready"
    assert det.get_smoke_status()["status"] == "model_not_configured"

    frame = np.zeros((120, 160, 3), dtype=np.uint8)
    res = det.detect_frame(frame, timestamp_seconds=1.5)
    assert res["status"] == "ok"
    assert res["fire_detected"] is True
    assert res["smoke_detected"] is False
    assert res["max_fire_confidence"] == pytest.approx(0.88, abs=1e-4)
    assert res["max_smoke_confidence"] is None
    assert len(res["detections"]) == 1
    assert res["detections"][0]["bbox"] == [10, 10, 80, 90]


def test_empty_and_invalid_frames_handled_safely(tmp_path: Path):
    det = PersonDetector()
    empty = np.array([], dtype=np.uint8)
    res_p = det.detect_frame(empty, timestamp_seconds=0.0)
    assert res_p["status"] == "error"
    assert res_p["person_count"] == 0

    dummy_pt = tmp_path / "v.pt"
    dummy_pt.write_bytes(b"ok")
    v_det = ViolenceDetector(
        model_path=str(dummy_pt),
        clip_length=4,
        backend=_MockViolenceBackend(0.85),
    )
    assert v_det.is_configured is True
    res_short = v_det.analyze_clip([np.zeros((64, 64, 3), dtype=np.uint8)] * 2)
    assert res_short["status"] == "insufficient_frames"

    res_bad_frame = v_det.analyze_clip(
        [np.zeros((64, 64, 3), dtype=np.uint8)] * 3 + [empty]
    )
    assert res_bad_frame["status"] == "error"
    assert res_bad_frame["is_violence"] is False


def test_mocked_fire_smoke_violence_pipeline_creates_incidents_and_alerts(
    client, db_session, admin_headers, tmp_path: Path, monkeypatch
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(settings, "EVIDENCE_DIR", tmp_path / "evidence")
    monkeypatch.setattr(settings, "AUTO_PROCESS_UPLOADS", False)
    monkeypatch.setattr(settings, "FRAME_SAMPLE_INTERVAL", 1)
    monkeypatch.setattr(settings, "VIOLENCE_CLIP_STRIDE", 1)

    fire_smoke_pt = tmp_path / "fire_smoke_mock.pt"
    fire_smoke_pt.write_bytes(b"placeholder")
    violence_pt = tmp_path / "violence_mock.pt"
    violence_pt.write_bytes(b"placeholder")

    import ultralytics  # type: ignore

    original_yolo = ultralytics.YOLO

    def _mock_yolo(path):
        if Path(path) == fire_smoke_pt:
            return _FakeYOLO(
                names={0: "fire", 1: "smoke"},
                detections=[
                    ([20, 20, 100, 120], 0.91, 0),
                    ([110, 30, 200, 140], 0.77, 1),
                ],
            )
        return original_yolo(path)

    monkeypatch.setattr(ultralytics, "YOLO", _mock_yolo)

    svc = DetectionService()
    svc.fire_smoke_detector = FireSmokeDetector(
        model_path=str(fire_smoke_pt), confidence_threshold=0.5
    )
    svc.violence_detector = ViolenceDetector(
        model_path=str(violence_pt),
        clip_length=4,
        confidence_threshold=0.70,
        backend=_MockViolenceBackend(0.92),
    )

    assert svc.fire_smoke_detector.fire_configured is True
    assert svc.fire_smoke_detector.smoke_configured is True
    assert svc.violence_detector.is_configured is True

    # Create a short 6-frame MP4
    vid_path = tmp_path / "mock_threat_test.mp4"
    writer = cv2.VideoWriter(
        str(vid_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (240, 180)
    )
    for _ in range(6):
        writer.write(np.full((180, 240, 3), 64, dtype=np.uint8))
    writer.release()

    with vid_path.open("rb") as f:
        resp = client.post(
            "/api/video/upload",
            headers=admin_headers,
            files={"file": ("mock_threat_test.mp4", f, "video/mp4")},
        )
    assert resp.status_code == 202
    job_id = resp.json()["job"]["id"]

    job_record = db_session.query(VideoJob).filter(VideoJob.id == job_id).first()
    worker = worker_mod.VideoProcessingWorker(detection_service=svc)
    worker._execute_pipeline(db_session, job_record)
    db_session.refresh(job_record)

    assert job_record.status == "COMPLETED"
    summary = json.loads(job_record.summary_json)
    assert summary["fire_detections_count"] == 6
    assert summary["smoke_detections_count"] == 6
    assert summary["violence_detections_count"] == 3
    assert summary["annotated_video_path"] is not None
    annotated_file = tmp_path / "evidence" / Path(summary["annotated_video_path"]).name
    assert annotated_file.exists() and annotated_file.stat().st_size > 0

    incidents = db_session.query(Incident).filter(Incident.video_job_id == job_id).all()
    types = {inc.incident_type for inc in incidents}
    assert {"FIRE", "SMOKE", "VIOLENCE"}.issubset(types)

    fire_inc = next(inc for inc in incidents if inc.incident_type == "FIRE")
    assert fire_inc.bounding_box == "[20, 20, 100, 120]"
    assert fire_inc.confidence_score == pytest.approx(0.91, abs=1e-4)

    alerts = db_session.query(Alert).all()
    alert_types = {a.alert_type for a in alerts}
    assert {"FIRE", "SMOKE", "VIOLENCE"}.issubset(alert_types)


def test_model_readiness_endpoint_and_alert_deduplication(
    client, db_session, admin_headers, citizen_headers
):
    # Citizen forbidden from /api/video/models/status
    cit_resp = client.get("/api/video/models/status", headers=citizen_headers)
    assert cit_resp.status_code == 403

    resp = client.get("/api/video/models/status", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    for key in (
        "person_detection",
        "crowd_detection",
        "fire_detection",
        "smoke_detection",
        "fire_smoke_detection",
        "violence_detection",
    ):
        assert key in data
        assert "status" in data[key]
        assert "readiness" in data[key]
        assert "device" in data[key]
        assert "cuda_available" in data[key]

    assert data["person_detection"]["status"] == "ready"
    assert data["crowd_detection"]["status"] == "ready"
    assert data["fire_detection"]["status"] == "model_not_configured"
    assert data["smoke_detection"]["status"] == "model_not_configured"
    assert data["violence_detection"]["status"] == "model_not_configured"

    # Cooldown deduplication in AlertService
    a1 = AlertService.create_alert(
        db_session,
        alert_type=AlertType.FIRE,
        severity=AlertSeverity.CRITICAL,
        message="First fire alert",
        broadcast=False,
    )
    a2 = AlertService.create_alert(
        db_session,
        alert_type=AlertType.FIRE,
        severity=AlertSeverity.CRITICAL,
        message="Duplicate within cooldown",
        broadcast=False,
    )
    assert a1 is not None
    assert a2 is None


def test_websocket_alerts_auth_and_ping_pong(client, db_session, admin_user, citizen_user):
    admin_token = create_access_token(subject=str(admin_user.id), role=admin_user.role)
    citizen_token = create_access_token(subject=str(citizen_user.id), role=citizen_user.role)

    # Citizen role rejected by WebSocket
    with pytest.raises(Exception):
        with client.websocket_connect(f"/ws/alerts?token={citizen_token}"):
            pass

    # Admin connects cleanly, receives connected banner, exchanges ping/pong, and receives broadcast alert
    with client.websocket_connect(f"/ws/alerts?token={admin_token}") as ws:
        banner = ws.receive_json()
        assert banner["event"] == "connected"
        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["event"] == "pong"

        alert = AlertService.create_alert(
            db_session,
            alert_type=AlertType.HIGH_CROWD_DENSITY,
            severity=AlertSeverity.HIGH,
            message="Live WS broadcast test",
            broadcast=True,
        )
        assert alert is not None
        pushed = ws.receive_json()
        assert pushed["event"] == "new_alert"
        assert pushed["data"]["message"] == "Live WS broadcast test"
