"""FastAPI application entry point for the Urban Threat Detection & Citizen Safety Platform."""

import asyncio
from contextlib import asynccontextmanager
import logging
from typing import Optional

from fastapi import Depends, FastAPI, Query, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db, init_db
from app.models.user import User, UserRole
from app.routes import api_router
from app.services.detection_service import get_detection_service
from app.utils.security import decode_access_token
from app.websocket.manager import ws_manager

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate runtime settings, initialize storage directories, DB tables, and WebSocket loop."""
    settings.validate_runtime_settings()
    settings.ensure_directories()
    init_db()
    ws_manager.set_event_loop(asyncio.get_running_loop())
    logger.info(
        "%s v%s initialized (env=%s, db=%s).",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
        settings.safe_database_url,
    )
    yield
    logger.info("Shutting down %s.", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Academic prototype backend for AI-powered urban threat detection "
        "(person detection, crowd density, temporal violence, fire/smoke) and "
        "citizen safety emergency reporting. Citizen SOS and emergency reports "
        "route to the application's administrator dashboard only."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_PREFIX)


@app.get("/", tags=["Platform"])
def root():
    """Root endpoint providing platform metadata and documentation links."""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "docs_url": "/docs",
        "health_url": "/health",
        "websocket_alerts_url": "/ws/alerts",
        "prototype_notice": (
            "Academic prototype: Citizen SOS and emergency reports are delivered "
            "to the administrator dashboard only."
        ),
    }


@app.get("/health", tags=["Platform"])
def health_check():
    """Health check verifying database connectivity and AI model readiness."""
    db_status = "connected"
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Health check DB error: %s", exc)
        db_status = "error"
    finally:
        db.close()

    models_status = get_detection_service().get_models_status()
    return {
        "status": "ok" if db_status == "connected" else "degraded",
        "database": db_status,
        "websocket_clients": ws_manager.active_count,
        "ai_models": models_status,
    }


@app.websocket("/ws/alerts")
async def alerts_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Real-time WebSocket stream for ADMIN and OPERATOR dashboard alerts."""
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    payload = decode_access_token(token)
    if payload is None or "sub" not in payload:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        user_id = int(payload["sub"])
        user = db.query(User).filter(User.id == user_id).first()
        if (
            user is None
            or not user.is_active
            or user.role not in (UserRole.ADMIN.value, UserRole.OPERATOR.value)
        ):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
    except (TypeError, ValueError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    finally:
        db.close()

    await ws_manager.connect(websocket)
    try:
        await websocket.send_json(
            {"event": "connected", "message": "Subscribed to real-time alerts."}
        )
        while True:
            msg = await websocket.receive_text()
            if msg.strip().lower() == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
