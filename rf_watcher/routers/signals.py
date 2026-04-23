from __future__ import annotations  # noqa: E402

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload
from sqlmodel.ext.asyncio.session import AsyncSession

from rf_watcher.config import settings
from rf_watcher.database import get_db
from rf_watcher.models import Signal, SignalType, Sighting
from rf_watcher.templating import templates

router = APIRouter(tags=["signals"])

_TYPE_LABELS: dict[str, str] = {
    "wifi_24": "Wi-Fi 2.4",
    "wifi_5": "Wi-Fi 5",
    "ble": "BLE",
    "bt_classic": "BT Classic",
    "tpms": "TPMS",
    "rtl433": "rtl_433",
}

_TYPE_COLORS: dict[str, str] = {
    "wifi_24": "#378ADD",
    "wifi_5": "#7F77DD",
    "ble": "#1D9E75",
    "bt_classic": "#D4537E",
    "tpms": "#D85A30",
    "rtl433": "#D85A30",
}


def _time_ago(dt: datetime | None, now: datetime) -> tuple[str, str]:
    """Returns (label, css_class)."""
    if not dt:
        return "—", ""
    diff = now - dt
    s = int(diff.total_seconds())
    if s < 0:
        return "—", ""
    if s < 60:
        return f"{s}s", "rf-sig-ago--live"
    if s < 3600:
        return f"{s // 60}m", "rf-sig-ago--live"
    if s < 86400:
        h = s // 3600
        m = (s % 3600) // 60
        return f"{h}u{m:02d}", "rf-sig-ago--warn"
    return f"{diff.days}d", "rf-sig-ago--old"


def _rssi_pct(rssi: int | None) -> int:
    if rssi is None:
        return 0
    pct = int((rssi + 90) / 50 * 100)
    return max(0, min(100, pct))


def _rssi_color(rssi: int | None) -> str:
    if rssi is None:
        return "#aaa"
    if rssi >= -60:
        return "#1D9E75"
    if rssi >= -75:
        return "#BA7517"
    return "#E24B4A"


def _meta_summary(s: Signal) -> str:
    m = s.meta or {}
    probes = m.get("probed_ssids") or m.get("probes") or m.get("probe_ssids")
    if probes:
        if isinstance(probes, list):
            probes = ", ".join(str(p) for p in probes)
        return f"Probes: {probes}"
    uuids = m.get("uuids") or m.get("uuid")
    if uuids:
        if isinstance(uuids, list):
            uuids = ", ".join(str(u) for u in uuids[:2])
        return f"UUID: {uuids}"
    name = m.get("name") or m.get("device_name")
    if name:
        return f"Name: {name}"
    model = m.get("model")
    if model:
        return f"Model: {model}"
    msg_type = m.get("type") or m.get("message_type")
    if msg_type:
        return f"Type: {msg_type}"
    return "—"


def _meta_subline(s: Signal) -> str:
    m = s.meta or {}
    parts: list[str] = []
    pressure = m.get("pressure_bar") or m.get("pressure_kPa")
    if pressure:
        parts.append(f"{pressure} bar")
    temp = m.get("temperature_C")
    if temp is not None:
        parts.append(f"{temp}°C")
    humidity = m.get("humidity")
    if humidity is not None:
        parts.append(f"{humidity}% RH")
    return " / ".join(parts)


@router.get("/signals", response_class=HTMLResponse)
async def signals_page(
    request: Request,
    session: AsyncSession = Depends(get_db),
    q: str = "",
    source: str = "",
    status: str = "",
    sort: str = "last_seen",
    page: int = Query(1, ge=1),
    page_size: int = 25,
):
    now = datetime.utcnow()
    in_range_cutoff = now - timedelta(minutes=settings.in_range_minutes)
    today_cutoff = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Base query
    stmt = select(Signal).options(selectinload(Signal.device))
    if q:
        qpat = f"%{q}%"
        stmt = stmt.where(
            or_(Signal.mac_or_id.ilike(qpat), Signal.vendor.ilike(qpat))
        )
    if source:
        try:
            stmt = stmt.where(Signal.signal_type == SignalType(source))
        except ValueError:
            pass

    if sort == "first_seen":
        stmt = stmt.order_by(Signal.first_seen.desc())
    elif sort == "vendor":
        stmt = stmt.order_by(Signal.vendor.asc(), Signal.last_seen.desc())
    else:
        stmt = stmt.order_by(Signal.last_seen.desc())

    all_signals = (await session.execute(stmt)).scalars().unique().all()

    # Bulk RSSI lookup
    rssi_map: dict[int, int | None] = {}
    sids = [s.id for s in all_signals if s.id]
    if sids:
        rows_rssi = (
            await session.execute(
                select(Sighting.signal_id, func.max(Sighting.rssi).label("mx"))
                .where(Sighting.signal_id.in_(sids))
                .group_by(Sighting.signal_id)
            )
        ).all()
        rssi_map = {r.signal_id: r.mx for r in rows_rssi}

    # Build rows with status filter
    rows_all: list[dict] = []
    for s in all_signals:
        last_seen = s.last_seen
        in_range = bool(last_seen and last_seen >= in_range_cutoff)
        rssi = rssi_map.get(s.id)

        if status == "active" and not in_range:
            continue
        if status == "unlinked" and s.device_id is not None:
            continue
        if status == "new" and (not s.first_seen or s.first_seen < today_cutoff):
            continue

        ago, ago_cls = _time_ago(last_seen, now)
        is_brand_new = bool(
            s.first_seen and s.first_seen >= today_cutoff
            and (now - s.first_seen).total_seconds() < 300
        )

        rows_all.append({
            "signal": s,
            "in_range": in_range,
            "rssi": rssi,
            "rssi_pct": _rssi_pct(rssi),
            "rssi_color": _rssi_color(rssi),
            "type_label": _TYPE_LABELS.get(s.signal_type.value, s.signal_type.value),
            "type_color": _TYPE_COLORS.get(s.signal_type.value, "#888"),
            "meta_summary": _meta_summary(s),
            "meta_subline": _meta_subline(s),
            "time_ago": ago,
            "time_ago_cls": ago_cls,
            "is_new": is_brand_new,
        })

    if sort == "rssi":
        rows_all.sort(key=lambda r: r["rssi"] if r["rssi"] is not None else -999, reverse=True)

    # Stats over full unfiltered table
    all_stats = (await session.execute(select(Signal))).scalars().all()
    stat_total = len(all_stats)
    stat_active = sum(1 for s in all_stats if s.last_seen and s.last_seen >= in_range_cutoff)
    stat_wifi = sum(1 for s in all_stats if s.signal_type.value in ("wifi_24", "wifi_5"))
    stat_ble = sum(1 for s in all_stats if s.signal_type.value in ("ble", "bt_classic"))
    stat_subghz = sum(1 for s in all_stats if s.signal_type.value in ("tpms", "rtl433"))

    total = len(rows_all)
    start = (page - 1) * page_size
    page_rows = rows_all[start: start + page_size]

    return templates.TemplateResponse(
        request,
        "signals.html",
        {
            "active": "signals",
            "rows": page_rows,
            "q": q,
            "source": source,
            "status": status,
            "sort": sort,
            "page": page,
            "page_size": page_size,
            "total": total,
            "stat_total": stat_total,
            "stat_active": stat_active,
            "stat_wifi": stat_wifi,
            "stat_ble": stat_ble,
            "stat_subghz": stat_subghz,
            "start_row": start + 1 if total else 0,
            "end_row": min(start + len(page_rows), total),
            "has_prev": page > 1,
            "has_next": start + len(page_rows) < total,
        },
    )
