"""Camera management routes (/api/cameras)."""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.camera import Camera
from app.models.user import User
from app.schemas.camera import CameraCreate, CameraResponse, CameraUpdate
from app.utils.dependencies import require_admin, require_operator_or_admin

router = APIRouter(prefix="/cameras", tags=["Cameras"])


@router.post(
    "/",
    response_model=CameraResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a CCTV camera or stream source (Admin only)",
)
def create_camera(
    payload: CameraCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    camera = Camera(
        name=payload.name.strip(),
        location=payload.location.strip(),
        stream_url=payload.stream_url.strip() if payload.stream_url else None,
        source_type=payload.source_type.value,
        status=payload.status.value,
        is_active=payload.is_active,
        created_by=current_user.id,
    )
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return camera


@router.get(
    "/",
    response_model=List[CameraResponse],
    summary="List registered cameras",
)
def list_cameras(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    return db.query(Camera).order_by(Camera.id.asc()).offset(skip).limit(limit).all()


@router.get("/{camera_id}", response_model=CameraResponse, summary="Get camera details")
def get_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_operator_or_admin),
):
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera {camera_id} not found.",
        )
    return camera


@router.patch("/{camera_id}", response_model=CameraResponse, summary="Update camera (Admin only)")
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera {camera_id} not found.",
        )

    if payload.name is not None:
        camera.name = payload.name.strip()
    if payload.location is not None:
        camera.location = payload.location.strip()
    if payload.stream_url is not None:
        camera.stream_url = payload.stream_url.strip() or None
    if payload.source_type is not None:
        camera.source_type = payload.source_type.value
    if payload.status is not None:
        camera.status = payload.status.value
    if payload.is_active is not None:
        camera.is_active = payload.is_active

    db.commit()
    db.refresh(camera)
    return camera


@router.delete(
    "/{camera_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete camera (Admin only)",
)
def delete_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera {camera_id} not found.",
        )
    db.delete(camera)
    db.commit()
