"""
storage.py - save and read events in a SQLite database (events.db).

All writes go through ONE lock, so two threads never write at the same time.
If SQLite still says "database is locked" (e.g. a viewer has it open),
we wait a little and try again.
"""
import csv
import sqlite3
import threading
import time

CSV_COLUMNS = ["CaseID", "Activity", "Timestamp", "Resource", "Source", "Details"]

# Every column of the events table, in order (id is added automatically).
EVENT_FIELDS = [
    "case_id", "activity", "timestamp", "resource", "source", "details",
    # process details
    "pid", "process_name", "exe_path", "parent_pid",
    # file details
    "file_path", "old_path", "file_size",
    # browser details
    "browser", "title", "url", "domain",
    # added for process mining
    "session_id", "parent_name",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id      TEXT NOT NULL,
    activity     TEXT NOT NULL,
    timestamp    TEXT NOT NULL,      -- local time 'YYYY-MM-DD HH:MM:SS'
    resource     TEXT,
    source       TEXT NOT NULL,      -- process / file / browser
    details      TEXT,
    pid          INTEGER,
    process_name TEXT,
    exe_path     TEXT,
    parent_pid   INTEGER,
    file_path    TEXT,
    old_path     TEXT,
    file_size    INTEGER,
    browser      TEXT,
    title        TEXT,
    url          TEXT,
    domain       TEXT,
    session_id   TEXT,               -- one Start -> Stop recording (the case for mining)
    parent_name  TEXT                -- process only: name of the parent program
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(timestamp);
CREATE INDEX IF NOT EXISTS idx_events_source ON events(source);
"""


class EventStore:
    def __init__(self, db_path):
        self.db_path = db_path
        self.lock = threading.Lock()
        with self._connect() as con:
            con.execute("PRAGMA journal_mode=WAL")  # readers do not block the writer
            con.executescript(SCHEMA)
            # Databases made by the first version miss the new columns: add them.
            have = {row[1] for row in con.execute("PRAGMA table_info(events)")}
            for column in ("session_id", "parent_name"):
                if column not in have:
                    con.execute(f"ALTER TABLE events ADD COLUMN {column} TEXT")

    def _connect(self):
        con = sqlite3.connect(self.db_path, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    def _write(self, sql, params=()):
        """Run one write statement under the lock, retrying if the DB is locked."""
        for attempt in range(5):
            try:
                with self.lock:
                    con = self._connect()
                    try:
                        with con:  # commits on success, rolls back on error
                            return con.execute(sql, params).lastrowid
                    finally:
                        con.close()
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) or attempt == 4:
                    raise
                time.sleep(0.2 * (attempt + 1))

    # ---------- writing ----------
    def add(self, event):
        """Save one event (a dict). Missing fields are stored as NULL."""
        values = [event.get(f) for f in EVENT_FIELDS]
        sql = "INSERT INTO events ({}) VALUES ({})".format(
            ", ".join(EVENT_FIELDS), ", ".join("?" * len(EVENT_FIELDS)))
        return self._write(sql, values)

    def clear(self):
        self._write("DELETE FROM events")

    # ---------- reading ----------
    @staticmethod
    def _where(source=None, activity=None, text=None, since=None, until=None):
        """Build the WHERE part of a query from the filters."""
        parts, params = [], []
        if source:
            parts.append("source = ?"); params.append(source)
        if activity:
            parts.append("activity = ?"); params.append(activity)
        if text:
            like = f"%{text}%"
            parts.append("(case_id LIKE ? OR details LIKE ? OR title LIKE ? OR url LIKE ? "
                         "OR file_path LIKE ? OR process_name LIKE ?)")
            params += [like] * 6
        if since:
            parts.append("timestamp >= ?"); params.append(since)
        if until:
            parts.append("timestamp <= ?"); params.append(until)
        return (" WHERE " + " AND ".join(parts)) if parts else "", params

    def query(self, limit=100, offset=0, **filters):
        """Return (events_newest_first, total_matching)."""
        where, params = self._where(**filters)
        with self._connect() as con:
            total = con.execute("SELECT COUNT(*) FROM events" + where, params).fetchone()[0]
            rows = con.execute(
                "SELECT * FROM events" + where + " ORDER BY timestamp DESC, id DESC LIMIT ? OFFSET ?",
                params + [limit, offset]).fetchall()
        return [dict(r) for r in rows], total

    def get(self, event_id):
        with self._connect() as con:
            row = con.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return dict(row) if row else None

    def counts(self):
        """Number of events per source, e.g. {'process': 10, 'file': 3}."""
        with self._connect() as con:
            rows = con.execute("SELECT source, COUNT(*) FROM events GROUP BY source").fetchall()
        return {s: n for s, n in rows}

    def count_since(self, since):
        with self._connect() as con:
            return con.execute("SELECT COUNT(*) FROM events WHERE timestamp >= ?", (since,)).fetchone()[0]

    def activities(self):
        with self._connect() as con:
            return [r[0] for r in con.execute("SELECT DISTINCT activity FROM events ORDER BY activity")]

    def all_events(self):
        """Every event, oldest first (used to build traces for process mining)."""
        with self._connect() as con:
            rows = con.execute("SELECT * FROM events ORDER BY timestamp, id").fetchall()
        return [dict(r) for r in rows]

    def export_csv(self, csv_path):
        """Write the 6 original columns, oldest first, to csv_path. Returns the row count."""
        with self._connect() as con:
            rows = con.execute(
                "SELECT case_id, activity, timestamp, resource, source, details "
                "FROM events ORDER BY timestamp, id").fetchall()
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_COLUMNS)
            writer.writerows([tuple(r) for r in rows])
        return len(rows)
