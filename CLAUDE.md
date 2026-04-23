# RF Watcher

RF surveillance system for residential use. Passively captures Wi-Fi, BLE, and sub-GHz (TPMS/433MHz) signals to log which devices have been near the house. Enables forensic analysis after incidents (e.g. burglary).

## Tech stack

- **Hardware**: Orange Pi 5 (4GB), Alfa AWUS036ACHM (2.4GHz), Alfa AWUS036ACH (5GHz), nRF52840 dongle (BLE), RTL-SDR v4 (433MHz/TPMS)
- **Capture**: Kismet (all sources unified — Wi-Fi, BLE, rtl_433 as native datasources, single REST API)
- **Backend**: Python 3.11+, FastAPI, uvicorn
- **Database**: SQLite via SQLModel + aiosqlite
- **Frontend**: Jinja2 templates + htmx + Bulma CSS + SortableJS; forensic **Timeline** is server-rendered HTML/CSS (see `docs/mockups/timeline.html`), not vis-timeline
- **Async HTTP**: httpx (Kismet API polling)
- **OUI lookup**: manuf (Wireshark MAC vendor database)
- **Scheduling**: APScheduler (periodic polling, cleanup jobs)
- **MQTT**: aiomqtt + Mosquitto (event publishing for automations)
- **Automation** (optional): Node-RED via MQTT
- **Push alerts** (optional): ntfy

## Three-layer data model

The core data model has three layers:

1. **Signal** — A raw radio observation: a MAC address, BLE advertisement, TPMS sensor ID. This is what Kismet reports.
2. **Device** — A physical device that emits one or more signals. An iPhone emits Wi-Fi 2.4 + Wi-Fi 5 + BLE (3 signals). A Tesla emits BT Classic + 4x TPMS (5 signals).
3. **Person** — A person who owns one or more devices. P. Jansen has an iPhone + a Tesla (2 devices, 8 signals total).

Grouping happens via drag-and-drop: signals → devices → persons.

## Architecture principles

- Single app: FastAPI serves both the API and the web UI
- Single capture tool: Kismet handles all radio sources, one REST API
- One poller: RF Watcher polls Kismet REST API, not multiple tools
- No build tools: all frontend libraries loaded via CDN (`<script>` tags)
- No Alpine.js: use native `<details>`, `<dialog>`, and vanilla JS for small interactions
- Server-rendered: Jinja2 + htmx for CRUD; SortableJS for grouping; Timeline uses CSS-positioned bars (no vis-timeline library)
- Async throughout: httpx, aiosqlite, aiomqtt all async

## Project structure

```
rf-watcher/
├── CLAUDE.md
├── pyproject.toml
├── docs/
│   ├── ARCHITECTURE.md
│   └── mockups/
│       ├── dashboard.html
│       ├── timeline.html
│       └── grouping.html
├── rf_watcher/
│   ├── __init__.py
│   ├── main.py              # FastAPI app, startup, lifespan
│   ├── config.py             # Settings (Kismet URL, poll interval, MQTT)
│   ├── models.py             # SQLModel: Signal, Device, Person, Sighting
│   ├── poller.py             # Kismet REST API poller (httpx + APScheduler)
│   ├── fingerprint.py        # OUI lookup, probe SSID sets, TPMS grouping
│   ├── correlator.py         # Temporal + RSSI correlation for signal→device
│   ├── mqtt.py               # aiomqtt publisher for events
│   ├── routers/
│   │   ├── devices.py        # Device list, detail, CRUD
│   │   ├── grouping.py       # Drag-and-drop signal→device→person
│   │   ├── timeline.py       # Forensic timeline page (HTML; optional JSON for export)
│   │   └── api.py            # REST API endpoints
│   ├── templates/
│   │   ├── base.html         # Bulma + htmx + tabs nav
│   │   ├── devices.html      # Device dashboard
│   │   ├── device_detail.html
│   │   ├── grouping.html     # 3-layer drag-and-drop
│   │   └── timeline.html     # Server-rendered swim-lane timeline (mockup-aligned)
│   └── static/
│       └── app.js            # Vanilla JS glue (~30 lines)
└── tests/
```

## Code conventions

- Python: use type hints everywhere, async def for all handlers. Run python always in venv
- Naming: snake_case for Python, kebab-case for URL paths
- Error handling: FastAPI HTTPException with meaningful messages
- Templates: Jinja2 with htmx attributes (hx-get, hx-post, hx-swap, hx-target)
- API responses: HTML fragments for htmx endpoints; JSON only where needed (e.g. export or external API)
- Database: use SQLModel sessions with async context managers
- Commit messages: imperative mood, e.g. "Add signal-to-device correlation"

## Key dependencies (pip install)

```
fastapi uvicorn[standard] httpx sqlmodel aiosqlite manuf aiomqtt apscheduler jinja2
```

## Reference mockups

See `docs/mockups/` for HTML mockups of the three main pages:
- `dashboard.html` — Device list with stats, search, filter, signal strength indicators
- `timeline.html` — Forensic timeline with time range selection, entity grouping, suspect clustering
- `grouping.html` — Three-layer drag-and-drop: signals → devices → persons

