"""Seed database with standalone demo data (mock mode)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from rf_watcher.models import (
    Device,
    DeviceType,
    Person,
    Signal,
    SignalType,
    Sighting,
    Tag,
    TagTarget,
)


async def is_seeded(session: AsyncSession) -> bool:
    r = await session.execute(select(func.count()).select_from(Person))
    return (r.scalar_one() or 0) > 0


async def clear_demo_data(session: AsyncSession) -> None:
    """Remove all rows so `seed_demo_data` can run again (respects FK order)."""
    await session.execute(delete(Sighting))
    await session.execute(delete(Tag))
    await session.execute(delete(Signal))
    await session.execute(delete(Device))
    await session.execute(delete(Person))
    await session.commit()


async def seed_demo_data(session: AsyncSession) -> None:
    """Idempotent: skip if persons already exist."""
    if await is_seeded(session):
        return

    now = datetime.utcnow()
    # Demo “yesterday” window (UTC) — aligns with timeline night/week presets
    base = datetime(now.year, now.month, now.day) - timedelta(days=1)
    incident_start = base + timedelta(hours=3, minutes=15)
    # Live observation time (Kismet-style: latest packet updates last_seen)
    t_live = now - timedelta(minutes=2)

    p_jansen = Person(
        name="P. Jansen",
        label="Neighbor",
        color="#9FE1CB",
        notes="Neighbor — iPhone + Tesla",
    )
    p_vries = Person(
        name="Mrs. De Vries",
        label="Neighbor",
        color="#B5D4F4",
        notes="Neighbor — iPhone",
    )
    p_self = Person(
        name="Home",
        label="Self",
        color="#EAF3DE",
        notes="Own sensors",
    )
    session.add(p_jansen)
    session.add(p_vries)
    session.add(p_self)
    await session.flush()

    d_iphone_j = Device(
        name="iPhone (neighbor)",
        device_type=DeviceType.phone,
        person_id=p_jansen.id,
        notes="Wi-Fi + BLE",
    )
    d_tesla = Device(
        name="Tesla Model 3",
        device_type=DeviceType.car,
        person_id=p_jansen.id,
        notes="BT Classic + 4x TPMS",
    )
    d_iphone_dv = Device(
        name="iPhone De Vries",
        device_type=DeviceType.phone,
        person_id=p_vries.id,
        notes="",
    )
    d_weather = Device(
        name="Garden weather station",
        device_type=DeviceType.sensor,
        person_id=p_self.id,
        notes="rtl_433",
    )
    d_unknown_wear = Device(
        name="Unknown wearable",
        device_type=DeviceType.watch,
        person_id=None,
        notes="BLE only",
    )
    d_samsung = Device(
        name="Samsung Galaxy",
        device_type=DeviceType.phone,
        person_id=None,
        notes="",
    )
    d_xiaomi = Device(
        name="Xiaomi Mi Band 7",
        device_type=DeviceType.watch,
        person_id=None,
        notes="",
    )
    d_ble_unk = Device(
        name="Unknown BLE device",
        device_type=DeviceType.unknown,
        person_id=None,
        notes="",
    )
    for d in (
        d_iphone_j,
        d_tesla,
        d_iphone_dv,
        d_weather,
        d_unknown_wear,
        d_samsung,
        d_xiaomi,
        d_ble_unk,
    ):
        session.add(d)
    await session.flush()

    # Signals — first_seen/last_seen set from sightings after flush (Kismet rollups)
    _ph = now
    # Signals — Jansen iPhone (3)
    s_j_w24 = Signal(
        kismet_key="k-w24-1",
        mac_or_id="A4:83:E7:12:34:42",
        signal_type=SignalType.wifi_24,
        vendor="Apple",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_iphone_j.id,
        meta={"probe_ssids": ["HomeNet", "Office_WiFi"]},
    )
    s_j_w5 = Signal(
        kismet_key="k-w5-1",
        mac_or_id="A4:83:E7:12:34:43",
        signal_type=SignalType.wifi_5,
        vendor="Apple",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_iphone_j.id,
    )
    s_j_ble = Signal(
        kismet_key="k-ble-1",
        mac_or_id="A4:83:E7:12:34:44",
        signal_type=SignalType.ble,
        vendor="Apple",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_iphone_j.id,
    )
    # Tesla
    s_t_bt = Signal(
        kismet_key="k-bt-1",
        mac_or_id="54:2A:1F:AA:BB:01",
        signal_type=SignalType.bt_classic,
        vendor="Tesla Motors",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_tesla.id,
    )
    tpms_ids = ["0x3A91C", "0x3A91D", "0x3A91E", "0x3A91F"]
    s_tpms = []
    for tid in tpms_ids:
        s_tpms.append(
            Signal(
                kismet_key=f"k-tpms-{tid}",
                mac_or_id=tid,
                signal_type=SignalType.tpms,
                vendor="Tesla Motors",
                first_seen=_ph,
                last_seen=_ph,
                device_id=d_tesla.id,
                meta={"pressure_kpa": 220},
            )
        )
    # De Vries
    s_dv_w = Signal(
        kismet_key="k-dv-w",
        mac_or_id="78:D2:94:11:22:6F",
        signal_type=SignalType.wifi_24,
        vendor="Apple",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_iphone_dv.id,
    )
    s_dv_b = Signal(
        kismet_key="k-dv-b",
        mac_or_id="78:D2:94:11:22:70",
        signal_type=SignalType.ble,
        vendor="Apple",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_iphone_dv.id,
    )
    # Weather
    s_ws = Signal(
        kismet_key="k-rtl-1",
        mac_or_id="rtl_433:0x7A3F",
        signal_type=SignalType.rtl433,
        vendor="Bresser",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_weather.id,
        meta={"model": "weather_station"},
    )
    # Unassigned devices' signals
    s_sam = Signal(
        kismet_key="k-sam",
        mac_or_id="B2:F1:AA:BB:CC:7A",
        signal_type=SignalType.wifi_24,
        vendor="Samsung",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_samsung.id,
    )
    s_xia = Signal(
        kismet_key="k-xia",
        mac_or_id="C8:47:AA:BB:CC:1B",
        signal_type=SignalType.ble,
        vendor="Xiaomi",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_xiaomi.id,
    )
    s_ble_u = Signal(
        kismet_key="k-bleu",
        mac_or_id="D4:22:AA:BB:CC:9E",
        signal_type=SignalType.ble,
        vendor="Unknown",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_ble_unk.id,
    )
    s_wear = Signal(
        kismet_key="k-wear",
        mac_or_id="C8:47:DD:EE:FF:02",
        signal_type=SignalType.ble,
        vendor="Xiaomi",
        first_seen=_ph,
        last_seen=_ph,
        device_id=d_unknown_wear.id,
    )

    # Loose signals (no device) — grouping column
    loose = [
        Signal(
            kismet_key="k-loose-1",
            mac_or_id="B2:F1:11:22:33:44",
            signal_type=SignalType.wifi_24,
            vendor="Samsung",
            first_seen=_ph,
            last_seen=_ph,
            device_id=None,
        ),
        Signal(
            kismet_key="k-loose-2",
            mac_or_id="C8:47:11:22:33:55",
            signal_type=SignalType.ble,
            vendor="Xiaomi",
            first_seen=_ph,
            last_seen=_ph,
            device_id=None,
        ),
        Signal(
            kismet_key="k-loose-3",
            mac_or_id="D4:22:11:22:33:66",
            signal_type=SignalType.ble,
            vendor="Unknown",
            first_seen=_ph,
            last_seen=_ph,
            device_id=None,
        ),
    ]
    for t in ("0x8B21", "0x8B22", "0x8B23", "0x8B24"):
        loose.append(
            Signal(
                kismet_key=f"k-loose-tpms-{t}",
                mac_or_id=t,
                signal_type=SignalType.tpms,
                vendor="",
                first_seen=_ph,
                last_seen=_ph,
                device_id=None,
            )
        )
    loose.append(
        Signal(
            kismet_key="k-loose-4",
            mac_or_id="F2:9A:11:22:33:03",
            signal_type=SignalType.wifi_24,
            vendor="",
            first_seen=_ph,
            last_seen=_ph,
            device_id=None,
        )
    )

    all_signals = [
        s_j_w24,
        s_j_w5,
        s_j_ble,
        s_t_bt,
        *s_tpms,
        s_dv_w,
        s_dv_b,
        s_ws,
        s_sam,
        s_xia,
        s_ble_u,
        s_wear,
        *loose,
    ]
    for s in all_signals:
        session.add(s)
    await session.flush()

    # Sightings drive truth; first_seen/last_seen on Signal = min/max timestamp (like Kismet rollups)
    scheduled: list[tuple[Signal, datetime, int, str]] = []

    def sched(sig: Signal, ts: datetime, rssi: int = -65, channel: str = "6") -> None:
        scheduled.append((sig, ts, rssi, channel))

    # Jansen + Tesla — yesterday window + live packet
    for sig in (s_j_w24, s_j_w5, s_j_ble, s_t_bt, *s_tpms):
        sched(sig, base + timedelta(hours=1))
        sched(sig, incident_start + timedelta(minutes=5), -55)
        sched(sig, t_live, -62)

    # TPMS wheel 0 — extra packet at incident (cluster narrative)
    sched(s_tpms[0], incident_start, -58)

    # De Vries — two bursts + live
    for sig in (s_dv_w, s_dv_b):
        sched(sig, base + timedelta(hours=1))
        sched(sig, base + timedelta(hours=8))
        sched(sig, t_live, -64)

    # rtl_433 weather — periodic + live
    sched(s_ws, base + timedelta(hours=2), -70)
    sched(s_ws, base + timedelta(hours=14), -71)
    sched(s_ws, t_live, -68)

    # Samsung — post + incident + live
    sched(s_sam, base + timedelta(hours=5, minutes=30), -66)
    sched(s_sam, incident_start, -58)
    sched(s_sam, t_live, -60)

    # Xiaomi band — incident + live
    sched(s_xia, incident_start, -58)
    sched(s_xia, t_live, -55)

    # Unknown BLE — incident + live (was missing sightings)
    sched(s_ble_u, incident_start, -60)
    sched(s_ble_u, t_live, -62)

    # Unknown wearable — overnight burst + live
    sched(s_wear, base + timedelta(hours=6), -75)
    sched(s_wear, t_live, -72)

    # Loose signals — one historical + one live each (grouping column)
    t_loose_hist = base + timedelta(hours=4)
    for ls in loose:
        sched(ls, t_loose_hist, -68)
        sched(ls, t_live, -66)

    for sig, ts, rssi, channel in scheduled:
        session.add(Sighting(signal_id=sig.id, timestamp=ts, rssi=rssi, channel=channel))

    by_sig_id: defaultdict[int, list[datetime]] = defaultdict(list)
    for sig, ts, _rssi, _ch in scheduled:
        by_sig_id[sig.id].append(ts)

    for sig in all_signals:
        times = by_sig_id.get(sig.id)
        if not times:
            continue
        sig.first_seen = min(times)
        sig.last_seen = max(times)
        session.add(sig)

    # Tags
    tags_rows = [
        Tag(name="neighbor", target_type=TagTarget.device, target_id=d_iphone_j.id),
        Tag(name="neighbor", target_type=TagTarget.device, target_id=d_tesla.id),
        Tag(name="vehicle", target_type=TagTarget.device, target_id=d_tesla.id),
        Tag(name="unknown", target_type=TagTarget.device, target_id=d_samsung.id),
        Tag(name="suspect", target_type=TagTarget.device, target_id=d_xiaomi.id),
        Tag(name="self", target_type=TagTarget.device, target_id=d_weather.id),
        Tag(name="sensor", target_type=TagTarget.device, target_id=d_weather.id),
        Tag(name="unknown", target_type=TagTarget.device, target_id=d_ble_unk.id),
        Tag(name="nightly", target_type=TagTarget.device, target_id=d_ble_unk.id),
    ]
    for t in tags_rows:
        session.add(t)

    await session.commit()
