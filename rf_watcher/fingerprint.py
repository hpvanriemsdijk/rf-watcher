"""OUI and metadata enrichment for signals (minimal stub for mock mode)."""

from __future__ import annotations

from manuf import manuf as ManufLookup


_m: ManufLookup | None = None


def get_manuf() -> ManufLookup:
    global _m
    if _m is None:
        _m = ManufLookup()
    return _m


def lookup_vendor(mac: str) -> str:
    """Return vendor string from MAC OUI, or empty if unknown."""
    if len(mac) < 8 or ":" not in mac:
        return ""
    try:
        return get_manuf().get_manuf(mac) or ""
    except Exception:
        return ""
