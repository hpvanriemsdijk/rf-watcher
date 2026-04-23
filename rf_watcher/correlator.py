"""Signal→device correlation suggestions (co-occurrence heuristic)."""

from __future__ import annotations

import bisect
from datetime import timedelta

from sqlalchemy import select
from sqlmodel.ext.asyncio.session import AsyncSession

from rf_watcher.models import Signal, Sighting

# Device sighting must have a partner on candidate within this window (seconds).
WINDOW_SEC = 180
# Minimum ratio of matched device sightings to total (sample capped).
MIN_RATIO = 0.72
MAX_DEVICE_SAMPLES = 400
MAX_CANDIDATES = 80


def _match_ratio(dev_ts: list, cand_sorted: list, win_sec: int) -> float:
    if not dev_ts or not cand_sorted:
        return 0.0
    win = timedelta(seconds=win_sec)
    matched = 0
    for t in dev_ts:
        lo = bisect.bisect_left(cand_sorted, t - win)
        ok = lo < len(cand_sorted) and cand_sorted[lo] <= t + win
        if not ok and lo > 0 and t - cand_sorted[lo - 1] <= win:
            ok = True
        if ok:
            matched += 1
    return matched / len(dev_ts)


async def find_correlation_suggestion(
    session: AsyncSession,
    device_id: int,
    device_signal_ids: list[int],
) -> dict | None:
    """
    Returns { "signal_id": int, "mac_or_id": str, "overlap_pct": int } or None.
    Only considers unassigned signals (device_id IS NULL).
    """
    del device_id  # reserved for future filtering (e.g. rejected pairs table)

    if not device_signal_ids:
        return None

    dev_sightings = (
        await session.execute(
            select(Sighting.timestamp)
            .where(Sighting.signal_id.in_(device_signal_ids))
            .order_by(Sighting.timestamp.desc())
            .limit(MAX_DEVICE_SAMPLES)
        )
    ).scalars().all()
    if len(dev_sightings) < 12:
        return None

    dev_ts = sorted(set(dev_sightings))
    n_dev = len(dev_ts)

    loose = (
        await session.execute(
            select(Signal)
            .where(Signal.device_id.is_(None))
            .order_by(Signal.last_seen.desc())
            .limit(MAX_CANDIDATES)
        )
    ).scalars().all()

    best: dict | None = None
    best_ratio = 0.0

    for cand in loose:
        if not cand.id:
            continue
        if cand.id in device_signal_ids:
            continue

        cand_ts_rows = (
            await session.execute(
                select(Sighting.timestamp)
                .where(Sighting.signal_id == cand.id)
                .order_by(Sighting.timestamp.desc())
                .limit(600)
            )
        ).scalars().all()
        if len(cand_ts_rows) < 8:
            continue

        cand_sorted = sorted(cand_ts_rows)
        ratio = _match_ratio(dev_ts, cand_sorted, WINDOW_SEC)
        if ratio >= MIN_RATIO and ratio > best_ratio:
            best_ratio = ratio
            pct = min(99, int(round(ratio * 100)))
            best = {"signal_id": cand.id, "mac_or_id": cand.mac_or_id, "overlap_pct": pct}

    return best
