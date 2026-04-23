from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import selectinload
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from rf_watcher.database import get_db
from rf_watcher.models import Person
from rf_watcher.templating import templates

router = APIRouter(tags=["persons"])


@router.get("/persons/{person_id}", response_class=HTMLResponse)
async def person_detail(
    request: Request,
    person_id: int,
    session: AsyncSession = Depends(get_db),
):
    p = (
        await session.execute(
            select(Person)
            .where(Person.id == person_id)
            .options(selectinload(Person.devices))
        )
    ).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Person not found")
    devices = sorted(p.devices or [], key=lambda d: (d.name or "").lower())
    n_dev = len(devices)
    return templates.TemplateResponse(
        request,
        "person_detail.html",
        {
            "active": "devices",
            "person": p,
            "devices": devices,
            "device_count": n_dev,
        },
    )
