from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlmodel.ext.asyncio.session import AsyncSession

from rf_watcher.database import get_db
from rf_watcher.models import Device, Sighting, Signal, Tag, TagTarget
from rf_watcher.templating import templates
from rf_watcher.util import format_signal_types

router = APIRouter(tags=["timeline"])


def _parse_dt(raw: str | None, default: datetime) -> datetime:
    if not raw:
        return default
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(raw.replace("Z", ""), fmt)
        except ValueError:
            continue
    return default


def _pct(ts: datetime, start: datetime, end: datetime) -> float:
    total = (end - start).total_seconds()
    if total <= 0:
        return 0.0
    return max(0.0, min(100.0, (ts - start).total_seconds() / total * 100.0))


def _tick_labels(start: datetime, end: datetime, max_ticks: int = 12) -> list[str]:
    """Evenly spaced time labels; include date when the span is more than one calendar day."""
    total_sec = (end - start).total_seconds()
    if total_sec <= 0:
        return [start.strftime("%H:%M")]
    span_days = total_sec / 86400.0
    n = max(2, min(max_ticks, 12))
    labels: list[str] = []
    for i in range(n):
        frac = i / (n - 1) if n > 1 else 0.0
        t = start + timedelta(seconds=total_sec * frac)
        if span_days <= 1.0:
            labels.append(t.strftime("%H:%M"))
        else:
            labels.append(t.strftime("%d %b %H:%M"))
    return labels


@router.get("/timeline", response_class=HTMLResponse)
async def timeline_page(
    request: Request,
    session: AsyncSession = Depends(get_db),
    time_from: str | None = Query(None, alias="from"),
    time_to: str | None = Query(None, alias="to"),
    preset: str = "",
    device_id: int | None = Query(None),
):
    now = datetime.utcnow()
    default_start = datetime(now.year, now.month, now.day) - timedelta(days=1)
    default_end = default_start + timedelta(hours=8)

    if preset == "24h":
        start = now - timedelta(hours=24)
        end = now
    elif preset == "night":
        # Last calendar night window (UTC): yesterday 00:00–08:00 (matches seeded “incident” day)
        today_midnight = datetime(now.year, now.month, now.day)
        start = today_midnight - timedelta(days=1)
        end = start + timedelta(hours=8)
    elif preset == "week":
        start = now - timedelta(days=7)
        end = now
    else:
        start = _parse_dt(time_from, default_start)
        end = _parse_dt(time_to, default_end)

    stmt = select(Device).options(selectinload(Device.person), selectinload(Device.signals))
    if device_id is not None:
        stmt = stmt.where(Device.id == device_id)
    devices = (await session.execute(stmt)).scalars().unique().all()

    lanes: list[dict] = []
    unknown_cluster = 0

    for d in devices:
        sigs = [s for s in (d.signals or []) if s.id]
        if not sigs:
            continue
        sids = [s.id for s in sigs]
        sight_rows = (
            await session.execute(
                select(Sighting).where(
                    Sighting.signal_id.in_(sids),
                    Sighting.timestamp >= start,
                    Sighting.timestamp <= end,
                )
            )
        ).scalars().all()
        if not sight_rows:
            continue

        t_min = min(sv.timestamp for sv in sight_rows)
        t_max = max(sv.timestamp for sv in sight_rows)
        left = _pct(t_min, start, end)
        width = max(0.5, _pct(t_max, start, end) - left)

        alert = d.person_id is None or (
            await session.execute(
                select(Tag).where(
                    Tag.target_type == TagTarget.device,
                    Tag.target_id == d.id,
                    Tag.name.in_(("unknown", "suspect")),
                )
            )
        ).first() is not None

        if alert:
            unknown_cluster += 1

        if d.person:
            sub = f"{d.person.label} — {format_signal_types(sigs)}"
        else:
            sub = format_signal_types(sigs)

        lanes.append(
            {
                "device_id": d.id,
                "title": d.name,
                "subtitle": sub,
                "alert": alert,
                "bars": [{"left": left, "width": width, "alert": alert}],
            }
        )

    cluster_note = ""
    if unknown_cluster >= 2:
        cluster_note = (
            f"{start.strftime('%d %b %H:%M')}–{end.strftime('%H:%M')} — "
            f"{unknown_cluster} unknown devices with activity in this window."
        )

    if device_id is not None and len(devices) == 1:
        dn = devices[0].name
        if start.date() == end.date():
            summary = (
                f"{dn}: tussen {start.strftime('%H:%M')} en {end.strftime('%H:%M')} "
                f"op {start.strftime('%d %b %Y')} (dit device)."
            )
        else:
            summary = (
                f"{dn}: tussen {start.strftime('%d %b %Y %H:%M')} en {end.strftime('%d %b %Y %H:%M')} "
                f"(dit device)."
            )
    elif start.date() == end.date():
        summary = (
            f"Between {start.strftime('%H:%M')} and {end.strftime('%H:%M')} "
            f"on {start.strftime('%d %b %Y')}: "
            f"{len(lanes)} entities with RF activity in range."
        )
    else:
        summary = (
            f"Between {start.strftime('%d %b %Y %H:%M')} and {end.strftime('%d %b %Y %H:%M')}: "
            f"{len(lanes)} entities with RF activity in range."
        )

    hour_labels = _tick_labels(start, end, max_ticks=12)

    ctx = {
        "active": "timeline",
        "start": start,
        "end": end,
        "lanes": lanes,
        "cluster_note": cluster_note,
        "summary": summary,
        "hour_labels": hour_labels,
        "preset": preset,
        "device_id": device_id,
    }
    if request.headers.get("hx-request") == "true":
        return templates.TemplateResponse(request, "partials/timeline_body.html", ctx)
    return templates.TemplateResponse(request, "timeline.html", ctx)
