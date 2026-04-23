from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from rf_watcher.config import settings
from rf_watcher import database as db
from rf_watcher.database import init_db
from rf_watcher.mock_data import clear_demo_data, seed_demo_data
from rf_watcher.poller import schedule_poller
from rf_watcher.routers import api, devices, grouping, persons, settings_page, signals, timeline

_scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    if settings.mock_mode:
        async with db.async_session_maker() as session:
            if settings.mock_reseed:
                await clear_demo_data(session)
            await seed_demo_data(session)
    else:
        schedule_poller(_scheduler)
        _scheduler.start()
    yield
    if _scheduler.running:
        _scheduler.shutdown(wait=False)
    await db.engine.dispose()


app = FastAPI(title="RF Watcher", lifespan=lifespan)

BASE = Path(__file__).resolve().parent

app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")

app.include_router(devices.router)
app.include_router(persons.router)
app.include_router(signals.router)
app.include_router(timeline.router)
app.include_router(grouping.router)
app.include_router(api.router)
app.include_router(settings_page.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def root():
    from starlette.responses import RedirectResponse

    return RedirectResponse(url="/devices", status_code=302)
