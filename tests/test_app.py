import pytest


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_root_redirect(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/devices"


def test_devices_page(client):
    r = client.get("/devices")
    assert r.status_code == 200
    assert "Total devices" in r.text
    assert 'data-testid="stats-cards"' in r.text
    assert "Tesla" in r.text


def test_timeline_page(client):
    r = client.get("/timeline?preset=night")
    assert r.status_code == 200
    assert 'data-testid="timeline-lanes"' in r.text
    assert 'tl-entity-link' in r.text
    assert 'href="/devices/' in r.text


def test_timeline_week_includes_seeded_sightings(client):
    """Mock sightings are anchored to recent UTC dates so week/24h presets must show activity."""
    r = client.get("/timeline?preset=week")
    assert r.status_code == 200
    assert "No activity in this window." not in r.text
    assert "Tesla" in r.text


def test_grouping_page(client):
    r = client.get("/grouping")
    assert r.status_code == 200
    assert 'data-testid="loose-signals"' in r.text
    assert 'data-testid="loose-signals-filter"' in r.text
    assert 'Filter not wired in MVP' not in r.text
    assert "rf-person-trash" in r.text
    assert "rf-collapsible" in r.text
    assert "rf-name-edit" in r.text


def test_settings_mock_banner(client):
    r = client.get("/settings")
    assert r.status_code == 200
    assert 'data-testid="mock-banner"' in r.text


def test_put_signal_device_not_found(client):
    r = client.put("/api/signals/99999/device", json={"device_id": 1})
    assert r.status_code == 404


def test_put_signal_device_unassign(client, test_db_path):
    import sqlite3

    conn = sqlite3.connect(str(test_db_path))
    row = conn.execute("SELECT id FROM signal WHERE device_id IS NOT NULL LIMIT 1").fetchone()
    conn.close()
    assert row is not None
    sid = row[0]
    r = client.put(f"/api/signals/{sid}/device", json={"device_id": None})
    assert r.status_code == 200
    assert r.json().get("ok") is True


def test_put_device_person_unassign(client, test_db_path):
    import sqlite3

    conn = sqlite3.connect(str(test_db_path))
    row = conn.execute("SELECT id FROM device WHERE person_id IS NOT NULL LIMIT 1").fetchone()
    conn.close()
    assert row is not None
    did = row[0]
    r = client.put(f"/api/devices/{did}/person", json={"person_id": None})
    assert r.status_code == 200
    assert r.json().get("ok") is True


def test_delete_person(client, test_db_path):
    import sqlite3

    conn = sqlite3.connect(str(test_db_path))
    row = conn.execute("SELECT id FROM person LIMIT 1").fetchone()
    conn.close()
    assert row is not None
    pid = row[0]
    r = client.delete(f"/api/persons/{pid}")
    assert r.status_code == 200
    assert r.json().get("ok") is True
    conn = sqlite3.connect(str(test_db_path))
    assert conn.execute("SELECT 1 FROM person WHERE id=?", (pid,)).fetchone() is None
    conn.close()


def test_delete_person_not_found(client):
    r = client.delete("/api/persons/999999")
    assert r.status_code == 404


def test_put_person_name(client, test_db_path):
    import sqlite3

    conn = sqlite3.connect(str(test_db_path))
    pid = conn.execute("SELECT id FROM person LIMIT 1").fetchone()[0]
    conn.close()
    r = client.put(f"/api/persons/{pid}", json={"name": "Renamed Person"})
    assert r.status_code == 200
    assert r.json().get("ok") is True
    conn = sqlite3.connect(str(test_db_path))
    row = conn.execute("SELECT name FROM person WHERE id=?", (pid,)).fetchone()
    conn.close()
    assert row and row[0] == "Renamed Person"


def test_put_device_name_json(client, test_db_path):
    import sqlite3

    conn = sqlite3.connect(str(test_db_path))
    did = conn.execute("SELECT id FROM device LIMIT 1").fetchone()[0]
    conn.close()
    r = client.put(f"/api/devices/{did}", json={"name": "Renamed Device"})
    assert r.status_code == 200
    assert r.json().get("ok") is True
    conn = sqlite3.connect(str(test_db_path))
    row = conn.execute("SELECT name FROM device WHERE id=?", (did,)).fetchone()
    conn.close()
    assert row and row[0] == "Renamed Device"


def test_put_signal_device_ok(client, test_db_path):
    import sqlite3

    conn = sqlite3.connect(str(test_db_path))
    row = conn.execute('SELECT id FROM "signal" LIMIT 1').fetchone()
    conn.close()
    assert row is not None
    sid = row[0]
    r = client.put(f"/api/signals/{sid}/device", json={"device_id": 1})
    assert r.status_code == 200
    assert r.json().get("ok") is True


def test_export_csv(client):
    r = client.get("/api/export?from=2025-04-02T00:00&to=2025-04-02T23:59")
    assert r.status_code == 200
    assert "timestamp" in r.text.lower() or "timestamp" in r.text


def test_device_update_name(client, test_db_path):
    import sqlite3

    conn = sqlite3.connect(str(test_db_path))
    did = conn.execute("SELECT id FROM device LIMIT 1").fetchone()[0]
    conn.close()
    r = client.post(
        f"/devices/{did}/name",
        data={
            "name": "RenamedByTest",
            "ret_q": "",
            "ret_type_filter": "",
            "ret_status_filter": "",
            "ret_page": "1",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    r2 = client.get("/devices")
    assert "RenamedByTest" in r2.text


def test_device_update_from_detail_redirects_back(client, test_db_path):
    import sqlite3

    conn = sqlite3.connect(str(test_db_path))
    did = conn.execute("SELECT id FROM device LIMIT 1").fetchone()[0]
    conn.close()
    r = client.post(
        f"/devices/{did}/name",
        data={"name": "DetailRename", "ret_next": "detail"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers.get("location", "").endswith(f"/devices/{did}")
