"""Module 4 & 5: Dedicated Fire and Smoke Detection using trained YOLO weights."""

from contextlib import nullcontext
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import cv2
import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)


def _has_fire_label(name: str) -> bool:
    lower = name.lower()
    return "fire" in lower or "flame" in lower


def _has_smoke_label(name: str) -> bool:
    return "smoke" in name.lower()


class _ModelSlot:
    """Holds one loaded YOLO model and its resolved metadata."""

    def __init__(self, role: str, raw_path: Optional[str]) -> None:
        self.role = role  # "fire_smoke" | "fire" | "smoke"
        self.model_path: Optional[Path] = (
            settings.resolve_model_path(raw_path) if raw_path and str(raw_path).strip() else None
        )
        self.model: Any = None
        self.loaded: bool = False
        self.load_failed: bool = False
        self.error: Optional[str] = None
        self.class_names: List[str] = []
        self.supports_fire: bool = False
        self.supports_smoke: bool = False


class FireSmokeDetector:
    """Custom YOLO fire & smoke detector with separate fire/smoke readiness tracking.

    Does NOT fall back to COCO pretrained weights or color heuristics, because standard
    COCO classes do not include fire or smoke.
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        confidence_threshold: Optional[float] = None,
        fire_model_path: Optional[str] = None,
        smoke_model_path: Optional[str] = None,
        device: Optional[Union[str, int]] = None,
    ) -> None:
        raw_combined = model_path if model_path is not None else settings.FIRE_SMOKE_MODEL_PATH
        raw_fire = fire_model_path if fire_model_path is not None else settings.FIRE_MODEL_PATH
        raw_smoke = smoke_model_path if smoke_model_path is not None else settings.SMOKE_MODEL_PATH

        # If caller explicitly passed model_path="" (e.g., tests), treat combined/default as unconfigured
        if model_path is not None and not str(model_path).strip():
            raw_fire = fire_model_path or ""
            raw_smoke = smoke_model_path or ""

        self.confidence_threshold = (
            confidence_threshold
            if confidence_threshold is not None
            else settings.FIRE_SMOKE_CONFIDENCE_THRESHOLD
        )
        self.requested_device = device if device is not None else settings.YOLO_DEVICE
        self.device: Union[int, str] = "cpu"
        self.device_name: str = "cpu"
        self._torch: Any = None

        self._combined_slot = _ModelSlot("fire_smoke", raw_combined)
        self._fire_slot = _ModelSlot("fire", raw_fire)
        self._smoke_slot = _ModelSlot("smoke", raw_smoke)

        # Preserve .model_path attribute for backwards compatibility
        self.model_path: Optional[Path] = (
            self._combined_slot.model_path
            or self._fire_slot.model_path
            or self._smoke_slot.model_path
        )

        self._init_device()
        self._load_models()

    def _init_device(self) -> None:
        try:
            import torch  # type: ignore

            self._torch = torch
            self.device = self._resolve_device(torch)
        except ImportError:
            self._torch = None
            self.device = "cpu"
            self.device_name = "cpu"

    def _resolve_device(self, torch_mod: Any) -> Union[int, str]:
        cuda_available = bool(torch_mod.cuda.is_available())
        req = (
            str(self.requested_device).strip().lower()
            if self.requested_device is not None
            else "auto"
        )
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
        self.device_name = "cpu"
        return "cpu"

    def _load_slot(self, slot: _ModelSlot, require_fire: bool, require_smoke: bool) -> None:
        if slot.model_path is None or not str(slot.model_path).strip():
            return

        if not slot.model_path.exists() or not slot.model_path.is_file():
            slot.error = (
                f"Custom {slot.role} weights not found at "
                f"'{settings.format_model_path_for_status(slot.model_path)}'. "
                "Model marked as not configured."
            )
            logger.warning(slot.error)
            return

        try:
            from ultralytics import YOLO  # type: ignore

            model = YOLO(str(slot.model_path))
            names = getattr(model, "names", {}) or {}
            raw_list = (
                [str(v) for v in names.values()]
                if isinstance(names, dict)
                else [str(v) for v in names]
            )
            slot.class_names = raw_list
            slot.supports_fire = any(_has_fire_label(n) for n in raw_list)
            slot.supports_smoke = any(_has_smoke_label(n) for n in raw_list)

            valid = (
                (require_fire and slot.supports_fire)
                or (require_smoke and slot.supports_smoke)
            )
            if not valid:
                slot.load_failed = True
                slot.error = (
                    f"Weights '{slot.model_path.name}' do not expose expected {slot.role} "
                    f"class labels (found classes: {sorted(raw_list)}). Refusing to run invalid weights."
                )
                logger.warning(slot.error)
                return

            slot.model = model
            slot.loaded = True
            slot.error = None
            logger.info(
                "Loaded %s YOLO model from %s on %s (classes=%s)",
                slot.role,
                slot.model_path.name,
                self.device_name,
                raw_list,
            )
        except ImportError:
            slot.load_failed = True
            slot.error = (
                "Ultralytics/PyTorch packages are not installed. Install 'ultralytics' and 'torch' "
                "to run fire/smoke detection."
            )
            logger.warning(slot.error)
        except Exception as exc:
            slot.load_failed = True
            slot.error = f"Failed to load {slot.role} weights '{slot.model_path.name}': {exc}"
            logger.exception(slot.error)

    def _load_models(self) -> None:
        self._load_slot(self._combined_slot, require_fire=True, require_smoke=True)
        self._load_slot(self._fire_slot, require_fire=True, require_smoke=False)
        self._load_slot(self._smoke_slot, require_fire=False, require_smoke=True)

        if not self.is_configured:
            first_err = (
                self._combined_slot.error
                or self._fire_slot.error
                or self._smoke_slot.error
            )
            self._load_error = first_err or (
                "Fire/smoke detection weights not configured (FIRE_SMOKE_MODEL_PATH / "
                "FIRE_MODEL_PATH / SMOKE_MODEL_PATH are empty). Standard COCO YOLO weights "
                "are intentionally not used for fire/smoke detection."
            )
            logger.info(self._load_error)
        else:
            self._load_error = None

    @property
    def fire_configured(self) -> bool:
        return (self._fire_slot.loaded and self._fire_slot.supports_fire) or (
            self._combined_slot.loaded and self._combined_slot.supports_fire
        )

    @property
    def smoke_configured(self) -> bool:
        return (self._smoke_slot.loaded and self._smoke_slot.supports_smoke) or (
            self._combined_slot.loaded and self._combined_slot.supports_smoke
        )

    @property
    def is_configured(self) -> bool:
        return self.fire_configured or self.smoke_configured

    def _slot_status(self, category: str) -> Dict[str, Any]:
        if category == "fire":
            primary = self._fire_slot if self._fire_slot.model_path else self._combined_slot
            ready = self.fire_configured
            role_label = "Fire Detection"
            env_hint = "FIRE_MODEL_PATH or FIRE_SMOKE_MODEL_PATH"
        else:
            primary = self._smoke_slot if self._smoke_slot.model_path else self._combined_slot
            ready = self.smoke_configured
            role_label = "Smoke Detection"
            env_hint = "SMOKE_MODEL_PATH or FIRE_SMOKE_MODEL_PATH"

        load_failed = primary.load_failed or (
            self._combined_slot.load_failed and not primary.loaded
        )

        if ready:
            status_val = "ready"
            readiness = "READY"
            active_slot = (
                primary
                if primary.loaded
                else self._combined_slot
            )
            detail = (
                f"{role_label} model ready on {self.device_name} "
                f"(classes: {active_slot.class_names})."
            )
            model_name = active_slot.model_path.name if active_slot.model_path else None
            model_path_str = settings.format_model_path_for_status(active_slot.model_path)
            classes = active_slot.class_names
        elif load_failed:
            status_val = "model_load_failed"
            readiness = "MODEL_LOAD_FAILED"
            detail = primary.error or self._combined_slot.error or f"{role_label} model failed to load."
            model_name = primary.model_path.name if primary.model_path else None
            model_path_str = settings.format_model_path_for_status(primary.model_path)
            classes = []
        else:
            status_val = "model_not_configured"
            readiness = "MODEL_NOT_CONFIGURED"
            if self._combined_slot.loaded and not ready:
                detail = (
                    f"Combined model '{self._combined_slot.model_path.name}' does not provide "
                    f"'{category}' class labels. Configure dedicated {env_hint}."
                )
            else:
                detail = (
                    primary.error
                    or f"{role_label} weights not configured ({env_hint} is empty). "
                    "Standard COCO YOLO weights are not used."
                )
            model_name = primary.model_path.name if primary.model_path else None
            model_path_str = settings.format_model_path_for_status(primary.model_path)
            classes = []

        return {
            "module": f"{category}_detection",
            "model_name": model_name,
            "model_configured": ready,
            "loaded": ready,
            "model_path": model_path_str,
            "device": self.device,
            "device_name": self.device_name,
            "cuda_available": bool(self._torch.cuda.is_available()) if self._torch is not None else False,
            "confidence_threshold": self.confidence_threshold,
            "classes": classes,
            "status": status_val,
            "readiness": readiness,
            "detail": detail,
        }

    def get_fire_status(self) -> Dict[str, Any]:
        return self._slot_status("fire")

    def get_smoke_status(self) -> Dict[str, Any]:
        return self._slot_status("smoke")

    def get_status(self) -> Dict[str, Any]:
        any_load_failed = (
            self._combined_slot.load_failed
            or self._fire_slot.load_failed
            or self._smoke_slot.load_failed
        )
        if self.is_configured:
            status_val = "ready"
            readiness = "READY"
        elif any_load_failed:
            status_val = "model_load_failed"
            readiness = "MODEL_LOAD_FAILED"
        else:
            status_val = "model_not_configured"
            readiness = "MODEL_NOT_CONFIGURED"

        active_path = (
            self._combined_slot.model_path
            or self._fire_slot.model_path
            or self._smoke_slot.model_path
        )
        return {
            "module": "fire_smoke_detection",
            "model_name": active_path.name if active_path else None,
            "model_configured": self.is_configured,
            "loaded": self.is_configured,
            "fire_configured": self.fire_configured,
            "smoke_configured": self.smoke_configured,
            "model_path": settings.format_model_path_for_status(active_path),
            "device": self.device,
            "device_name": self.device_name,
            "cuda_available": bool(self._torch.cuda.is_available()) if self._torch is not None else False,
            "confidence_threshold": self.confidence_threshold,
            "status": status_val,
            "readiness": readiness,
            "detail": self._load_error
            or (
                f"Fire/smoke YOLO detector ready on {self.device_name} "
                f"(fire={self.fire_configured}, smoke={self.smoke_configured})."
            ),
        }

    def _predict_slot(
        self,
        slot: _ModelSlot,
        frame: np.ndarray,
        timestamp_seconds: float,
        allowed_categories: Tuple[str, ...],
    ) -> List[Dict[str, Any]]:
        detections: List[Dict[str, Any]] = []
        if not slot.loaded or slot.model is None:
            return detections

        results = slot.model.predict(
            frame,
            conf=self.confidence_threshold,
            device=self.device,
            verbose=False,
        )
        names = getattr(slot.model, "names", {}) or {}
        if results and len(results) > 0:
            boxes = results[0].boxes
            if boxes is not None and len(boxes) > 0:
                xyxy_list = boxes.xyxy.cpu().numpy().tolist()
                conf_list = boxes.conf.cpu().numpy().tolist()
                cls_list = boxes.cls.int().cpu().tolist()

                for bbox, conf, cls_idx in zip(xyxy_list, conf_list, cls_list):
                    raw_label = (
                        names.get(cls_idx, str(cls_idx))
                        if isinstance(names, dict)
                        else str(cls_idx)
                    )
                    label_str = str(raw_label)
                    if _has_fire_label(label_str):
                        category = "fire"
                    elif _has_smoke_label(label_str):
                        category = "smoke"
                    else:
                        continue

                    if category not in allowed_categories:
                        continue

                    x1, y1, x2, y2 = [int(round(c)) for c in bbox]
                    detections.append(
                        {
                            "label": category,
                            "raw_label": label_str,
                            "confidence": round(float(conf), 4),
                            "bbox": [x1, y1, x2, y2],
                            "timestamp_seconds": round(timestamp_seconds, 3),
                        }
                    )
        return detections

    def detect_frame(
        self,
        frame: np.ndarray,
        timestamp_seconds: float = 0.0,
        draw_boxes: bool = True,
    ) -> Dict[str, Any]:
        """Run fire & smoke detection on a single BGR frame."""
        if not self.is_configured:
            return {
                "status": "model_not_configured",
                "model_configured": False,
                "device": self.device,
                "device_name": self.device_name,
                "fire_detected": False,
                "smoke_detected": False,
                "max_fire_confidence": None,
                "max_smoke_confidence": None,
                "detections": [],
                "annotated_frame": frame,
                "timestamp_seconds": round(timestamp_seconds, 3),
                "message": self._load_error,
            }

        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            return {
                "status": "error",
                "model_configured": True,
                "device": self.device,
                "device_name": self.device_name,
                "fire_detected": False,
                "smoke_detected": False,
                "max_fire_confidence": None,
                "max_smoke_confidence": None,
                "detections": [],
                "annotated_frame": frame,
                "timestamp_seconds": round(timestamp_seconds, 3),
                "message": "Invalid or empty video frame.",
            }

        annotated = frame.copy() if draw_boxes else frame
        detections: List[Dict[str, Any]] = []
        inference_ctx = (
            self._torch.inference_mode()
            if self._torch is not None and hasattr(self._torch, "inference_mode")
            else nullcontext()
        )

        try:
            with inference_ctx:
                if self._fire_slot.loaded:
                    detections.extend(
                        self._predict_slot(self._fire_slot, frame, timestamp_seconds, ("fire",))
                    )
                if self._smoke_slot.loaded:
                    detections.extend(
                        self._predict_slot(self._smoke_slot, frame, timestamp_seconds, ("smoke",))
                    )
                if self._combined_slot.loaded:
                    allowed = []
                    if not self._fire_slot.loaded:
                        allowed.append("fire")
                    if not self._smoke_slot.loaded:
                        allowed.append("smoke")
                    if allowed:
                        detections.extend(
                            self._predict_slot(
                                self._combined_slot, frame, timestamp_seconds, tuple(allowed)
                            )
                        )

            max_fire_conf: Optional[float] = None
            max_smoke_conf: Optional[float] = None

            for det in detections:
                category = det["label"]
                conf_val = det["confidence"]
                x1, y1, x2, y2 = det["bbox"]
                if category == "fire":
                    max_fire_conf = max(max_fire_conf or 0.0, conf_val)
                    color = (0, 60, 255)
                else:
                    max_smoke_conf = max(max_smoke_conf or 0.0, conf_val)
                    color = (180, 180, 180)

                if draw_boxes:
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                    cv2.putText(
                        annotated,
                        f"{category.upper()} {conf_val:.2f}",
                        (x1, max(18, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        color,
                        2,
                        cv2.LINE_AA,
                    )

            return {
                "status": "ok",
                "model_configured": True,
                "device": self.device,
                "device_name": self.device_name,
                "fire_detected": max_fire_conf is not None,
                "smoke_detected": max_smoke_conf is not None,
                "max_fire_confidence": max_fire_conf,
                "max_smoke_confidence": max_smoke_conf,
                "detections": detections,
                "annotated_frame": annotated,
                "timestamp_seconds": round(timestamp_seconds, 3),
                "message": "Fire/smoke inference completed.",
            }
        except Exception as exc:
            logger.exception("Fire/smoke inference failed: %s", exc)
            return {
                "status": "error",
                "model_configured": True,
                "device": self.device,
                "device_name": self.device_name,
                "fire_detected": False,
                "smoke_detected": False,
                "max_fire_confidence": None,
                "max_smoke_confidence": None,
                "detections": [],
                "annotated_frame": frame,
                "timestamp_seconds": round(timestamp_seconds, 3),
                "message": f"Fire/smoke inference failed: {exc}",
            }
