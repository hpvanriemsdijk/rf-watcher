#!/usr/bin/env python3
"""HTTP smoke checks for RF Watcher (run with server optional — uses TestClient if no --url)."""

from __future__ import annotations

import argparse
import sys


def run_with_test_client() -> int:
    from starlette.testclient import TestClient

    from rf_watcher.main import app

    checks = [
        ("/health", None),
        ("/devices", "Total devices"),
        ("/devices/1", "rf-device-detail"),
        ("/timeline?preset=night", "timeline-lanes"),
        ("/timeline?preset=24h&device_id=1", "timeline-lanes"),
        ("/persons/1", "Apparaten"),
        ("/grouping", "loose-signals"),
        ("/settings", "mock-banner"),
        ("/api/export?from=2025-04-02T00:00&to=2025-04-02T23:59", "timestamp"),
    ]
    with TestClient(app) as client:
        for path, needle in checks:
            r = client.get(path)
            if r.status_code != 200:
                print(f"FAIL {path} -> {r.status_code}", file=sys.stderr)
                return 1
            if needle and needle.lower() not in r.text.lower():
                print(f"FAIL {path} missing {needle!r}", file=sys.stderr)
                return 1
            print(f"ok  {path}")
    return 0


def run_with_url(base: str) -> int:
    import urllib.request

    base = base.rstrip("/")
    paths = [
        "/health",
        "/devices",
        "/timeline",
        "/grouping",
        "/settings",
        "/api/export?from=2025-04-02T00:00&to=2025-04-02T23:59",
    ]
    for p in paths:
        url = base + p
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                if resp.status != 200:
                    print(f"FAIL {url} -> {resp.status}", file=sys.stderr)
                    return 1
        except OSError as e:
            print(f"FAIL {url}: {e}", file=sys.stderr)
            return 1
        print(f"ok  {p}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="RF Watcher smoke test")
    p.add_argument("--url", help="Base URL e.g. http://127.0.0.1:8000 (omit to use in-process TestClient)")
    args = p.parse_args()
    if args.url:
        return run_with_url(args.url)
    return run_with_test_client()


if __name__ == "__main__":
    raise SystemExit(main())
