from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload
from sqlmodel.ext.asyncio.session import AsyncSession

from rf_watcher.config import settings
from rf_watcher.correlator import find_correlation_suggestion
from rf_watcher.database import get_db
from rf_watcher.device_detail_ctx import (
    PATTERN_LOOKBACK_DAYS,
    avg_visit_duration_seconds,
    build_patterns,
    build_visit_rows,
    chart_buckets_24h,
    device_type_label_nl,
    dominant_vendor,
    format_datetime_nl,
    format_last_seen_nl,
    load_sightings_in_range,
    max_rssi_by_signal_id,
    signal_detail_line,
    signal_meta_line,
    signal_title_nl,
    total_sightings_count,
)
from rf_watcher.templating import templates
from rf_watcher.models import Device, DeviceType, Person, Signal, Sighting, Tag, TagTarget
from rf_watcher.util import (
    device_mac_summary,
    format_signal_types,
    is_in_range,
    rssi_strength_class,
)

router = APIRouter(tags=["devices"])


async def _device_stats(session: AsyncSession) -> tuple[int, int, int, int]:
    total = (await session.execute(select(func.count()).select_from(Device))).scalar_one() or 0
    unknown = (
        await session.execute(
            select(func.count()).select_from(Device).where(Device.person_id.is_(None))
        )
    ).scalar_one() or 0

    tagged_ids = select(Tag.target_id).where(Tag.target_type == TagTarget.device).distinct()
    tagged = (
        await session.execute(select(func.count()).select_from(Device).where(Device.id.in_(tagged_ids)))
    ).scalar_one() or 0

    # in range: max(last_seen) per device from signals
    devices = (await session.execute(select(Device))).scalars().all()
    in_range = 0
    for d in devices:
        sigs = (
            await session.execute(select(Signal).where(Signal.device_id == d.id))
        ).scalars().all()
        if not sigs:
            continue
        mx = max(s.last_seen for s in sigs if s.last_seen)
        if is_in_range(mx, settings.in_range_minutes):
            in_range += 1

    return total, in_range, unknown, tagged


async def _max_rssi_for_signals(session: AsyncSession, signal_ids: list[int]) -> int | None:
    if not signal_ids:
        return None
    r = await session.execute(select(func.max(Sighting.rssi)).where(Sighting.signal_id.in_(signal_ids)))
    return r.scalar_one()


@router.get("/devices", response_class=HTMLResponse)
async def device_list(
    request: Request,
    session: AsyncSession = Depends(get_db),
    q: str = "",
    type_filter: str = "",
    status_filter: str = "",
    page: int = 1,
    page_size: int = 20,
):
    total, in_range_n, unknown_n, tagged_n = await _device_stats(session)

    stmt = select(Device).options(selectinload(Device.person), selectinload(Device.signals))
    stmt = stmt.order_by(Device.name.asc())

    if q:
        qpat = f"%{q}%"
        sig_sub = select(Signal.device_id).where(
            or_(Signal.mac_or_id.ilike(qpat), Signal.vendor.ilike(qpat))
        )
        stmt = stmt.where(
            or_(
                Device.name.ilike(qpat),
                Device.notes.ilike(qpat),
                Device.id.in_(sig_sub),
            )
        )

    devices = (await session.execute(stmt)).scalars().unique().all()

    filtered: list[Device] = []
    for d in devices:
        sigs = list(d.signals) if d.signals else []
        stypes = {s.signal_type.value for s in sigs}
        if type_filter:
            tf = type_filter.lower()
            if tf == "wifi" and not ({"wifi_24", "wifi_5"} & stypes):
                continue
            if tf == "ble" and "ble" not in stypes:
                continue
            if tf == "tpms" and "tpms" not in stypes:
                continue
            if tf == "433" and "rtl433" not in stypes:
                continue
        if status_filter:
            sf = status_filter.lower()
            mx = max((s.last_seen for s in sigs if s.last_seen), default=None)
            ir = is_in_range(mx, settings.in_range_minutes) if mx else False
            if sf == "in_range" and not ir:
                continue
            if sf == "unknown" and d.person_id is not None:
                continue
            if sf == "tagged":
                tc = await session.execute(
                    select(func.count())
                    .select_from(Tag)
                    .where(Tag.target_type == TagTarget.device, Tag.target_id == d.id)
                )
                if (tc.scalar_one() or 0) == 0:
                    continue
        filtered.append(d)

    total_filtered = len(filtered)
    start = (page - 1) * page_size
    page_rows = filtered[start : start + page_size]

    rows: list[dict] = []
    for d in page_rows:
        sigs = list(d.signals) if d.signals else []
        sids = [s.id for s in sigs if s.id]
        rssi = await _max_rssi_for_signals(session, sids)
        mx = max((s.last_seen for s in sigs if s.last_seen), default=None)
        ir = is_in_range(mx, settings.in_range_minutes) if mx else False
        tag_rows = (
            await session.execute(
                select(Tag).where(Tag.target_type == TagTarget.device, Tag.target_id == d.id)
            )
        ).scalars().all()
        rows.append(
            {
                "device": d,
                "signals": sigs,
                "type_label": format_signal_types(sigs),
                "mac_line": device_mac_summary(sigs),
                "person_name": d.person.name if d.person else None,
                "tags": [t.name for t in tag_rows],
                "rssi": rssi,
                "rssi_class": rssi_strength_class(rssi),
                "in_range": ir,
                "last_seen": mx,
            }
        )

    ctx = {
        "active": "devices",
        "stats": {
            "total": total,
            "in_range": in_range_n,
            "unknown": unknown_n,
            "tagged": tagged_n,
        },
        "rows": rows,
        "q": q,
        "type_filter": type_filter,
        "status_filter": status_filter,
        "page": page,
        "page_size": page_size,
        "total_filtered": total_filtered,
        "start_row": start + 1 if total_filtered else 0,
        "end_row": min(start + len(page_rows), total_filtered),
    }

    if request.headers.get("hx-request") == "true":
        return templates.TemplateResponse(request, "partials/device_table.html", ctx)
    return templates.TemplateResponse(request, "devices.html", ctx)


@router.get("/devices/{device_id}", response_class=HTMLResponse)
async def device_detail(
    request: Request,
    device_id: int,
    session: AsyncSession = Depends(get_db),
    visit_offset: int = Query(0, ge=0),
):
    from fastapi import HTTPException

    d = (
        await session.execute(
            select(Device)
            .where(Device.id == device_id)
            .options(
                selectinload(Device.person).selectinload(Person.devices),
                selectinload(Device.signals),
            )
        )
    ).scalar_one_or_none()
    if not d:
        raise HTTPException(404, "Device not found")

    now = datetime.utcnow()
    sigs = list(d.signals) if d.signals else []
    sids = [s.id for s in sigs if s.id]

    first_seen = min((s.first_seen for s in sigs if s.first_seen), default=None)
    last_seen = max((s.last_seen for s in sigs if s.last_seen), default=None)
    in_range = is_in_range(last_seen, settings.in_range_minutes) if last_seen else False

    total_sight = await total_sightings_count(session, sids)
    vendor = dominant_vendor(sigs)
    type_label = device_type_label_nl(d.device_type)

    chart_since = now - timedelta(hours=24)
    sightings_24h = await load_sightings_in_range(session, sids, chart_since, now)
    chart_bars = chart_buckets_24h(sightings_24h, now)

    pattern_since = now - timedelta(days=PATTERN_LOOKBACK_DAYS)
    sightings_pattern = await load_sightings_in_range(session, sids, pattern_since, now)
    patterns = build_patterns(sightings_pattern, now)
    avg_visit = await avg_visit_duration_seconds(session, sids, pattern_since)

    visit_since = now - timedelta(days=90)
    sightings_visits = await load_sightings_in_range(session, sids, visit_since, now)
    visit_rows, total_visits = build_visit_rows(
        sightings_visits,
        now,
        settings.in_range_minutes,
        limit=8,
        offset=max(0, visit_offset),
    )
    has_more_visits = visit_offset + len(visit_rows) < total_visits

    rssi_map = await max_rssi_by_signal_id(session, sids)

    loose_signals = (
        await session.execute(
            select(Signal).where(Signal.device_id.is_(None)).order_by(Signal.mac_or_id).limit(250)
        )
    ).scalars().all()

    corr = await find_correlation_suggestion(session, device_id, sids)

    tag_rows = (
        await session.execute(
            select(Tag).where(Tag.target_type == TagTarget.device, Tag.target_id == d.id)
        )
    ).scalars().all()

    signal_rows: list[dict] = []
    for s in sigs:
        sid = s.id
        lr = s.last_seen
        ir = is_in_range(lr, settings.in_range_minutes) if lr else False
        signal_rows.append(
            {
                "signal": s,
                "title": signal_title_nl(s),
                "detail": signal_detail_line(s),
                "meta": signal_meta_line(s),
                "rssi": rssi_map.get(sid) if sid else None,
                "in_range": ir,
            }
        )

    return templates.TemplateResponse(
        request,
        "device_detail.html",
        {
            "active": "devices",
            "device": d,
            "signal_rows": signal_rows,
            "tags": [t.name for t in tag_rows],
            "tag_objects": tag_rows,
            "loose_signals": loose_signals,
            "type_label": type_label,
            "vendor": vendor,
            "first_seen_nl": format_datetime_nl(first_seen),
            "last_seen_nl": format_last_seen_nl(last_seen, in_range, now),
            "total_sightings": total_sight,
            "avg_visit_nl": avg_visit,
            "in_range": in_range,
            "chart_bars": chart_bars,
            "patterns": patterns,
            "visit_rows": visit_rows,
            "visit_offset": visit_offset,
            "has_more_visits": has_more_visits,
            "total_visits": total_visits,
            "corr": corr,
            "device_type_choices": [(dt.value, device_type_label_nl(dt)) for dt in DeviceType],
            "settings_in_range_minutes": settings.in_range_minutes,
        },
    )


def _device_redirect_after_edit(
    device_id: int,
    ret_next: str,
    ret_q: str,
    ret_type_filter: str,
    ret_status_filter: str,
    ret_page: str,
) -> RedirectResponse:
    if ret_next == "detail":
        return RedirectResponse(url=f"/devices/{device_id}", status_code=303)
    qs = urlencode(
        {
            "q": ret_q,
            "type_filter": ret_type_filter,
            "status_filter": ret_status_filter,
            "page": ret_page or "1",
        }
    )
    return RedirectResponse(url=f"/devices?{qs}", status_code=303)


@router.post("/devices/{device_id}/name")
async def post_device_name(
    device_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    form = await request.form()
    name = str(form.get("name") or "").strip()
    ret_next = str(form.get("ret_next") or "")
    ret_q = str(form.get("ret_q") or "")
    ret_type_filter = str(form.get("ret_type_filter") or "")
    ret_status_filter = str(form.get("ret_status_filter") or "")
    ret_page = str(form.get("ret_page") or "1")

    d = (await session.execute(select(Device).where(Device.id == device_id))).scalar_one_or_none()
    if not d:
        from fastapi import HTTPException

        raise HTTPException(404, "Device not found")
    if not name:
        from fastapi import HTTPException

        raise HTTPException(400, "Name is required")
    d.name = name
    dt_raw = str(form.get("device_type") or "").strip()
    if dt_raw:
        try:
            d.device_type = DeviceType(dt_raw)
        except ValueError:
            pass
    session.add(d)

    return _device_redirect_after_edit(
        device_id, ret_next, ret_q, ret_type_filter, ret_status_filter, ret_page
    )


@router.post("/devices/{device_id}/notes")
async def post_device_notes(
    device_id: int,
    session: AsyncSession = Depends(get_db),
    notes: str = Form(""),
):
    from fastapi import HTTPException

    d = (await session.execute(select(Device).where(Device.id == device_id))).scalar_one_or_none()
    if not d:
        raise HTTPException(404, "Device not found")
    d.notes = notes
    session.add(d)
    return RedirectResponse(url=f"/devices/{device_id}", status_code=303)


@router.post("/devices/{device_id}/person")
async def post_device_person(
    device_id: int,
    session: AsyncSession = Depends(get_db),
    person_id: str = Form(""),
):
    d = (await session.execute(select(Device).where(Device.id == device_id))).scalar_one_or_none()
    if not d:
        from fastapi import HTTPException

        raise HTTPException(404, "Device not found")
    d.person_id = int(person_id) if person_id.strip() else None
    session.add(d)
    return RedirectResponse(url=f"/devices/{device_id}", status_code=303)
