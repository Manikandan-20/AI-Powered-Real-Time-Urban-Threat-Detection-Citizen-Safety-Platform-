"""User management routes (/api/users)."""

from typing import List
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.user import UserCreateByAdmin, UserResponse, UserUpdate
from app.services.auth_service import AuthService
from app.utils.dependencies import get_current_user, require_admin

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse, summary="Get own profile")
def get_my_profile(current_user: User = Depends(get_current_user)):
    return current_user


@router.get("/", response_model=List[UserResponse], summary="List all users (Admin only)")
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return AuthService.list_users(db, skip=skip, limit=limit)


@router.post(
    "/",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a user with specific role (Admin only)",
)
def create_user(
    payload: UserCreateByAdmin,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return AuthService.create_user_by_admin(db, payload)


@router.get("/{user_id}", response_model=UserResponse, summary="Get user by ID (Admin only)")
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return AuthService.get_user_by_id(db, user_id)


@router.patch("/{user_id}", response_model=UserResponse, summary="Update user role/status (Admin only)")
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return AuthService.update_user(db, user_id, payload)
