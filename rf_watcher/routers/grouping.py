from __future__ import annotations

import base64

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlmodel.ext.asyncio.session import AsyncSession

from rf_watcher.database import get_db
from rf_watcher.models import Device, Person, Signal
from rf_watcher.templating import templates

router = APIRouter(tags=["grouping"])


async def _grouping_context(session: AsyncSession, request: Request) -> dict:
    loose = (
        await session.execute(
            select(Signal).where(Signal.device_id.is_(None)).order_by(Signal.mac_or_id)
        )
    ).scalars().all()

    persons = (
        await session.execute(
            select(Person)
            .options(selectinload(Person.devices).selectinload(Device.signals))
            .order_by(Person.name)
        )
    ).scalars().unique().all()

    ungrouped_devices = (
        await session.execute(
            select(Device)
            .where(Device.person_id.is_(None))
            .options(selectinload(Device.signals))
            .order_by(Device.name)
        )
    ).scalars().unique().all()

    loose_count = len(loose)
    person_count = len(persons)
    device_total = (await session.execute(select(func.count()).select_from(Device))).scalar_one() or 0

    avatar_css = "\n".join(
        f".rf-avatar-p{p.id} {{ background: {p.color}33; color: {p.color}; }}"
        for p in persons
    )
    avatar_css_href: str | None = None
    if avatar_css:
        b64 = base64.b64encode(avatar_css.encode("utf-8")).decode("ascii")
        avatar_css_href = f"data:text/css;charset=utf-8;base64,{b64}"

    return {
        "active": "grouping",
        "avatar_css_href": avatar_css_href,
        "loose_signals": loose[:25],
        "loose_more": max(0, loose_count - 25),
        "loose_count": loose_count,
        "persons": persons,
        "ungrouped_devices": ungrouped_devices,
        "person_count": person_count,
        "device_total": device_total,
    }


@router.get("/grouping", response_class=HTMLResponse)
async def grouping_page(request: Request, session: AsyncSession = Depends(get_db)):
    ctx = await _grouping_context(session, request)
    return templates.TemplateResponse(request, "grouping.html", ctx)
