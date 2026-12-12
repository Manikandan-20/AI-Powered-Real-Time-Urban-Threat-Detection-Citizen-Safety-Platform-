"""Thread-safe WebSocket manager for real-time alert notifications."""

import asyncio
import logging
from threading import Lock
from typing import Any, Dict, List, Optional

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages active WebSocket clients and broadcasts alerts from async or worker threads."""

    def __init__(self) -> None:
        self._connections: List[WebSocket] = []
        self._lock = Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Bind the main FastAPI asyncio loop so background threads can schedule broadcasts."""
        self._loop = loop

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        with self._lock:
            self._connections.append(websocket)
        logger.info("WebSocket client connected (total=%d)", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        with self._lock:
            if websocket in self._connections:
                self._connections.remove(websocket)
        logger.info("WebSocket client disconnected (total=%d)", len(self._connections))

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._connections)

    async def broadcast_json(self, payload: Dict[str, Any]) -> None:
        """Broadcast a JSON payload to all currently connected dashboard clients."""
        with self._lock:
            targets = list(self._connections)

        disconnected: List[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                disconnected.append(ws)

        if disconnected:
            with self._lock:
                for ws in disconnected:
                    if ws in self._connections:
                        self._connections.remove(ws)

    def broadcast_from_sync(self, payload: Dict[str, Any]) -> None:
        """Safely dispatch a broadcast from synchronous code or background worker threads."""
        if self._loop is None or self._loop.is_closed():
            return
        try:
            future = asyncio.run_coroutine_threadsafe(self.broadcast_json(payload), self._loop)
            future.add_done_callback(self._log_future_exception)
        except Exception as exc:
            logger.debug("Skipping sync WebSocket broadcast: %s", exc)

    @staticmethod
    def _log_future_exception(future: Any) -> None:
        try:
            exc = future.exception()
            if exc is not None:
                logger.debug("WebSocket broadcast error: %s", exc)
        except Exception:
            pass


ws_manager = ConnectionManager()
