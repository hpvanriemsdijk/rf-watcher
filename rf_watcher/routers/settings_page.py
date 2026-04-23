from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from rf_watcher.config import settings
from rf_watcher.templating import templates

router = APIRouter(tags=["settings"])


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "active": "settings",
            "mock_mode": settings.mock_mode,
            "kismet_url": settings.kismet_url,
            "poll_interval": settings.poll_interval_seconds,
            "mqtt_host": settings.mqtt_host,
            "mqtt_port": settings.mqtt_port,
            "mqtt_enabled": settings.mqtt_enabled,
        },
    )
