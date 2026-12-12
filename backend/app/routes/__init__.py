"""Aggregate API router registering all route modules under /api."""

from fastapi import APIRouter

from app.routes import (
    alerts,
    analytics,
    auth,
    cameras,
    emergency,
    incidents,
    users,
    video,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(cameras.router)
api_router.include_router(video.router)
api_router.include_router(incidents.router)
api_router.include_router(emergency.router)
api_router.include_router(alerts.router)
api_router.include_router(analytics.router)
