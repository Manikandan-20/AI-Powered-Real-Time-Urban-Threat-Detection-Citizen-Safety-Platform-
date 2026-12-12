"""Module 2: Temporal Violence Detection integration interface (R3D-18 / SlowFast)."""

from abc import ABC, abstractmethod
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import cv2
import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)


class BaseViolenceModelBackend(ABC):
    """Abstract interface for temporal clip-based action/violence recognition models."""

    @abstractmethod
    def load(self, weights_path: Path) -> None:
        """Load model weights from disk."""

    @abstractmethod
    def predict_clip(self, clip_frames: List[np.ndarray]) -> float:
        """Return probability [0.0, 1.0] that the temporal clip depicts violence."""


class TorchVideoViolenceBackend(BaseViolenceModelBackend):
    """PyTorch R3D-18 / SlowFast integration backend for temporal clip classification."""

    def __init__(
        self,
        architecture: str = "r3d_18",
        requested_device: Optional[Union[str, int]] = None,
    ) -> None:
        self.architecture = architecture.lower().strip()
        self.requested_device = (
            requested_device if requested_device is not None else settings.YOLO_DEVICE
        )
        self.model: Any = None
        self.device: Any = None
        self.device_label: str = "cpu"
        self.device_name: str = "cpu"
        self.cuda_available: bool = False
        self._init_device_info()

    def _init_device_info(self) -> None:
        try:
            import torch  # type: ignore

            self.cuda_available = bool(torch.cuda.is_available())
            self.device = self._resolve_torch_device(torch)
        except ImportError:
            self.cuda_available = False
            self.device = None
            self.device_label = "cpu"
            self.device_name = "cpu"

    def _resolve_torch_device(self, torch_mod: Any) -> Any:
        cuda_ok = bool(torch_mod.cuda.is_available())
        req = (
            str(self.requested_device).strip().lower()
            if self.requested_device is not None
            else "auto"
        )
        if req == "cpu":
            self.device_label = "cpu"
            self.device_name = "cpu"
            return torch_mod.device("cpu")
        if req in ("auto", "", "gpu", "cuda", "cuda:0", "0"):
            if cuda_ok:
                self.device_label = "cuda:0"
                try:
                    self.device_name = str(torch_mod.cuda.get_device_name(0))
                except Exception:
                    self.device_name = "cuda:0"
                return torch_mod.device("cuda:0")
            self.device_label = "cpu"
            self.device_name = "cpu"
            return torch_mod.device("cpu")
        if req.isdigit():
            idx = int(req)
            if cuda_ok and idx < torch_mod.cuda.device_count():
                self.device_label = f"cuda:{idx}"
                try:
                    self.device_name = str(torch_mod.cuda.get_device_name(idx))
                except Exception:
                    self.device_name = f"cuda:{idx}"
                return torch_mod.device(f"cuda:{idx}")
        self.device_label = "cpu"
        self.device_name = "cpu"
        return torch_mod.device("cpu")

    def load(self, weights_path: Path) -> None:
        import torch  # type: ignore
        import torchvision.models.video as video_models  # type: ignore

        self.cuda_available = bool(torch.cuda.is_available())
        self.device = self._resolve_torch_device(torch)

        if self.architecture == "r3d_18":
            model = video_models.r3d_18(weights=None)
            in_features = model.fc.in_features
            model.fc = torch.nn.Linear(in_features, 2)  # [non_violence, violence]
        elif self.architecture == "slowfast":
            # Support loading a custom SlowFast checkpoint serialized via torch.save/TorchScript
            model = torch.jit.load(str(weights_path), map_location=self.device)
            model.eval()
            self.model = model
            return
        else:
            raise ValueError(
                f"Unsupported violence architecture '{self.architecture}'. Use 'r3d_18' or 'slowfast'."
            )

        checkpoint = torch.load(str(weights_path), map_location=self.device, weights_only=True)
        state_dict = checkpoint.get("state_dict", checkpoint) if isinstance(checkpoint, dict) else checkpoint
        model.load_state_dict(state_dict)
        model.to(self.device)
        model.eval()
        self.model = model

    def predict_clip(self, clip_frames: List[np.ndarray]) -> float:
        import torch  # type: ignore

        if self.model is None:
            raise RuntimeError("Violence model is not loaded.")

        target_size = (112, 112) if self.architecture == "r3d_18" else (224, 224)
        processed = []
        mean = np.array([0.43216, 0.394666, 0.37645], dtype=np.float32)
        std = np.array([0.22803, 0.22145, 0.216989], dtype=np.float32)
        for frame in clip_frames:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            resized = cv2.resize(rgb, target_size)
            tensor_frame = resized.astype(np.float32) / 255.0
            tensor_frame = (tensor_frame - mean) / std
            processed.append(tensor_frame)

        # Shape: (T, H, W, C) -> (1, C, T, H, W)
        clip_arr = np.stack(processed, axis=0)
        clip_arr = np.transpose(clip_arr, (3, 0, 1, 2))
        clip_tensor = torch.from_numpy(clip_arr).unsqueeze(0).to(self.device)

        with torch.inference_mode():
            logits = self.model(clip_tensor)
            probs = torch.softmax(logits, dim=1)
            violence_prob = float(probs[0, 1].item())
        return max(0.0, min(1.0, violence_prob))


class ViolenceDetector:
    """Temporal clip violence detector.

    Requires explicitly trained/configured weights; never synthesizes false violence alerts
    from generic motion or missing weights.
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        architecture: Optional[str] = None,
        clip_length: Optional[int] = None,
        confidence_threshold: Optional[float] = None,
        backend: Optional[BaseViolenceModelBackend] = None,
        device: Optional[Union[str, int]] = None,
    ) -> None:
        raw_path = model_path if model_path is not None else settings.VIOLENCE_MODEL_PATH
        self.model_path = (
            settings.resolve_model_path(raw_path)
            if raw_path and str(raw_path).strip()
            else None
        )
        self.architecture = architecture or settings.VIOLENCE_MODEL_ARCH
        self.clip_length = clip_length or settings.VIOLENCE_CLIP_LENGTH
        self.confidence_threshold = (
            confidence_threshold
            if confidence_threshold is not None
            else settings.VIOLENCE_CONFIDENCE_THRESHOLD
        )
        self._backend = backend or TorchVideoViolenceBackend(
            architecture=self.architecture,
            requested_device=device,
        )
        self._model_loaded = False
        self._load_failed = False
        self._load_error: Optional[str] = None
        self._initialize()

    def _initialize(self) -> None:
        if not self.model_path or not str(self.model_path).strip():
            self._load_error = (
                "Violence detection model is not configured (VIOLENCE_MODEL_PATH is empty). "
                "Provide trained R3D-18 or SlowFast weights to enable temporal violence recognition."
            )
            logger.info(self._load_error)
            return

        if not self.model_path.exists() or not self.model_path.is_file():
            self._load_error = (
                f"Violence detection weights not found at "
                f"'{settings.format_model_path_for_status(self.model_path)}'. "
                "Model marked as not configured."
            )
            logger.warning(self._load_error)
            return

        try:
            self._backend.load(self.model_path)
            self._model_loaded = True
            self._load_error = None
            logger.info(
                "Loaded violence detection model (%s) from %s",
                self.architecture,
                self.model_path.name,
            )
        except ImportError:
            self._load_failed = True
            self._load_error = (
                "PyTorch / TorchVision are not installed. Install 'torch' and 'torchvision' "
                "to run temporal violence detection."
            )
            logger.warning(self._load_error)
        except Exception as exc:
            self._load_failed = True
            self._load_error = f"Failed to load violence detection model: {exc}"
            logger.exception(self._load_error)

    @property
    def is_configured(self) -> bool:
        return self._model_loaded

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

        device_label = getattr(self._backend, "device_label", "cpu")
        device_name = getattr(self._backend, "device_name", "cpu")
        cuda_available = bool(getattr(self._backend, "cuda_available", False))

        return {
            "module": "violence_detection",
            "model_name": self.model_path.name if self.model_path else f"{self.architecture} (unconfigured)",
            "model_configured": self.is_configured,
            "loaded": self._model_loaded,
            "architecture": self.architecture,
            "clip_length": self.clip_length,
            "confidence_threshold": self.confidence_threshold,
            "model_path": settings.format_model_path_for_status(self.model_path),
            "device": device_label,
            "device_name": device_name,
            "cuda_available": cuda_available,
            "status": status_val,
            "readiness": readiness,
            "detail": self._load_error or f"Temporal violence detector ({self.architecture}) ready on {device_name}.",
        }

    def analyze_clip(
        self,
        clip_frames: List[np.ndarray],
        start_timestamp_sec: float = 0.0,
        end_timestamp_sec: float = 0.0,
    ) -> Dict[str, Any]:
        """Analyze a temporal sequence of frames for violent activity."""
        if not self.is_configured:
            return {
                "status": "model_not_configured",
                "model_configured": False,
                "is_violence": False,
                "confidence": None,
                "start_timestamp_seconds": round(start_timestamp_sec, 3),
                "end_timestamp_seconds": round(end_timestamp_sec, 3),
                "message": self._load_error,
            }

        if len(clip_frames) < self.clip_length:
            return {
                "status": "insufficient_frames",
                "model_configured": True,
                "is_violence": False,
                "confidence": None,
                "start_timestamp_seconds": round(start_timestamp_sec, 3),
                "end_timestamp_seconds": round(end_timestamp_sec, 3),
                "message": f"Need {self.clip_length} frames for clip inference; received {len(clip_frames)}.",
            }

        sample = clip_frames[-self.clip_length :]
        if any(f is None or not isinstance(f, np.ndarray) or f.size == 0 for f in sample):
            return {
                "status": "error",
                "model_configured": True,
                "is_violence": False,
                "confidence": None,
                "start_timestamp_seconds": round(start_timestamp_sec, 3),
                "end_timestamp_seconds": round(end_timestamp_sec, 3),
                "message": "Clip contains invalid or empty video frame(s).",
            }

        try:
            confidence = round(self._backend.predict_clip(sample), 4)
            is_violence = confidence >= self.confidence_threshold
            return {
                "status": "ok",
                "model_configured": True,
                "is_violence": is_violence,
                "confidence": confidence,
                "start_timestamp_seconds": round(start_timestamp_sec, 3),
                "end_timestamp_seconds": round(end_timestamp_sec, 3),
                "message": (
                    "Violence threshold met."
                    if is_violence
                    else "No violence above configured threshold."
                ),
            }
        except Exception as exc:
            logger.exception("Violence clip inference failed: %s", exc)
            return {
                "status": "error",
                "model_configured": True,
                "is_violence": False,
                "confidence": None,
                "start_timestamp_seconds": round(start_timestamp_sec, 3),
                "end_timestamp_seconds": round(end_timestamp_sec, 3),
                "message": f"Violence inference failed: {exc}",
            }
