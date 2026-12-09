"""Tests for storage, CSV export and the API (no real capture is started)."""
import csv

import pytest

import capture_engine
from app import create_app
from storage import CSV_COLUMNS, EventStore


def sample_events():
    return [
        {"case_id": "notepad.exe_42", "activity": "Started", "timestamp": "2025-01-01 10:00:00",
         "resource": "toshiba", "source": "process", "details": "notepad.exe (pid 42)",
         "pid": 42, "process_name": "notepad.exe", "parent_pid": 1},
        {"case_id": "a.txt", "activity": "Created", "timestamp": "2025-01-01 10:00:05",
         "resource": "toshiba", "source": "file", "details": r"C:\x\a.txt",
         "file_path": r"C:\x\a.txt", "file_size": 3},
        {"case_id": "Browser_Chrome", "activity": "Visited", "timestamp": "2025-01-01 10:00:03",
         "resource": "toshiba", "source": "browser", "details": "YouTube | https://www.youtube.com/",
         "browser": "Chrome", "title": "YouTube", "url": "https://www.youtube.com/",
         "domain": "www.youtube.com"},
    ]


@pytest.fixture
def client(tmp_path):
    app = create_app(str(tmp_path))
    store = EventStore(str(tmp_path / "events.db"))
    for e in sample_events():
        store.add(e)
    yield app.test_client(), tmp_path
    capture_engine.stop()


def test_store_filters(tmp_path):
    store = EventStore(str(tmp_path / "e.db"))
    for e in sample_events():
        store.add(e)
    rows, total = store.query(source="file")
    assert total == 1 and rows[0]["file_size"] == 3
    rows, total = store.query(text="youtube")
    assert total == 1 and rows[0]["domain"] == "www.youtube.com"
    rows, total = store.query(since="2025-01-01 10:00:03")
    assert total == 2
    rows, _ = store.query()
    assert [r["activity"] for r in rows] == ["Created", "Visited", "Started"]  # newest first
    assert store.counts() == {"process": 1, "file": 1, "browser": 1}


def test_csv_export(tmp_path):
    store = EventStore(str(tmp_path / "e.db"))
    for e in sample_events():
        store.add(e)
    out = tmp_path / "event_log.csv"
    assert store.export_csv(str(out)) == 3
    with open(out, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == CSV_COLUMNS
    assert [r[1] for r in rows[1:]] == ["Started", "Visited", "Created"]  # oldest first
    assert rows[1] == ["notepad.exe_42", "Started", "2025-01-01 10:00:00", "toshiba",
                       "process", "notepad.exe (pid 42)"]


def test_api_status_and_events(client):
    c, _ = client
    s = c.get("/api/status").get_json()
    assert s["running"] is False and s["total"] == 3
    assert s["counts"]["browser"] == 1
    data = c.get("/api/events?source=process").get_json()
    assert data["total"] == 1
    one = c.get(f"/api/events/{data['events'][0]['id']}").get_json()
    assert one["process_name"] == "notepad.exe"
    assert c.get("/api/events/9999").status_code == 404
    # time-range filter in the HTML datetime-local format
    data = c.get("/api/events?since=2025-01-01T10:00&until=2025-01-01T10:00").get_json()
    assert data["total"] == 3


def test_api_export_writes_file(client):
    c, tmp = client
    res = c.get("/api/export")
    assert res.status_code == 200
    assert res.data.decode().splitlines()[0] == ",".join(CSV_COLUMNS)
    assert (tmp / "event_log.csv").exists()


def test_api_clear_needs_confirmation(client):
    c, _ = client
    assert c.post("/api/clear", json={}).status_code == 400
    assert c.get("/api/status").get_json()["total"] == 3
    assert c.post("/api/clear", json={"confirm": True}).status_code == 200
    assert c.get("/api/status").get_json()["total"] == 0


def test_api_settings(client):
    c, tmp = client
    res = c.post("/api/settings", json={"watched_folders": [r"C:\does\not\exist"]})
    assert res.status_code == 400
    res = c.post("/api/settings", json={"watched_folders": [str(tmp)], "sources": {"browser": False}})
    body = res.get_json()
    assert body["watched_folders"] == [str(tmp)] and body["sources"]["browser"] is False
    assert (tmp / "settings.json").exists()


def test_start_stop_threads_end(client):
    c, tmp = client
    c.post("/api/settings", json={"watched_folders": [str(tmp)], "sources": {"browser": False}})
    assert c.post("/api/start").get_json()["running"] is True
    assert c.post("/api/stop").get_json()["running"] is False
    import threading
    assert not [t for t in threading.enumerate() if t.name.endswith("-source")]
