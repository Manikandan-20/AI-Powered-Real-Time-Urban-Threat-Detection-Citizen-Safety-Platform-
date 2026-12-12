"""Authentication routes (/api/auth)."""

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.schemas.user import TokenResponse, UserLogin, UserRegister, UserResponse
from app.services.auth_service import AuthService
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new citizen account",
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    return AuthService.register_citizen(db, payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login with email and password (JSON)",
)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = AuthService.authenticate_user(db, payload.email, payload.password)
    token = AuthService.issue_token_for_user(user)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/token",
    summary="OAuth2 password flow token endpoint for Swagger UI Authorize",
)
def login_oauth2_form(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = AuthService.authenticate_user(db, form_data.username, form_data.password)
    token = AuthService.issue_token_for_user(user)
    return {"access_token": token, "token_type": "bearer"}


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get currently authenticated user",
)
def read_current_user(current_user: User = Depends(get_current_user)):
    return current_user
