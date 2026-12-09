"""Tests for Chrome time conversion and the History-wal copy fix."""
import os
import shutil
import sqlite3
from datetime import datetime, timezone

import pytest

import browser_history as bh

# 1601-01-01 -> 1970-01-01 is 11 644 473 600 seconds.
UNIX_EPOCH_IN_CHROME = 11_644_473_600 * 1_000_000


def test_chrome_time_to_local_matches_unix_time():
    # 2025-01-01 00:00 UTC = Unix 1735689600 s. (Windows cannot convert dates
    # just before 1970 in local time, so we test with a 2025 date.)
    chrome_value = UNIX_EPOCH_IN_CHROME + 1_735_689_600 * 1_000_000
    local = bh.chrome_time_to_local(chrome_value)
    assert local == datetime.fromtimestamp(1_735_689_600)  # same moment, local clock
    assert local.astimezone(timezone.utc) == datetime(2025, 1, 1, tzinfo=timezone.utc)


def test_round_trip_local_time():
    now = datetime.now().replace(microsecond=123456)
    assert bh.chrome_time_to_local(bh.local_to_chrome_time(now)) == now


def test_known_value():
    # 2025-01-01 00:00:00 UTC
    value = bh.local_to_chrome_time(datetime(2025, 1, 1, tzinfo=timezone.utc))
    assert value == 13_380_163_200_000_000


def _make_history_db(folder):
    """Create a tiny History DB in WAL mode whose newest rows live ONLY in History-wal."""
    path = os.path.join(folder, "History")
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA wal_autocheckpoint=0")  # keep everything in the -wal file
    con.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT)")
    con.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER)")
    con.commit()
    con.execute("INSERT INTO urls VALUES (1, 'https://www.youtube.com/', 'YouTube')")
    con.execute("INSERT INTO visits VALUES (1, 1, ?)", (UNIX_EPOCH_IN_CHROME + 5_000_000,))
    con.commit()
    return path, con  # keep con open so the -wal file is not merged on close


def test_copy_includes_wal_and_finds_visits(tmp_path):
    src = tmp_path / "browser"
    src.mkdir()
    history, con = _make_history_db(str(src))
    try:
        assert os.path.exists(history + "-wal")

        # The OLD way (copy only History) misses the visit:
        old_copy = tmp_path / "old" / "History"
        old_copy.parent.mkdir()
        shutil.copy2(history, old_copy)
        c = sqlite3.connect(old_copy)
        with pytest.raises(sqlite3.OperationalError):  # table not even visible yet
            c.execute("SELECT COUNT(*) FROM visits").fetchone()
        c.close()

        # The NEW way finds it:
        visits, copied = bh.read_new_visits(history, UNIX_EPOCH_IN_CHROME, str(tmp_path / "work"))
        assert "-wal" in copied
        assert len(visits) == 1
        assert visits[0]["domain"] == "www.youtube.com"
        assert visits[0]["title"] == "YouTube"

        # Only NEWER visits are returned (last-seen logic).
        visits, _ = bh.read_new_visits(history, visits[0]["visit_time"], str(tmp_path / "work"))
        assert visits == []
    finally:
        con.close()


def test_stale_wal_copy_is_removed(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "History-wal").write_bytes(b"old garbage")
    src = tmp_path / "History"
    sqlite3.connect(src).close()  # empty database, no -wal
    _, copied = bh.copy_history_files(str(src), str(work))
    assert copied == []
    assert not (work / "History-wal").exists()
