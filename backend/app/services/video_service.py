"""Video upload and job orchestration service."""

import json
from typing import Any, Dict, List, Optional
from fastapi import BackgroundTasks, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from ai_worker.worker import process_video_job
from app.config import settings
from app.models.camera import Camera
from app.models.video_job import VideoJob, VideoJobStatus
from app.utils.file_handler import save_uploaded_video


class VideoService:
    """Handles CCTV video upload, validation, and background job scheduling."""

    @staticmethod
    async def create_upload_job(
        db: Session,
        upload_file: UploadFile,
        uploaded_by: int,
        camera_id: Optional[int] = None,
        background_tasks: Optional[BackgroundTasks] = None,
    ) -> VideoJob:
        if camera_id is not None:
            camera = db.query(Camera).filter(Camera.id == camera_id).first()
            if camera is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Camera {camera_id} not found.",
                )

        stored_name, dest_path, file_size = await save_uploaded_video(upload_file)

        job = VideoJob(
            filename=stored_name,
            original_filename=upload_file.filename or stored_name,
            file_path=str(dest_path),
            file_size_bytes=file_size,
            status=VideoJobStatus.PENDING.value,
            camera_id=camera_id,
            uploaded_by=uploaded_by,
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        if settings.AUTO_PROCESS_UPLOADS and background_tasks is not None:
            background_tasks.add_task(process_video_job, job.id)

        return job

    @staticmethod
    def list_jobs(
        db: Session,
        status_filter: Optional[str] = None,
        camera_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[VideoJob]:
        query = db.query(VideoJob)
        if status_filter:
            query = query.filter(VideoJob.status == status_filter.upper())
        if camera_id is not None:
            query = query.filter(VideoJob.camera_id == camera_id)
        return (
            query.order_by(VideoJob.created_at.desc(), VideoJob.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    @staticmethod
    def get_job(db: Session, job_id: int) -> VideoJob:
        job = db.query(VideoJob).filter(VideoJob.id == job_id).first()
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Video job {job_id} not found.",
            )
        return job

    @staticmethod
    def trigger_processing(
        db: Session,
        job_id: int,
        background_tasks: BackgroundTasks,
    ) -> VideoJob:
        job = VideoService.get_job(db, job_id)
        if job.status == VideoJobStatus.PROCESSING.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Video job is already processing.",
            )
        if job.status in (VideoJobStatus.COMPLETED.value, VideoJobStatus.FAILED.value):
            job.status = VideoJobStatus.PENDING.value
            job.error_message = None
            db.commit()
            db.refresh(job)

        background_tasks.add_task(process_video_job, job.id)
        return job

    @staticmethod
    def parse_summary(job: VideoJob) -> Optional[Dict[str, Any]]:
        if not job.summary_json:
            return None
        try:
            return json.loads(job.summary_json)
        except json.JSONDecodeError:
            return None
