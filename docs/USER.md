# RF Watcher — User guide

## What this is

RF Watcher is a local web app that lists RF-related “devices” (Wi‑Fi, BLE, TPMS, rtl_433, etc.), groups them into people, and shows a simple forensic timeline. **Mock mode** ships with demo data so you can run it without Kismet or radios. The UI uses **Bulma** (CDN) plus a small project stylesheet at `static/app.css` (timeline swim lanes, grouping cards, RSSI bars).

## Requirements

- Python 3.11 or newer
- A virtual environment (recommended)

## Install and run

From the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Start the server:

```powershell
uvicorn rf_watcher.main:app --reload --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser (redirects to `/devices`).

## Environment variables

| Variable | Meaning | Default |
|----------|---------|---------|
| `RFW_DATABASE_URL` | Async SQLite URL for SQLAlchemy | `sqlite+aiosqlite:///./rfwatcher.db` |
| `RFW_MOCK_MODE` | Load demo seed data on first start | `true` |
| `RFW_MOCK_RESEED` | Wipe demo tables and reload seed on startup (mock mode only; use once after code changes) | `false` |
| `RFW_KISMET_URL` | Future: Kismet REST base URL | `http://127.0.0.1:2501` |
| `RFW_POLL_INTERVAL_SECONDS` | Future: poller interval | `8` |
| `RFW_MQTT_ENABLED` | Future: publish MQTT events | `false` |

With **mock mode on**, the app does not connect to Kismet or MQTT; the Settings page explains this.

## Pages

- **Devices** — Dashboard with totals, filters, and a device table (signal strength bars, tags, last seen).
- **Device detail** — `/devices/{id}`: signals, recent sightings, assign a person.
- **Timeline** — Pick a time range (presets: 24h, Night, Week). Bars are **CSS-only** (no vis-timeline). Export sightings as CSV from the toolbar link.
- **Grouping** — Drag unassigned signals onto a device’s drop area; use “New person” / “New device” dialogs to create rows. Assigning a device to a person is easiest from **device detail** (drag between people is limited to avoid UI conflicts).
- **Settings** — Shows mock-mode banner and connection placeholders.

## Automated checks

- **Pytest:** `pytest` (from the project root, venv active).
- **Smoke script:** `python scripts/smoke_test.py` — hits `/health`, `/devices`, `/timeline`, `/grouping`, `/settings`, and `/api/export` and exits `0` on success.

## Mockup parity (manual checklist)

Compare the running UI to the HTML mockups under `docs/mockups/`:

| Mockup | Check |
|--------|--------|
| `dashboard.html` | Four stat cards; search + type/status filters; table columns (live dot, device name/MAC line, type, vendor, person, tags, RSSI bars, last seen); pagination footer. |
| `timeline.html` | Time range inputs; preset buttons; optional cluster strip; swim lanes with header hour labels; red “unknown” styling where applicable; summary box. |
| `grouping.html` | Legend (Signal → Device → Person); left column unassigned signals; right column people → devices → nested signals; dashed “Ungrouped devices” block. |

Copy is **English** in the app; mockups may still show Dutch labels.

## Troubleshooting

- **Stale or inconsistent mock data** — Seeding is skipped if the DB already has demo rows. Delete `rfwatcher.db` (or your `RFW_DATABASE_URL` file), or run once with `RFW_MOCK_RESEED=true`, then restart with it unset.
- **Empty dashboard in tests** — Ensure `main.py` uses `rf_watcher.database` module attributes for lifespan (not stale imports of `engine` / `async_session_maker`).
- **Form errors** — `python-multipart` is required for `Form()` endpoints; it is listed in `pyproject.toml`.
