from __future__ import annotations

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from sqlalchemy.exc import IntegrityError

from rf_watcher.database import get_db
from rf_watcher.models import Device, DeviceType, Person, Sighting, Signal, Tag, TagTarget

router = APIRouter(prefix="/api", tags=["api"])


class SignalDeviceBody(BaseModel):
    device_id: int | None = None


class DevicePersonBody(BaseModel):
    person_id: int | None = None


@router.put("/signals/{signal_id}/device")
async def put_signal_device(
    signal_id: int,
    body: SignalDeviceBody,
    session: AsyncSession = Depends(get_db),
):
    s = (await session.execute(select(Signal).where(Signal.id == signal_id))).scalar_one_or_none()
    if not s:
        raise HTTPException(404, "Signal not found")
    s.device_id = body.device_id
    session.add(s)
    return {"ok": True, "signal_id": signal_id, "device_id": body.device_id}


@router.put("/devices/{device_id}/person")
async def put_device_person(
    device_id: int,
    body: DevicePersonBody,
    session: AsyncSession = Depends(get_db),
):
    d = (await session.execute(select(Device).where(Device.id == device_id))).scalar_one_or_none()
    if not d:
        raise HTTPException(404, "Device not found")
    d.person_id = body.person_id
    session.add(d)
    return {"ok": True, "device_id": device_id, "person_id": body.person_id}


class PersonCreate(BaseModel):
    name: str
    label: str = ""
    color: str = "#9FE1CB"


@router.post("/persons")
async def create_person(body: PersonCreate, session: AsyncSession = Depends(get_db)):
    p = Person(name=body.name, label=body.label, color=body.color)
    session.add(p)
    await session.flush()
    await session.refresh(p)
    return {"ok": True, "id": p.id, "name": p.name}


@router.delete("/persons/{person_id}")
async def delete_person(person_id: int, session: AsyncSession = Depends(get_db)):
    p = (await session.execute(select(Person).where(Person.id == person_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Person not found")
    await session.execute(update(Device).where(Device.person_id == person_id).values(person_id=None))
    await session.execute(
        delete(Tag).where(Tag.target_type == TagTarget.person, Tag.target_id == person_id)
    )
    await session.delete(p)
    return {"ok": True, "id": person_id}


class PersonUpdateBody(BaseModel):
    name: str
    label: str = ""


@router.put("/persons/{person_id}")
async def put_person_update(
    person_id: int,
    body: PersonUpdateBody,
    session: AsyncSession = Depends(get_db),
):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Name is required")
    p = (await session.execute(select(Person).where(Person.id == person_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Person not found")
    p.name = name
    p.label = (body.label or "").strip()
    session.add(p)
    return {"ok": True, "id": person_id, "name": p.name, "label": p.label}


class DeviceCreate(BaseModel):
    name: str
    person_id: int | None = None


@router.post("/devices")
async def create_device(body: DeviceCreate, session: AsyncSession = Depends(get_db)):
    d = Device(name=body.name, person_id=body.person_id)
    session.add(d)
    await session.flush()
    await session.refresh(d)
    return {"ok": True, "id": d.id, "name": d.name}


class DeviceUpdateBody(BaseModel):
    name: str | None = None
    notes: str | None = None
    device_type: str | None = None


@router.put("/devices/{device_id}")
async def put_device_update(
    device_id: int,
    body: DeviceUpdateBody,
    session: AsyncSession = Depends(get_db),
):
    d = (await session.execute(select(Device).where(Device.id == device_id))).scalar_one_or_none()
    if not d:
        raise HTTPException(404, "Device not found")
    if body.name is None and body.notes is None and body.device_type is None:
        raise HTTPException(400, "At least one field is required")
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(400, "Name cannot be empty")
        d.name = name
    if body.notes is not None:
        d.notes = body.notes
    if body.device_type is not None:
        try:
            d.device_type = DeviceType(body.device_type)
        except ValueError:
            raise HTTPException(400, "Invalid device_type")
    session.add(d)
    return {
        "ok": True,
        "id": device_id,
        "name": d.name,
        "notes": d.notes,
        "device_type": d.device_type.value,
    }


class DeviceTagBody(BaseModel):
    name: str


@router.post("/devices/{device_id}/tags")
async def post_device_tag(
    device_id: int,
    body: DeviceTagBody,
    session: AsyncSession = Depends(get_db),
):
    d = (await session.execute(select(Device).where(Device.id == device_id))).scalar_one_or_none()
    if not d:
        raise HTTPException(404, "Device not found")
    raw = (body.name or "").strip()
    if not raw:
        raise HTTPException(400, "Tag name is required")
    t = Tag(name=raw, target_type=TagTarget.device, target_id=device_id)
    session.add(t)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(409, "Tag already exists") from None
    return {"ok": True, "name": raw}


@router.delete("/devices/{device_id}/tags")
async def delete_device_tag(
    device_id: int,
    name: str = Query(..., description="Tag name to remove"),
    session: AsyncSession = Depends(get_db),
):
    d = (await session.execute(select(Device).where(Device.id == device_id))).scalar_one_or_none()
    if not d:
        raise HTTPException(404, "Device not found")
    res = await session.execute(
        delete(Tag).where(
            Tag.target_type == TagTarget.device,
            Tag.target_id == device_id,
            Tag.name == name,
        )
    )
    if res.rowcount == 0:
        raise HTTPException(404, "Tag not found")
    return {"ok": True}


def _parse_export_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(raw.replace("Z", ""), fmt)
        except ValueError:
            continue
    return None


@router.get("/export")
async def export_csv(
    session: AsyncSession = Depends(get_db),
    time_from: str | None = Query(None, alias="from"),
    time_to: str | None = Query(None, alias="to"),
):
    start = _parse_export_dt(time_from) or datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    end = _parse_export_dt(time_to) or datetime.utcnow()

    stmt = (
        select(Sighting, Signal, Device)
        .join(Signal, Sighting.signal_id == Signal.id)
        .outerjoin(Device, Signal.device_id == Device.id)
        .where(Sighting.timestamp >= start, Sighting.timestamp <= end)
        .order_by(Sighting.timestamp)
    )
    rows = (await session.execute(stmt)).all()

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["timestamp", "rssi", "channel", "mac_or_id", "signal_type", "vendor", "device_name"])
    for sight, sig, dev in rows:
        w.writerow(
            [
                sight.timestamp.isoformat(),
                sight.rssi,
                sight.channel,
                sig.mac_or_id,
                sig.signal_type.value,
                sig.vendor,
                dev.name if dev else "",
            ]
        )

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="rfwatcher_export.csv"'},
    )
