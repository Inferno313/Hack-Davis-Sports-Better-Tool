from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from daybreak.api.routes import router as api_router
from daybreak.config import get_settings
from daybreak.scheduling.prewarm import start_prewarm_scheduler

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    if get_settings().anthropic_api_key or get_settings().mock_mode:
        scheduler = start_prewarm_scheduler()
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Daybreak", description="Your AI voice morning briefing.", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")

_frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
if _frontend_dir.exists():
    app.mount("/", StaticFiles(directory=_frontend_dir, html=True), name="frontend")


def run() -> None:
    import uvicorn

    uvicorn.run("daybreak.main:app", host="0.0.0.0", port=8000, reload=True)


if __name__ == "__main__":
    run()
