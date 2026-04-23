"""Unit tests for device detail visit aggregation."""

from datetime import datetime, timedelta

from rf_watcher.device_detail_ctx import build_visit_rows
from rf_watcher.models import Sighting


def test_build_visit_rows_includes_sparse_single_ping_visits():
    """Multiple ranges of one sighting each must not all be filtered out (dur was 0 < MIN_VISIT_SECONDS)."""
    now = datetime(2025, 4, 1, 12, 0, 0)
    t1 = now - timedelta(days=1)
    t2 = now - timedelta(days=3)
    svs = [
        Sighting(id=1, signal_id=1, timestamp=t1, rssi=-70, channel=""),
        Sighting(id=2, signal_id=1, timestamp=t2, rssi=-72, channel=""),
    ]
    rows, total = build_visit_rows(svs, now, in_range_minutes=15, limit=8, offset=0)
    assert total == 2
    assert len(rows) == 2
