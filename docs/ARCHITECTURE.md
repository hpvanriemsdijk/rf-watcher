# RF Watcher — Architecture

## Overview

RF Watcher is a passive RF surveillance system for residential use. It captures radio signals from Wi-Fi, Bluetooth/BLE, and sub-GHz devices (TPMS, 433MHz sensors) to maintain a log of which devices — and by extension which people and vehicles — have been near the house.

The primary use case is forensic: after an incident like a burglary, the homeowner can query "which devices were present between 02:00 and 04:00?" and see a timeline of all observed signals, grouped by device and person.

## Hardware

| Component | Model | Purpose | Price (est.) |
|-----------|-------|---------|-------------|
| SBC | Orange Pi 5 (4GB) | Main compute | €55 |
| Wi-Fi 2.4GHz | Alfa AWUS036ACHM | Monitor mode, mt76 driver | €30 |
| Wi-Fi 5GHz | Alfa AWUS036ACH | Monitor mode, rtl8812au driver | €35 |
| BLE sniffer | nRF52840 USB dongle | BLE advertisements | €10 |
| SDR | RTL-SDR v4 + 433MHz antenna | TPMS, keyfobs, sensors | €30 |
| **Total** | | | **~€160** |

All adapters connect via USB. The Orange Pi 5 has independent USB 3.0 controllers (via RP1), avoiding shared-bus bottlenecks with multiple adapters.

## Capture layer — Kismet

All radio sources feed into a single Kismet instance. Kismet supports rtl_433 as a native datasource, so TPMS and 433MHz devices appear alongside Wi-Fi and BLE in the same REST API.

### Kismet configuration (kismet.conf)

```
source=wlan1:type=linuxwifi,name=wifi24
source=wlan2:type=linuxwifi,name=wifi5
source=hci1:type=linuxbluetooth,name=ble
source=rtl433-0:type=rtl433,name=subghz
```

### Key Kismet REST API endpoints

- `GET /devices/views/all/devices.json` — All tracked devices
- `GET /devices/by-key/{key}/device.json` — Single device detail
- `GET /devices/last-time/{seconds}/devices.json` — Recently active devices
- `POST /devices/summary/devices.json` — Filtered device summary

Kismet handles channel hopping, deduplication, and device tracking internally. RF Watcher polls the REST API periodically (every 5-10 seconds).

## Three-layer data model

### Layer 1: Signal

A signal is a single radio observation — what Kismet directly reports.

| Field | Type | Description |
|-------|------|-------------|
| id | int (PK) | Auto-increment |
| kismet_key | str | Kismet device key |
| mac_or_id | str | MAC address, TPMS ID, or rtl_433 device ID |
| signal_type | enum | wifi_24, wifi_5, ble, bt_classic, tpms, rtl433 |
| vendor | str | OUI vendor name (via manuf library) |
| first_seen | datetime | First observation |
| last_seen | datetime | Most recent observation |
| device_id | int (FK) | Link to Device (nullable — unassigned) |
| metadata | JSON | Probe SSIDs, BLE UUIDs, TPMS pressure, etc. |

### Layer 2: Device

A device is a physical object that emits one or more signals.

| Field | Type | Description |
|-------|------|-------------|
| id | int (PK) | Auto-increment |
| name | str | User-assigned name ("iPhone Jansen", "Tesla Model 3") |
| device_type | enum | phone, tablet, watch, car, sensor, computer, unknown |
| notes | text | Free-form notes |
| person_id | int (FK) | Link to Person (nullable — unassigned) |
| created_at | datetime | When the device was first created |

### Layer 3: Person

A person who owns one or more devices.

| Field | Type | Description |
|-------|------|-------------|
| id | int (PK) | Auto-increment |
| name | str | Person or group name |
| label | str | Relationship label ("buurman", "postbode", "eigen", "verdacht") |
| color | str | Display color for timeline |
| notes | text | Free-form notes |
| created_at | datetime | When the person was first created |

### Sightings table

Every time a signal is observed (or periodically while it's active), a sighting is recorded.

| Field | Type | Description |
|-------|------|-------------|
| id | int (PK) | Auto-increment |
| signal_id | int (FK) | Which signal was observed |
| timestamp | datetime | When it was observed |
| rssi | int | Signal strength in dBm |
| channel | str | Wi-Fi channel or frequency |

This table grows fast. APScheduler runs a nightly job to aggregate old sightings into time ranges (first_seen/last_seen per hour) and purge raw rows older than 90 days.

### Tags table

Tags are user-assigned labels on any layer.

| Field | Type | Description |
|-------|------|-------------|
| id | int (PK) | Auto-increment |
| name | str | Tag name ("verdacht", "nachtelijk", "voertuig") |
| target_type | enum | signal, device, person |
| target_id | int | FK to the tagged entity |

## Application — RF Watcher (FastAPI)

### Poller (poller.py)

- Runs as APScheduler job every 5-10 seconds
- Uses httpx AsyncClient to poll Kismet REST API
- Compares response with known signals in SQLite
- New signals: insert into Signal table, trigger fingerprinting
- Known signals: update last_seen, insert Sighting row
- Publishes MQTT event on new/unknown signal detection

### Fingerprinter (fingerprint.py)

For each new signal:
1. OUI vendor lookup via `manuf` library
2. Extract metadata: probe request SSIDs (Wi-Fi), service UUIDs (BLE), sensor ID + model (TPMS/rtl_433)
3. Store metadata in Signal.metadata JSON field

### Correlator (correlator.py)

Suggests signal→device groupings based on:
1. **Temporal correlation**: signals that always appear and disappear together (within a 60-second window) likely belong to the same device
2. **RSSI correlation**: signals with similar signal strength patterns (same distance from the antenna) reinforce the temporal match
3. **Vendor hint**: Wi-Fi + BLE from the same OUI vendor (e.g., both Apple) are likely one device
4. **TPMS grouping**: four TPMS IDs that always appear together are one vehicle

The correlator runs periodically and flags suggested groupings in the UI. The user confirms or rejects via drag-and-drop.

### MQTT publisher (mqtt.py)

Publishes events to Mosquitto topics:
- `rfwatcher/signal/new` — New signal first seen
- `rfwatcher/signal/unknown` — Unknown signal with strong RSSI (close proximity)
- `rfwatcher/device/new` — New device created
- `rfwatcher/alert/cluster` — Multiple unknown devices appearing simultaneously

Node-RED subscribes to these topics for automation rules. ntfy integration happens via Node-RED or a simple MQTT→ntfy bridge.

## Frontend

### Libraries (all via CDN, no build step)

| Library | Version | Purpose |
|---------|---------|---------|
| htmx | 1.9+ | Server-rendered dynamic UI (search, filter, CRUD, inline edit) |
| Bulma | 0.9+ | CSS framework (components + utilities via CDN) |
| SortableJS | 1.15+ | Drag-and-drop for 3-layer grouping |

The **Timeline** page does **not** use vis-timeline or another chart library. It matches the static mockup in `docs/mockups/timeline.html`: time range controls, swim lanes per entity (person/device/group), and sighting intervals as CSS-positioned bars (known vs unknown styling). Optional small vanilla JS only for presets or range UX if needed.

No Alpine.js — native `<details>`, `<dialog>`, and ~30 lines vanilla JS cover dropdowns, modals, and confirmations.

### Pages

1. **Dashboard** (`/devices`) — Device list with metric cards (total, in range, unknown, tagged), search/filter bar, sortable table with live status indicators, signal strength bars, tags
2. **Device detail** (`/devices/{id}`) — Signal list, sighting history, tag management, person assignment, notes
3. **Timeline** (`/timeline`) — Server-rendered forensic view: time range picker, entities as swim lanes, sighting bars colored by status (known vs unknown), cluster summary strip; layout and behavior follow `docs/mockups/timeline.html`
4. **Grouping** (`/grouping`) — Three-column drag-and-drop: unassigned signals → devices → persons. SortableJS with htmx callbacks on drop events
5. **Settings** (`/settings`) — Kismet connection, poll interval, MQTT config, data retention

### Endpoint pattern

- htmx endpoints return HTML fragments: `GET /devices?q=apple` returns `<tbody>` with filtered rows
- Timeline is primarily `GET /timeline?from=...&to=...` (full page or HTML fragment); optional `GET /api/export?from=...&to=...` (CSV) for reports — no JSON feed required for a third-party timeline widget
- Grouping mutations via htmx: `PUT /api/signals/{id}/device` and `PUT /api/devices/{id}/person`

## Deployment

- systemd service for Kismet (`kismet.service`)
- systemd service for RF Watcher (`rfwatcher.service`)
- systemd service for Mosquitto (`mosquitto.service`)
- Optional: systemd service for Node-RED
- SQLite database file at `/var/lib/rfwatcher/rfwatcher.db`
- Kismet config at `/etc/kismet/kismet.conf`

## Forensic workflow (post-incident)

1. Open Timeline page, select time window of the incident
2. Identify cluster of unknown devices (highlighted in red)
3. Click through to each unknown device's signals
4. Note identifying information: probe SSIDs, TPMS IDs, BLE UUIDs, vendor
5. Create a new Person ("Verdachte inbraak 2 apr"), drag the unknown devices to it
6. Export CSV via `/api/export?from=...&to=...` for police report
7. If the same signals reappear later, they're immediately flagged as known suspects
