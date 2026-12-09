import csv
import getpass
import os
import sqlite3
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone

import psutil
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

import browser_history  # shared, fixed browser-history reader

# ================= SETTINGS =================
OUT_DIR = r"C:\ProcessMiningDemo"
OUT_FILE = os.path.join(OUT_DIR, "event_log.csv")
USER = getpass.getuser()
HOME = os.path.expanduser("~")
WATCH_DIRS = [os.path.join(HOME, d) for d in ("Desktop", "Documents", "Downloads")]
HISTORY_FILES = {
    "Chrome": os.path.join(HOME, r"AppData\Local\Google\Chrome\User Data\Default\History"),
    "Edge": os.path.join(HOME, r"AppData\Local\Microsoft\Edge\User Data\Default\History"),
}
PROCESS_POLL_SECONDS = 2
BROWSER_POLL_SECONDS = 5
# ============================================

os.makedirs(OUT_DIR, exist_ok=True)
lock = threading.Lock()
EPOCH = datetime(1601, 1, 1)


def write_row(case_id, activity, ts, source, details):
    for _ in range(5):
        try:
            with lock:
                new_file = not os.path.exists(OUT_FILE)
                with open(OUT_FILE, "a", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    if new_file:
                        w.writerow(["CaseID", "Activity", "Timestamp", "Resource", "Source", "Details"])
                    w.writerow([case_id, activity, ts.strftime("%Y-%m-%d %H:%M:%S"), USER, source, details])
            print(ts.strftime("%H:%M:%S"), source, activity, case_id, "|", details)
            return
        except PermissionError:
            time.sleep(1)  # Excel ne file khuli rakhi hai, dobara koshish
    print("SKIPPED (file locked):", activity, case_id)


# ---------- 1. Process start/end ----------
def process_monitor():
    def snapshot():
        result = {}
        for p in psutil.process_iter(["pid", "name"]):
            result[p.pid] = p.info.get("name") or "unknown"
        return result

    seen = snapshot()
    while True:
        time.sleep(PROCESS_POLL_SECONDS)
        now = datetime.now()
        current = snapshot()
        for pid, name in current.items():
            if pid not in seen:
                write_row(f"{name}_{pid}", "Started", now, "process", name)
        for pid, name in seen.items():
            if pid not in current:
                write_row(f"{name}_{pid}", "Ended", now, "process", name)
        seen = current


# ---------- 2. Browser visits ----------
def to_chrome_time(dt_local):
    utc = dt_local.astimezone(timezone.utc).replace(tzinfo=None)
    return int((utc - EPOCH).total_seconds() * 1_000_000)


def from_chrome_time(value):
    utc = EPOCH + timedelta(microseconds=value)
    return utc.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)


def browser_monitor():
    # Sirf script start hone ke baad ki visits record hongi.
    # FIX: (1) History ke saath -wal / -journal bhi copy hoti hain (browser_history.py)
    #      (2) "Default" ki jagah woh profile parhi jati hai jo browser ne aakhri dafa use ki.
    start = to_chrome_time(datetime.now())
    last = {}
    while True:
        for browser in HISTORY_FILES:
            path = browser_history.find_history_file(browser, "auto")
            if not path:
                continue
            last.setdefault(path, start)
            work_dir = os.path.join(tempfile.gettempdir(), "ProcessMiningDemo_history", browser)
            try:
                visits, copied = browser_history.read_new_visits(path, last[path], work_dir)
                for v in visits:
                    write_row(f"Browser_{browser}", "Visited", v["timestamp"], "browser",
                              f"{v['title']} | {v['url']}")
                    last[path] = max(last[path], v["visit_time"])
                profile = os.path.basename(os.path.dirname(path))
                print(f"[browser] {browser} ({profile}): {len(visits)} new visit(s), copied History{''.join(' +' + s for s in copied)}")
            except (PermissionError, sqlite3.Error, OSError) as e:
                print("Browser history read error:", browser, e)
        time.sleep(BROWSER_POLL_SECONDS)


# ---------- 3. File activity ----------
ACTIONS = {"created": "Created", "modified": "Modified", "moved": "Moved", "deleted": "Deleted"}


class FileHandler(FileSystemEventHandler):
    def on_any_event(self, event):
        if event.is_directory:
            return
        act = ACTIONS.get(event.event_type)
        if not act:
            return
        name = os.path.basename(event.src_path)
        details = event.src_path
        if event.event_type == "moved":
            details = f"{event.src_path} -> {event.dest_path}"
        write_row(name, act, datetime.now(), "file", details)


# ---------- MAIN ----------
if __name__ == "__main__":
    print("Capture shuru ho gaya. Band karne ke liye Ctrl+C dabayein.")
    print("Output:", OUT_FILE)

    obs = Observer()
    for d in WATCH_DIRS:
        if os.path.isdir(d):
            obs.schedule(FileHandler(), d, recursive=True)
    obs.start()

    threading.Thread(target=process_monitor, daemon=True).start()
    threading.Thread(target=browser_monitor, daemon=True).start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Band ho raha hai...")
        obs.stop()
        obs.join()
        print("Done. Rows file mein save ho gayi hain:", OUT_FILE)