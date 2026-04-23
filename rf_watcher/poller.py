"""Kismet REST poller — disabled when mock_mode is True."""

from __future__ import annotations

import json as json_lib
import logging
from datetime import datetime, timezone

import httpx
from sqlmodel import select

from rf_watcher.config import settings
from rf_watcher.database import async_session_maker
from rf_watcher.fingerprint import lookup_vendor
from rf_watcher.models import Signal, SignalType, Sighting

log = logging.getLogger(__name__)

_FIELDS = [
    "kismet.device.base.key",
    "kismet.device.base.macaddr",
    "kismet.device.base.phyname",
    "kismet.device.base.signal",
    "kismet.device.base.first_time",
    "kismet.device.base.last_time",
    "kismet.device.base.channel",
    "kismet.device.base.manuf",
    "kismet.device.base.frequency",
]


def _signal_type(phyname: str, channel: str, frequency: float) -> SignalType:
    phy = phyname.lower()
    if "802.11" in phy or phy == "ieee802.11":
        try:
            ch = int(channel)
        except (ValueError, TypeError):
            ch = 0
        # Channels 36+ are 5 GHz; frequency > 3 GHz also indicates 5 GHz
        if ch >= 36 or frequency >= 3_000_000:
            return SignalType.wifi_5
        return SignalType.wifi_24
    if phy in ("btle", "bt le", "bluetooth le"):
        return SignalType.ble
    if phy == "bluetooth":
        return SignalType.bt_classic
    if "tpms" in phy:
        return SignalType.tpms
    if "rtl" in phy or "433" in phy:
        return SignalType.rtl433
    return SignalType.wifi_24


async def _upsert_signal(
    session,
    kismet_key: str,
    mac: str,
    sig_type: SignalType,
    vendor: str,
    first_ts: datetime,
    last_ts: datetime,
) -> Signal:
    result = await session.exec(select(Signal).where(Signal.kismet_key == kismet_key))
    sig = result.first()
    if sig is None:
        # Fall back to mac lookup for signals that lack a stable key
        result2 = await session.exec(select(Signal).where(Signal.mac_or_id == mac))
        sig = result2.first()

    if sig is None:
        sig = Signal(
            kismet_key=kismet_key,
            mac_or_id=mac,
            signal_type=sig_type,
            vendor=vendor,
            first_seen=first_ts,
            last_seen=last_ts,
        )
        session.add(sig)
    else:
        sig.last_seen = last_ts
        if vendor and not sig.vendor:
            sig.vendor = vendor
        if kismet_key and not sig.kismet_key:
            sig.kismet_key = kismet_key
        session.add(sig)

    return sig


async def poll_kismet_once() -> None:
    if settings.mock_mode:
        return

    cutoff = settings.poll_interval_seconds * 3  # fetch devices active in last N seconds

    try:
        async with httpx.AsyncClient(
            base_url=settings.kismet_url,
            auth=(settings.kismet_username, settings.kismet_password),
            timeout=10.0,
        ) as client:
            resp = await client.post(
                "/devices/views/all/devices.json",
                data={"json": json_lib.dumps({"fields": _FIELDS, "last_time": -cutoff})},
            )
            resp.raise_for_status()
            devices = resp.json()
    except Exception as exc:
        log.warning("Kismet poll failed: %s", exc)
        return

    if not isinstance(devices, list):
        log.warning("Unexpected Kismet response type: %s", type(devices))
        return

    now = datetime.now(tz=timezone.utc)

    async with async_session_maker() as session:
        for dev in devices:
            try:
                kismet_key = dev.get("kismet.device.base.key", "")
                mac = dev.get("kismet.device.base.macaddr", "").upper()
                phyname = dev.get("kismet.device.base.phyname", "")
                channel = str(dev.get("kismet.device.base.channel", ""))
                frequency = float(dev.get("kismet.device.base.frequency", 0))
                manuf = dev.get("kismet.device.base.manuf", "")
                first_time = dev.get("kismet.device.base.first_time", 0)
                last_time = dev.get("kismet.device.base.last_time", 0)
                signal_obj = dev.get("kismet.device.base.signal", {}) or {}
                rssi = int(signal_obj.get("kismet.common.signal.last_signal", -100))

                if not mac:
                    continue

                vendor = manuf or lookup_vendor(mac)
                sig_type = _signal_type(phyname, channel, frequency)
                first_ts = datetime.fromtimestamp(first_time, tz=timezone.utc) if first_time else now
                last_ts = datetime.fromtimestamp(last_time, tz=timezone.utc) if last_time else now

                sig = await _upsert_signal(session, kismet_key, mac, sig_type, vendor, first_ts, last_ts)
                await session.flush()  # ensure sig.id is populated

                sighting = Sighting(
                    signal_id=sig.id,
                    timestamp=last_ts,
                    rssi=rssi,
                    channel=channel,
                )
                session.add(sighting)

            except Exception as exc:
                log.warning("Error processing device %s: %s", dev.get("kismet.device.base.macaddr"), exc)

        await session.commit()

    log.debug("Poll complete: %d devices ingested", len(devices))


def schedule_poller(scheduler: object) -> None:
    if settings.mock_mode:
        return
    scheduler.add_job(
        poll_kismet_once,
        "interval",
        seconds=settings.poll_interval_seconds,
        id="kismet_poll",
        replace_existing=True,
        misfire_grace_time=settings.poll_interval_seconds,
    )
