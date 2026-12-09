"""
browser_history.py - read NEW visits from the Chrome / Edge History database.

How it works (simple version):
1. The browser keeps its history in a SQLite file called "History".
2. While the browser is open, recent changes can also sit in "History-wal"
   or "History-journal" next to it. If we copy only "History", we can miss
   them, so we copy all of them into our own temp folder.
3. We open OUR COPY with sqlite3 and ask for visits newer than the last one
   we saw. We never open or change the browser's own files.
"""
import json
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

HOME = os.path.expanduser("~")

# Where each browser keeps its "User Data" folder (inside the current Windows user).
BROWSER_USER_DATA = {
    "Chrome": os.path.join(HOME, r"AppData\Local\Google\Chrome\User Data"),
    "Edge": os.path.join(HOME, r"AppData\Local\Microsoft\Edge\User Data"),
}

# Chrome counts time in microseconds since 1 January 1601 (UTC).
CHROME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)

# The extra files SQLite may keep next to the database.
SIDE_FILES = ("-wal", "-journal")


def chrome_time_to_local(value):
    """Turn a Chrome timestamp (microseconds since 1601 UTC) into local time (no tz)."""
    utc = CHROME_EPOCH + timedelta(microseconds=int(value))
    return utc.astimezone().replace(tzinfo=None)


def local_to_chrome_time(dt_local):
    """Turn a local datetime into a Chrome timestamp. Used to say 'only visits after now'."""
    if dt_local.tzinfo is None:
        dt_local = dt_local.astimezone()  # treat a naive datetime as local time
    return int((dt_local - CHROME_EPOCH) / timedelta(microseconds=1))


def find_history_file(browser, profile="auto"):
    """
    Return the path to the History file of ONE profile.
    profile="auto" means: the profile the browser used last (from "Local State").
    Returns None when the browser is not installed.
    """
    user_data = BROWSER_USER_DATA[browser]
    if profile == "auto":
        profile = "Default"
        try:
            with open(os.path.join(user_data, "Local State"), encoding="utf-8") as f:
                profile = json.load(f).get("profile", {}).get("last_used") or "Default"
        except (OSError, ValueError):
            pass  # no Local State file: fall back to "Default"
    path = os.path.join(user_data, profile, "History")
    return path if os.path.exists(path) else None


def copy_history_files(history_path, dest_dir):
    """
    THE BUG FIX: copy History AND its -wal / -journal files into dest_dir,
    keeping the same names, so SQLite sees the newest data.
    Returns (path_of_copy, list_of_copied_side_files).
    """
    os.makedirs(dest_dir, exist_ok=True)
    base = os.path.basename(history_path)
    # Remove old copies first. A stale -wal from the last cycle would corrupt the new copy.
    for suffix in ("",) + SIDE_FILES + ("-shm",):
        old = os.path.join(dest_dir, base + suffix)
        if os.path.exists(old):
            os.remove(old)

    copy_path = os.path.join(dest_dir, base)
    shutil.copy2(history_path, copy_path)
    copied = []
    for suffix in SIDE_FILES:
        side = history_path + suffix
        if os.path.exists(side):
            shutil.copy2(side, copy_path + suffix)
            copied.append(suffix)
    return copy_path, copied


def read_new_visits(history_path, after_chrome_time, work_dir=None):
    """
    Copy the history files and return the visits newer than after_chrome_time.
    Each visit is a dict: url, title, domain, visit_time (Chrome units), timestamp (local).
    Also returns the list of side files that were copied (for the log).
    """
    work_dir = work_dir or os.path.join(tempfile.gettempdir(), "ProcessMiningDemo_history")
    copy_path, copied = copy_history_files(history_path, work_dir)
    con = sqlite3.connect(copy_path)  # opens OUR copy, never the browser's file
    try:
        rows = con.execute(
            "SELECT u.url, u.title, v.visit_time FROM visits v "
            "JOIN urls u ON v.url = u.id WHERE v.visit_time > ? ORDER BY v.visit_time",
            (after_chrome_time,),
        ).fetchall()
    finally:
        con.close()

    visits = []
    for url, title, visit_time in rows:
        visits.append({
            "url": url,
            "title": title or "",
            "domain": urlparse(url).hostname or "",
            "visit_time": visit_time,
            "timestamp": chrome_time_to_local(visit_time),
        })
    return visits, copied
