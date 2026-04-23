"""Server-side context for device detail: visits, RSSI chart, patterns."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median

from sqlalchemy import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from rf_watcher.models import DeviceType, Signal, Sighting, SignalType

VISIT_GAP_MINUTES = 30
MIN_VISIT_SECONDS = 120
CHART_BUCKETS = 48
PATTERN_LOOKBACK_DAYS = 60
RSSI_FLOOR = -90
RSSI_CEIL = -40


def device_type_label_nl(dt: DeviceType) -> str:
    m = {
        DeviceType.phone: "Telefoon",
        DeviceType.tablet: "Tablet",
        DeviceType.watch: "Smartwatch",
        DeviceType.car: "Auto",
        DeviceType.sensor: "Sensor",
        DeviceType.computer: "Computer",
        DeviceType.unknown: "Onbekend",
    }
    return m.get(dt, dt.value)


def dominant_vendor(signals: list[Signal]) -> str:
    vendors = [s.vendor.strip() for s in signals if s.vendor and s.vendor.strip()]
    if not vendors:
        return "—"
    counts: dict[str, int] = {}
    for v in vendors:
        counts[v] = counts.get(v, 0) + 1
    return max(counts, key=counts.get)


def signal_title_nl(s: Signal) -> str:
    labels = {
        SignalType.wifi_24: "Wi-Fi 2.4 GHz",
        SignalType.wifi_5: "Wi-Fi 5 GHz",
        SignalType.ble: "BLE",
        SignalType.bt_classic: "Bluetooth Classic",
        SignalType.tpms: "TPMS",
        SignalType.rtl433: "433 MHz",
    }
    return labels.get(s.signal_type, s.signal_type.value)


def signal_detail_line(s: Signal) -> str:
    """Second line: MAC / ID / meta."""
    return s.mac_or_id


def signal_meta_line(s: Signal) -> str:
    parts: list[str] = []
    st = s.signal_type
    if st in (SignalType.wifi_24, SignalType.wifi_5):
        parts.append("Wi-Fi")
    elif st == SignalType.ble:
        parts.append("BLE")
    elif st == SignalType.bt_classic:
        parts.append("Infotainment")
    elif st in (SignalType.tpms, SignalType.rtl433):
        parts.append("433 MHz")
    if s.meta and isinstance(s.meta, dict):
        if "interval" in s.meta:
            parts.append(f"elke {s.meta['interval']}s")
    if not parts:
        parts.append(s.signal_type.value.replace("_", " "))
    return " — ".join(parts[:3])


def segment_visit_ranges(
    timestamps: list[datetime], gap_minutes: int = VISIT_GAP_MINUTES
) -> list[tuple[datetime, datetime]]:
    if not timestamps:
        return []
    ts = sorted(timestamps)
    gap = timedelta(minutes=gap_minutes)
    ranges: list[tuple[datetime, datetime]] = []
    start = ts[0]
    prev = ts[0]
    for t in ts[1:]:
        if t - prev > gap:
            ranges.append((start, prev))
            start = t
        prev = t
    ranges.append((start, prev))
    return ranges


def _rssi_bar_width_pct(rssi: int) -> float:
    r = max(RSSI_FLOOR, min(RSSI_CEIL, rssi))
    return max(8.0, min(100.0, (r - RSSI_FLOOR) / (RSSI_CEIL - RSSI_FLOOR) * 100.0))


async def total_sightings_count(session: AsyncSession, signal_ids: list[int]) -> int:
    if not signal_ids:
        return 0
    r = await session.execute(
        select(func.count()).select_from(Sighting).where(Sighting.signal_id.in_(signal_ids))
    )
    return int(r.scalar_one() or 0)


async def load_sightings_in_range(
    session: AsyncSession,
    signal_ids: list[int],
    start: datetime,
    end: datetime,
) -> list[Sighting]:
    if not signal_ids:
        return []
    rows = (
        await session.execute(
            select(Sighting)
            .where(
                Sighting.signal_id.in_(signal_ids),
                Sighting.timestamp >= start,
                Sighting.timestamp <= end,
            )
            .order_by(Sighting.timestamp)
        )
    ).scalars().all()
    return list(rows)


def chart_buckets_24h(sightings: list[Sighting], now: datetime, n_buckets: int = CHART_BUCKETS) -> list[dict]:
    """Each bucket: left_pct (0-100), height_pct (0-100), optional label."""
    start = now - timedelta(hours=24)
    total_sec = 24 * 3600
    bucket_sec = total_sec / n_buckets
    buckets: list[dict[str, float]] = [{"max_rssi": None} for _ in range(n_buckets)]
    for sv in sightings:
        if sv.timestamp < start or sv.timestamp > now:
            continue
        rel = (sv.timestamp - start).total_seconds()
        i = min(n_buckets - 1, max(0, int(rel / bucket_sec)))
        cur = buckets[i]["max_rssi"]
        if cur is None or sv.rssi > cur:
            buckets[i]["max_rssi"] = sv.rssi

    out: list[dict] = []
    for i, b in enumerate(buckets):
        left_pct = (i / n_buckets) * 100
        mr = b["max_rssi"]
        if mr is None:
            height_pct = 0.0
        else:
            height_pct = _rssi_bar_width_pct(int(mr))
        out.append({"left_pct": left_pct, "height_pct": height_pct})
    return out


@dataclass
class VisitRow:
    start: datetime
    end: datetime
    rssi_max: int
    fill_pct: float
    subline_nl: str
    time_label_nl: str
    is_open: bool


def _fmt_nl_short(dt: datetime) -> str:
    """e.g. 'vandaag 17:15' / 'gisteren 08:05' / '2 apr, 03:15'."""
    now = datetime.utcnow()
    d0 = now.date()
    d1 = (now - timedelta(days=1)).date()
    tdate = dt.date()
    hm = dt.strftime("%H:%M")
    if tdate == d0:
        return f"vandaag {hm}"
    if tdate == d1:
        return f"gisteren {hm}"
    months = "jan feb mrt apr mei jun jul aug sep okt nov dec".split()
    return f"{dt.day} {months[dt.month - 1]}, {hm}"


def _fmt_duration_nl(sec: float) -> str:
    if sec < 60:
        return f"{int(sec)}s"
    m = int(sec // 60)
    h, mm = divmod(m, 60)
    if h == 0:
        return f"{mm}m"
    return f"{h}u {mm}m"


def build_visit_rows(
    sightings: list[Sighting],
    now: datetime,
    in_range_minutes: int,
    limit: int = 8,
    offset: int = 0,
) -> tuple[list[VisitRow], int]:
    """Returns rows for recent visits + total visit count for pagination."""
    if not sightings:
        return [], 0
    svs_sorted = sorted(sightings, key=lambda s: s.timestamp)
    ts = [s.timestamp for s in svs_sorted]
    ranges = segment_visit_ranges(ts)
    visits: list[tuple[datetime, datetime, int]] = []
    for a, b in ranges:
        chunk = [s for s in svs_sorted if a <= s.timestamp <= b]
        if not chunk:
            continue
        dur = (b - a).total_seconds()
        # Single-sighting segments have dur==0; do not drop them when multiple ranges exist,
        # or "Recente sightings" stays empty for sparse devices (each ping is its own range).
        if dur < MIN_VISIT_SECONDS and len(ranges) > 1 and len(chunk) > 1:
            continue
        rmax = max(s.rssi for s in chunk)
        visits.append((a, b, rmax))

    total_visits = len(visits)
    visits.sort(key=lambda x: x[1], reverse=True)

    gap_open = timedelta(minutes=in_range_minutes)
    rows_out: list[VisitRow] = []
    for a, b, rmax in visits[offset : offset + limit]:
        is_open = (now - b) <= gap_open
        end_disp = now if is_open else b
        fill_pct = _rssi_bar_width_pct(rmax)
        if is_open:
            sub = f"↑ nu in bereik — continu sinds {a.strftime('%H:%M')}"
        else:
            sub = f"Aanwezig {a.strftime('%H:%M')} – {b.strftime('%H:%M')} ({_fmt_duration_nl((b - a).total_seconds())})"
        rows_out.append(
            VisitRow(
                start=a,
                end=end_disp,
                rssi_max=rmax,
                fill_pct=fill_pct,
                subline_nl=sub,
                time_label_nl=_fmt_nl_short(b if not is_open else now),
                is_open=is_open,
            )
        )
    return rows_out, total_visits


@dataclass
class PatternBlock:
    werkdagen_afwezig: str
    weekend_continu: str
    gem_aankomst: str
    gem_vertrek: str
    afwijkend_bezoek: str
    insufficient: bool


def build_patterns(
    sightings: list[Sighting], now: datetime
) -> PatternBlock:
    if len(sightings) < 15:
        return PatternBlock(
            werkdagen_afwezig="—",
            weekend_continu="—",
            gem_aankomst="—",
            gem_vertrek="—",
            afwijkend_bezoek="—",
            insufficient=True,
        )
    ts = [s.timestamp for s in sightings]
    ranges = segment_visit_ranges(ts)
    visits = [(a, b) for a, b in ranges if (b - a).total_seconds() >= MIN_VISIT_SECONDS]
    if len(visits) < 5:
        return PatternBlock(
            werkdagen_afwezig="—",
            weekend_continu="—",
            gem_aankomst="—",
            gem_vertrek="—",
            afwijkend_bezoek="—",
            insufficient=True,
        )

    arrivals: list[float] = []
    departures: list[float] = []
    days_seen: set[int] = set()
    night_hits: list[str] = []

    for a, b in visits:
        arrivals.append(a.hour * 3600 + a.minute * 60 + a.second)
        departures.append(b.hour * 3600 + b.minute * 60 + b.second)
        days_seen.add(a.weekday())
        days_seen.add(b.weekday())
        for s in (a, b):
            if 2 <= s.hour < 5 or (s.hour == 5 and s.minute == 0):
                months = "jan feb mrt apr mei jun jul aug sep okt nov dec".split()
                night_hits.append(f"{s.day} {months[s.month - 1]}, {s.strftime('%H:%M')}")

    def fmt_tod(seconds: float) -> str:
        h = int(seconds // 3600) % 24
        m = int((seconds % 3600) // 60)
        return f"{h:02d}:{m:02d}"

    ga = fmt_tod(median(arrivals)) if arrivals else "—"
    gv = fmt_tod(median(departures)) if departures else "—"

    sat_sun = (5 in days_seen) and (6 in days_seen)
    wk_end = "za + zo" if sat_sun else ("weekend" if (days_seen & {5, 6}) else "—")

    afw = "—"
    if night_hits:
        afw = f"{night_hits[-1]} !"

    return PatternBlock(
        werkdagen_afwezig="—",
        weekend_continu=wk_end,
        gem_aankomst=ga,
        gem_vertrek=gv,
        afwijkend_bezoek=afw,
        insufficient=False,
    )


def format_datetime_nl(dt: datetime | None) -> str:
    if not dt:
        return "—"
    months = "jan feb mrt apr mei jun jul aug sep okt nov dec".split()
    return f"{dt.day} {months[dt.month - 1]} {dt.year}, {dt.strftime('%H:%M')}"


def format_last_seen_nl(
    last_seen: datetime | None, in_range: bool, now: datetime
) -> str:
    if not last_seen:
        return "—"
    if in_range:
        mins = max(0, int((now - last_seen).total_seconds() / 60))
        return f"Nu — {mins} min geleden"
    return format_datetime_nl(last_seen)


async def avg_visit_duration_seconds(
    session: AsyncSession, signal_ids: list[int], since: datetime
) -> str:
    if not signal_ids:
        return "—"
    svs = await load_sightings_in_range(session, signal_ids, since, datetime.utcnow())
    if not svs:
        return "—"
    ts = [s.timestamp for s in svs]
    ranges = segment_visit_ranges(ts)
    durations = [
        (b - a).total_seconds() for a, b in ranges if (b - a).total_seconds() >= MIN_VISIT_SECONDS
    ]
    if not durations:
        return "—"
    avg = sum(durations) / len(durations)
    return _fmt_duration_nl(avg)


async def max_rssi_by_signal_id(session: AsyncSession, signal_ids: list[int]) -> dict[int, int]:
    if not signal_ids:
        return {}
    rows = (
        await session.execute(
            select(Sighting.signal_id, func.max(Sighting.rssi))
            .where(Sighting.signal_id.in_(signal_ids))
            .group_by(Sighting.signal_id)
        )
    ).all()
    return {int(r[0]): int(r[1]) for r in rows if r[0] is not None}
