"""FastAPI application. Run from backend/: uvicorn app.main:app --reload"""

from __future__ import annotations

from fastapi import FastAPI

from .deps import Clock, utc_now
from .dev_api import router as dev_router
from .reservations.api import router as campaigns_router
from .reservations.public_api import router as public_router
from .settings import Settings


def create_app(settings: Settings | None = None, *, clock: Clock = utc_now) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.check()
    app = FastAPI(title="AI, Please! API")
    app.state.settings = settings
    app.state.clock = clock

    @app.get("/api/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(campaigns_router)
    app.include_router(public_router)
    app.include_router(dev_router)
    return app


app = create_app()
