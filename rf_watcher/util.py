"""Shared helpers for UI."""

from __future__ import annotations

from datetime import datetime, timedelta

from rf_watcher.models import Device, Signal, SignalType


def format_signal_types(signals: list[Signal]) -> str:
    if not signals:
        return "—"
    labels: dict[SignalType, str] = {
        SignalType.wifi_24: "Wi-Fi 2.4",
        SignalType.wifi_5: "Wi-Fi 5",
        SignalType.ble: "BLE",
        SignalType.bt_classic: "BT",
        SignalType.tpms: "TPMS",
        SignalType.rtl433: "433 MHz",
    }
    parts: list[str] = []
    for st in sorted({s.signal_type for s in signals}, key=lambda x: x.value):
        parts.append(labels.get(st, st.value))
    if len(parts) == 1:
        return parts[0].replace("Wi-Fi 2.4", "Wi-Fi")
    return " + ".join(parts[:4]) + ("…" if len(parts) > 4 else "")


def rssi_strength_class(rssi: int | None) -> str:
    if rssi is None:
        return "weak"
    if rssi >= -55:
        return "strong"
    if rssi >= -70:
        return "medium"
    return "weak"


def device_mac_summary(signals: list[Signal]) -> str:
    if not signals:
        return "—"
    tpms = [s for s in signals if s.signal_type == SignalType.tpms]
    if len(tpms) >= 2:
        return "TPMS: " + " / ".join(s.mac_or_id for s in tpms[:4])
    if any(s.signal_type == SignalType.rtl433 for s in signals):
        s = next(x for x in signals if x.signal_type == SignalType.rtl433)
        return f"rtl_433 id: {s.mac_or_id}"
    return signals[0].mac_or_id


def is_in_range(last_seen: datetime | None, minutes: int) -> bool:
    if last_seen is None:
        return False
    return datetime.utcnow() - last_seen <= timedelta(minutes=minutes)
