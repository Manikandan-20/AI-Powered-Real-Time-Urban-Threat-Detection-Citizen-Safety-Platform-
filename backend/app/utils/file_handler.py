"""Safe file upload, validation, and evidence image persistence utilities."""

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Optional, Tuple
import uuid

import cv2
from fastapi import HTTPException, UploadFile, status
import numpy as np

from app.config import settings


_SAFE_CHARS_RE = re.compile(r"[^A-Za-z0-9_-]+")
_CHUNK_SIZE = 1024 * 1024  # 1 MB chunks


def sanitize_stem(filename: str) -> str:
    """Create a filesystem-safe stem from an uploaded filename."""
    stem = Path(filename or "video").stem
    cleaned = _SAFE_CHARS_RE.sub("_", stem).strip("_")
    return (cleaned[:40] or "video")


def validate_video_extension(filename: str) -> str:
    """Validate uploaded video extension and return lowercase extension."""
    ext = Path(filename or "").suffix.lower()
    allowed = {e.lower() for e in settings.ALLOWED_VIDEO_EXTENSIONS}
    if not ext or ext not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video file type '{ext}'. Allowed: {sorted(allowed)}",
        )
    return ext


async def save_uploaded_video(upload_file: UploadFile) -> Tuple[str, Path, int]:
    """Stream an uploaded video safely to disk while enforcing size limits.

    Returns:
        Tuple of (stored_filename, full_path, file_size_bytes)
    """
    settings.ensure_directories()
    original_name = upload_file.filename or "upload.mp4"
    ext = validate_video_extension(original_name)

    if upload_file.content_type and not (
        upload_file.content_type.startswith("video/")
        or upload_file.content_type == "application/octet-stream"
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid content type '{upload_file.content_type}'. Expected a video file.",
        )

    safe_name = f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:10]}_{sanitize_stem(original_name)}{ext}"
    dest_path = (settings.UPLOAD_DIR / safe_name).resolve()

    # Prevent path traversal outside UPLOAD_DIR
    upload_root = settings.UPLOAD_DIR.resolve()
    if upload_root not in dest_path.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid destination path.",
        )

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    total_bytes = 0

    try:
        with dest_path.open("wb") as buffer:
            while True:
                chunk = await upload_file.read(_CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Uploaded video exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
                    )
                buffer.write(chunk)
    except Exception:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise
    finally:
        await upload_file.close()

    if total_bytes == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    return safe_name, dest_path, total_bytes


def save_evidence_image(frame: np.ndarray, prefix: str = "evidence") -> Optional[str]:
    """Save an annotated OpenCV BGR frame to the evidence directory.

    Returns the relative path under backend (e.g. 'evidence/<filename>.jpg'), or None on failure.
    """
    if frame is None or frame.size == 0:
        return None
    settings.ensure_directories()
    safe_prefix = _SAFE_CHARS_RE.sub("_", prefix).strip("_") or "evidence"
    filename = f"{safe_prefix}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.jpg"
    dest_path = settings.EVIDENCE_DIR / filename
    success = cv2.imwrite(str(dest_path), frame)
    if not success:
        return None
    return f"evidence/{filename}"
