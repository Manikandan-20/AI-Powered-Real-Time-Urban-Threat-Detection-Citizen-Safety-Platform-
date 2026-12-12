"""Video upload, processing job status, and evidence retrieval routes (/api/video)."""

from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.schemas.video import VideoJobDetailResponse, VideoJobResponse, VideoUploadResponse
from app.services.detection_service import get_detection_service
from app.services.video_service import VideoService
from app.utils.dependencies import require_admin, require_operator_or_admin

router = APIRouter(prefix="/video", tags=["Video Processing"])


@router.post(
    "/upload",
    response_model=VideoUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload CCTV video for AI threat processing (Admin only)",
)
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    camera_id: Optional[int] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    job = await VideoService.create_upload_job(
        db=db,
        upload_file=file,
        uploaded_by=current_user.id,
        camera_id=camera_id,
        background_tasks=background_tasks,
    )
    mode = "background_worker" if settings.AUTO_PROCESS_UPLOADS else "queued_for_external_worker"
    return VideoUploadResponse(
        message="Video uploaded successfully and queued for AI processing.",
        job=VideoJobResponse.model_validate(job),
        processing_mode=mode,
    )


@router.get(
    "/models/status",
    summary="Check configuration status of all AI detection modules",
)
def get_ai_models_status(_: User = Depends(require_operator_or_admin)):
    return get_detection_service().get_models_status()


@router.get(
    "/jobs",
    response_model=List[VideoJobResponse],
    summary="List video processing jobs",
)
def list_video_jobs(
    status_filter: Optional[str] = Query(None, alias="status"),
    camera_id: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return VideoService.list_jobs(
        db=db,
        status_filter=status_filter,
        camera_id=camera_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/jobs/{job_id}",
    response_model=VideoJobDetailResponse,
    summary="Get video processing job status and parsed results",
)
def get_video_job(
    job_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    job = VideoService.get_job(db, job_id)
    resp = VideoJobDetailResponse.model_validate(job)
    resp.parsed_summary = VideoService.parse_summary(job)
    return resp


@router.post(
    "/jobs/{job_id}/process",
    response_model=VideoJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Manually trigger or re-run processing for an uploaded video job (Admin only)",
)
def trigger_video_job(
    job_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return VideoService.trigger_processing(db, job_id, background_tasks)


@router.get(
    "/evidence/{filename}",
    summary="Download an annotated evidence image or video",
)
def get_evidence_file(
    filename: str,
    _: User = Depends(require_operator_or_admin),
):
    safe_name = Path(filename).name
    target = (settings.EVIDENCE_DIR / safe_name).resolve()
    evidence_root = settings.EVIDENCE_DIR.resolve()
    if evidence_root not in target.parents or not target.exists() or not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence file not found.",
        )
    media_type = "video/mp4" if target.suffix.lower() == ".mp4" else "image/jpeg"
    return FileResponse(path=str(target), media_type=media_type, filename=safe_name)
