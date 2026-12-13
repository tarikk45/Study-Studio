from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# Ensure correct MIME types on Windows where the registry may map .js to text/plain
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")

from app.api.routes import auth, planner, rooms, ws
from app.core.config import BASE_DIR, Settings
from app.core.middleware import SecurityHeadersMiddleware
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.database import Database
from app.services.auth_service import AuthService
from app.services.planner_service import PlannerService
from app.services.room_manager import RoomManager


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()

    app = FastAPI(
        title="Study Studio",
        version="2.0.0",
        docs_url="/api/docs" if cfg.app_env == "development" else None,
        redoc_url=None,
    )

    # Core stateful services attached to app.state for clean testability
    db = Database(cfg.database_path)
    app.state.settings = cfg
    app.state.db = db
    app.state.auth_service = AuthService(db)
    app.state.planner_service = PlannerService(db)
    app.state.room_manager = RoomManager(
        db,
        max_members=cfg.max_room_members,
        code_length=cfg.room_code_length,
        max_chat_history=cfg.max_chat_history,
    )
    app.state.rate_limiter = SlidingWindowRateLimiter(enabled=cfg.rate_limit_enabled)

    # Security headers middleware
    app.add_middleware(SecurityHeadersMiddleware)

    # API & WebSocket routers
    app.include_router(auth.router)
    app.include_router(planner.router)
    app.include_router(rooms.router)
    app.include_router(ws.router)

    @app.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    static_dir = Path(BASE_DIR) / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

        @app.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(static_dir / "index.html")

    return app


app = create_app()
