"""Module 1: Person Detection & Tracking using Ultralytics YOLO11 and ByteTrack."""

from contextlib import nullcontext
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import cv2
import numpy as np

from app.config import settings
from app.utils.file_handler import save_evidence_image

logger = logging.getLogger(__name__)

PERSON_CLASS_ID = 0


class PersonDetector:
    """YOLO11 person detector with GPU/CPU device selection, ByteTrack, and safe fallback."""

    def __init__(
        self,
        model_path: Optional[str] = None,
        confidence_threshold: Optional[float] = None,
        enable_bytetrack: Optional[bool] = None,
        device: Optional[Union[str, int]] = None,
    ) -> None:
        raw_path = model_path if model_path is not None else settings.PERSON_MODEL_PATH
        self.model_path: Path = (
            settings.resolve_model_path(raw_path) if raw_path else Path("")
        )
        self.confidence_threshold = (
            confidence_threshold
            if confidence_threshold is not None
            else settings.PERSON_CONFIDENCE_THRESHOLD
        )
        self.enable_bytetrack = (
            enable_bytetrack
            if enable_bytetrack is not None
            else settings.ENABLE_BYTETRACK
        )
        self.requested_device = device if device is not None else settings.YOLO_DEVICE
        self.device: Union[int, str] = "cpu"
        self.device_name: str = "cpu"
        self._torch: Any = None
        self._model: Any = None
        self._load_error: Optional[str] = None
        self._model_loaded: bool = False
        self._load_failed: bool = False
        self._load_model()

    def _resolve_device(self, torch_mod: Any) -> Union[int, str]:
        """Select GPU (device=0) when CUDA is available, otherwise fall back to CPU."""
        cuda_available = bool(torch_mod.cuda.is_available())
        req = str(self.requested_device).strip().lower() if self.requested_device is not None else "auto"

        if req == "cpu":
            self.device_name = "cpu"
            return "cpu"

        if req in ("auto", "", "gpu", "cuda", "cuda:0", "0"):
            if cuda_available:
                try:
                    self.device_name = str(torch_mod.cuda.get_device_name(0))
                except Exception:
                    self.device_name = "cuda:0"
                return 0
            if req not in ("auto", ""):
                logger.warning(
                    "Requested GPU device '%s' but CUDA is unavailable; falling back to CPU.",
                    self.requested_device,
                )
            self.device_name = "cpu"
            return "cpu"

        if req.isdigit():
            idx = int(req)
            if cuda_available and idx < torch_mod.cuda.device_count():
                try:
                    self.device_name = str(torch_mod.cuda.get_device_name(idx))
                except Exception:
                    self.device_name = f"cuda:{idx}"
                return idx
            logger.warning(
                "Requested CUDA device '%s' is unavailable; falling back to CPU.",
                self.requested_device,
            )
            self.device_name = "cpu"
            return "cpu"

        self.device_name = "cpu"
        return "cpu"

    def _load_model(self) -> None:
        if not str(self.model_path).strip() or not self.model_path.exists() or not self.model_path.is_file():
            self._load_error = (
                f"YOLO11 weights not found at '{self.model_path}'. "
                "Place yolo11n.pt (or custom YOLO11 weights) at PERSON_MODEL_PATH."
            )
            logger.warning(self._load_error)
            return

        try:
            import torch  # type: ignore
            from ultralytics import YOLO  # type: ignore

            self._torch = torch
            self.device = self._resolve_device(torch)
            self._model = YOLO(str(self.model_path))
            self._model_loaded = True
            self._load_error = None
            logger.info(
                "Loaded YOLO11 person detection model from %s (device=%s, %s)",
                self.model_path,
                self.device,
                self.device_name,
            )
        except ImportError:
            self._load_failed = True
            self._load_error = (
                "Ultralytics/PyTorch packages are not installed. Install 'ultralytics' and 'torch' "
                "to enable YOLO11 person detection."
            )
            logger.warning(self._load_error)
        except Exception as exc:
            self._load_failed = True
            self._load_error = f"Failed to load YOLO11 weights from '{self.model_path.name}': {exc}"
            logger.exception(self._load_error)

    @property
    def is_configured(self) -> bool:
        return self._model_loaded and self._model is not None

    def reset_tracker(self) -> None:
        """Reset ByteTrack internal state between distinct video files."""
        if not self.is_configured:
            return
        predictor = getattr(self._model, "predictor", None)
        trackers = getattr(predictor, "trackers", None) if predictor is not None else None
        if trackers:
            for tracker in trackers:
                reset_fn = getattr(tracker, "reset", None)
                if callable(reset_fn):
                    reset_fn()

    def get_status(self) -> Dict[str, Any]:
        if self.is_configured:
            status_val = "ready"
            readiness = "READY"
        elif self._load_failed:
            status_val = "model_load_failed"
            readiness = "MODEL_LOAD_FAILED"
        else:
            status_val = "model_not_configured"
            readiness = "MODEL_NOT_CONFIGURED"

        return {
            "module": "person_detection",
            "model_name": self.model_path.name if str(self.model_path).strip() else "yolo11n.pt",
            "model_configured": self.is_configured,
            "loaded": self._model_loaded,
            "model_path": settings.format_model_path_for_status(self.model_path),
            "device": self.device,
            "device_name": self.device_name,
            "cuda_available": bool(self._torch.cuda.is_available()) if self._torch is not None else False,
            "bytetrack_enabled": self.enable_bytetrack,
            "confidence_threshold": self.confidence_threshold,
            "status": status_val,
            "readiness": readiness,
            "detail": self._load_error or f"YOLO11 person detector ready on {self.device_name}.",
        }

    def detect_frame(
        self,
        frame: np.ndarray,
        timestamp_seconds: float = 0.0,
        use_tracking: bool = True,
        draw_boxes: bool = True,
    ) -> Dict[str, Any]:
        """Run person detection (COCO class 0 only) and optional ByteTrack on a BGR frame."""
        if not self.is_configured:
            return {
                "status": "model_not_configured",
                "model_configured": False,
                "device": self.device,
                "device_name": self.device_name,
                "timestamp_seconds": round(timestamp_seconds, 3),
                "person_count": 0,
                "track_ids": [],
                "detections": [],
                "annotated_frame": frame,
                "message": self._load_error,
            }

        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            return {
                "status": "error",
                "model_configured": True,
                "device": self.device,
                "device_name": self.device_name,
                "timestamp_seconds": round(timestamp_seconds, 3),
                "person_count": 0,
                "track_ids": [],
                "detections": [],
                "annotated_frame": frame,
                "message": "Invalid or empty video frame.",
            }

        detections: List[Dict[str, Any]] = []
        track_ids: List[int] = []
        annotated = frame

        inference_ctx = (
            self._torch.inference_mode()
            if self._torch is not None and hasattr(self._torch, "inference_mode")
            else nullcontext()
        )

        try:
            with inference_ctx:
                if use_tracking and self.enable_bytetrack:
                    try:
                        results = self._model.track(
                            frame,
                            persist=True,
                            classes=[PERSON_CLASS_ID],
                            conf=self.confidence_threshold,
                            device=self.device,
                            tracker="bytetrack.yaml",
                            verbose=False,
                        )
                    except Exception as track_exc:
                        logger.debug(
                            "ByteTrack unavailable (%s); falling back to YOLO11 predict.",
                            track_exc,
                        )
                        results = self._model.predict(
                            frame,
                            classes=[PERSON_CLASS_ID],
                            conf=self.confidence_threshold,
                            device=self.device,
                            verbose=False,
                        )
                else:
                    results = self._model.predict(
                        frame,
                        classes=[PERSON_CLASS_ID],
                        conf=self.confidence_threshold,
                        device=self.device,
                        verbose=False,
                    )

            if results and len(results) > 0:
                boxes = results[0].boxes
                if boxes is not None and len(boxes) > 0:
                    xyxy_list = boxes.xyxy.cpu().numpy().tolist()
                    conf_list = boxes.conf.cpu().numpy().tolist()
                    cls_list = (
                        boxes.cls.int().cpu().tolist()
                        if getattr(boxes, "cls", None) is not None
                        else [PERSON_CLASS_ID] * len(xyxy_list)
                    )
                    id_list = (
                        boxes.id.int().cpu().tolist()
                        if getattr(boxes, "id", None) is not None
                        else [None] * len(xyxy_list)
                    )

                    if draw_boxes:
                        annotated = frame.copy()

                    for bbox, conf, cls_id, tid in zip(xyxy_list, conf_list, cls_list, id_list):
                        # Defense-in-depth: strictly report COCO class 0 (person) only
                        if int(cls_id) != PERSON_CLASS_ID:
                            continue

                        x1, y1, x2, y2 = [int(round(coord)) for coord in bbox]
                        conf_val = round(float(conf), 4)
                        track_id = int(tid) if tid is not None else None
                        if track_id is not None:
                            track_ids.append(track_id)

                        detections.append(
                            {
                                "class_id": PERSON_CLASS_ID,
                                "label": "person",
                                "confidence": conf_val,
                                "bbox": [x1, y1, x2, y2],
                                "track_id": track_id,
                                "timestamp_seconds": round(timestamp_seconds, 3),
                            }
                        )

                        if draw_boxes:
                            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 210, 90), 2)
                            tag = (
                                f"Person #{track_id} {conf_val:.2f}"
                                if track_id is not None
                                else f"Person {conf_val:.2f}"
                            )
                            cv2.putText(
                                annotated,
                                tag,
                                (x1, max(18, y1 - 8)),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.55,
                                (0, 210, 90),
                                2,
                                cv2.LINE_AA,
                            )

            return {
                "status": "ok",
                "model_configured": True,
                "device": self.device,
                "device_name": self.device_name,
                "timestamp_seconds": round(timestamp_seconds, 3),
                "person_count": len(detections),
                "track_ids": track_ids,
                "detections": detections,
                "annotated_frame": annotated,
                "message": "Person detection completed.",
            }
        except Exception as exc:
            logger.exception("Person detection error at %.2fs: %s", timestamp_seconds, exc)
            return {
                "status": "error",
                "model_configured": True,
                "device": self.device,
                "device_name": self.device_name,
                "timestamp_seconds": round(timestamp_seconds, 3),
                "person_count": 0,
                "track_ids": [],
                "detections": [],
                "annotated_frame": frame,
                "message": f"Person detection inference failed: {exc}",
            }

    def save_detection_evidence(
        self, annotated_frame: np.ndarray, prefix: str = "person"
    ) -> Optional[str]:
        """Persist an annotated person-detection frame to the evidence folder."""
        return save_evidence_image(annotated_frame, prefix=prefix)
