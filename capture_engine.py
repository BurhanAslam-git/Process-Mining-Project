"""
capture_engine.py - the part that actually records events.

Three sources, each can be switched on/off:
  process : every 2 s, compare the list of running programs -> Started / Ended
  file    : watchdog tells us when files change in watched folders
            -> Created / Modified / Moved / Deleted
  browser : every 5 s, read NEW visits from Chrome / Edge history -> Visited

Use it like this:
  init(store, settings_path)   # once
  start()                      # begin recording
  stop()                       # stop recording (all threads finish cleanly)

Nothing here records keys, screens, clipboard, passwords, cookies or form data.
"""
import getpass
import json
import logging
import os
import tempfile
import threading
import time
from datetime import datetime

import psutil
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

import browser_history

# ======================= SETTINGS =======================
DATA_DIR = r"C:\ProcessMiningDemo"          # events.db, settings.json, event_log.csv
APP_DIR = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
USER = getpass.getuser()

DEFAULT_WATCH_DIRS = [os.path.join(HOME, d) for d in ("Desktop", "Documents", "Downloads")]

PROCESS_POLL_SECONDS = 2
BROWSER_POLL_SECONDS = 5

# Which browser profile to read. "auto" = the profile the browser used last.
# You can write a folder name instead, e.g. "Default" or "Profile 1".
BROWSER_PROFILES = {"Chrome": "auto", "Edge": "auto"}

# Windows background programs hidden by the "hide system processes" option.
SYSTEM_PROCESSES = {
    "svchost.exe", "runtimebroker.exe", "dllhost.exe", "conhost.exe",
    "backgroundtaskhost.exe", "searchprotocolhost.exe", "searchfilterhost.exe",
    "wmiprvse.exe", "taskhostw.exe", "smartscreen.exe", "audiodg.exe",
    "wudfhost.exe", "sgrmbroker.exe", "mousocoreworker.exe", "tiworker.exe",
    "trustedinstaller.exe", "compPkgSrv.exe".lower(), "sppsvc.exe",
    "systemsettingsbroker.exe", "wermgr.exe", "werfault.exe", "consent.exe",
    "system idle process", "system", "registry", "memory compression",
    "msmpeng.exe", "nissrv.exe", "mpcmdrun.exe", "securityhealthservice.exe",
    "useroobebroker.exe", "applicationframehost.exe", "rundll32.exe",
}

# File names we never log (temp / system files).
IGNORED_FILE_NAMES = {"desktop.ini", "thumbs.db"}
IGNORED_FILE_PREFIXES = ("~$", ".~")
IGNORED_FILE_SUFFIXES = (".tmp", ".pyc")

DEFAULT_SETTINGS = {
    "sources": {"process": True, "file": True, "browser": True},
    "watched_folders": DEFAULT_WATCH_DIRS,
    "hide_system_processes": True,
}
# ========================================================

log = logging.getLogger("capture")

# Engine state (module level, so the web app can call start()/stop()).
_store = None
_settings_path = None
_settings = json.loads(json.dumps(DEFAULT_SETTINGS))  # deep copy
_control_lock = threading.Lock()    # only one start/stop at a time
_stop_event = threading.Event()     # set() tells every source to stop
_threads = []
_observer = None
_started_at = None
_session_id = None                  # one id per Start -> Stop = one case for mining
_browser_info = {}                  # last check result per browser, shown in the UI


# ------------------------------------------------------------------
# Setup and settings
# ------------------------------------------------------------------
def init(store, settings_path):
    """Give the engine the database and the settings file to use."""
    global _store, _settings_path, _settings
    _store = store
    _settings_path = settings_path
    _settings = load_settings(settings_path)


def load_settings(path):
    """Read settings.json, filling in defaults for anything missing."""
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        settings["sources"].update(saved.get("sources", {}))
        settings["watched_folders"] = saved.get("watched_folders", settings["watched_folders"])
        settings["hide_system_processes"] = bool(saved.get("hide_system_processes", True))
    except (OSError, ValueError):
        pass  # first run: use defaults
    return settings


def get_settings():
    return json.loads(json.dumps(_settings))


def update_settings(new):
    """
    Check and save new settings. If capture is running, restart it so
    the change takes effect immediately. Raises ValueError for bad input.
    """
    global _settings
    settings = get_settings()
    if "sources" in new:
        for name, on in new["sources"].items():
            if name not in settings["sources"]:
                raise ValueError(f"Unknown source: {name}")
            settings["sources"][name] = bool(on)
    if "watched_folders" in new:
        folders = []
        for folder in new["watched_folders"]:
            folder = os.path.normpath(str(folder).strip().strip('"'))
            if not os.path.isdir(folder):
                raise ValueError(f"Folder does not exist: {folder}")
            if folder not in folders:
                folders.append(folder)
        settings["watched_folders"] = folders
    if "hide_system_processes" in new:
        settings["hide_system_processes"] = bool(new["hide_system_processes"])

    _settings = settings
    if _settings_path:
        with open(_settings_path, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
    if is_running():
        log.info("Settings changed while running: restarting sources")
        _restart()
    return get_settings()


# ------------------------------------------------------------------
# Start / stop
# ------------------------------------------------------------------
def is_running():
    return _started_at is not None


def start():
    """Start every enabled source. Returns False if it was already running."""
    global _started_at, _session_id
    with _control_lock:
        if is_running():
            return False
        _started_at = datetime.now()
        _session_id = "S-" + _started_at.strftime("%Y-%m-%d_%H-%M-%S")
        _start_sources()
        log.info("Capture started")
        return True


def stop():
    """Ask every source to stop and wait for them. Returns False if not running."""
    global _started_at
    with _control_lock:
        if not is_running():
            return False
        _stop_sources()
        _started_at = None
        log.info("Capture stopped")
        return True


def _restart():
    with _control_lock:
        _stop_sources()
        _start_sources()


def _start_sources():
    global _observer
    _stop_event.clear()
    _threads.clear()
    _browser_info.clear()
    sources = _settings["sources"]

    if sources.get("process"):
        _threads.append(threading.Thread(target=_process_loop, name="process-source"))
    if sources.get("browser"):
        _threads.append(threading.Thread(target=_browser_loop, name="browser-source"))
    for t in _threads:
        t.start()

    if sources.get("file"):
        _observer = Observer()
        handler = _FileHandler()
        for folder in _settings["watched_folders"]:
            if os.path.isdir(folder):
                _observer.schedule(handler, folder, recursive=True)
                log.info("Watching folder: %s", folder)
            else:
                log.warning("Skipping missing folder: %s", folder)
        _observer.start()


def _stop_sources():
    global _observer
    _stop_event.set()                  # every loop checks this event
    for t in _threads:
        t.join(timeout=15)
    _threads.clear()
    if _observer is not None:
        _observer.stop()
        _observer.join(timeout=10)
        _observer = None


def status():
    return {
        "running": is_running(),
        "started_at": _started_at.strftime("%Y-%m-%d %H:%M:%S") if _started_at else None,
        "session_id": _session_id if _started_at else None,
        "sources": dict(_settings["sources"]),
        "browser_info": dict(_browser_info),
    }


# ------------------------------------------------------------------
# Saving one event
# ------------------------------------------------------------------
def _emit(source, activity, case_id, details, when=None, **extra):
    """Build one event row and save it. extra = the detail columns."""
    when = when or datetime.now()
    event = {
        "case_id": case_id,
        "activity": activity,
        "timestamp": when.strftime("%Y-%m-%d %H:%M:%S"),
        "resource": USER,
        "source": source,
        "details": details,
        "session_id": _session_id,
        **extra,
    }
    try:
        _store.add(event)
        log.debug("%s %s %s | %s", source, activity, case_id, details)
    except Exception:  # never let one bad write kill a capture thread
        log.exception("Could not save event")


# ------------------------------------------------------------------
# 1. Process source
# ------------------------------------------------------------------
def _process_snapshot():
    """Return {(pid, create_time): info} for every running process."""
    result = {}
    # psutil fills in None (ad_value) when a field is AccessDenied,
    # and quietly skips processes that ended while we were looking.
    for p in psutil.process_iter(["pid", "name", "exe", "ppid", "create_time"], ad_value=None):
        info = p.info
        result[(info["pid"], info["create_time"])] = info
    # Remember the parent's NAME too: chrome.exe started by chrome.exe is a helper.
    names = {info["pid"]: info["name"] for info in result.values()}
    for info in result.values():
        info["parent_name"] = names.get(info["ppid"])
    return result


def _process_loop():
    """Every few seconds, compare the process list with the previous one."""
    try:
        seen = _process_snapshot()
    except Exception:
        log.exception("Process snapshot failed")
        seen = {}
    while not _stop_event.wait(PROCESS_POLL_SECONDS):
        try:
            current = _process_snapshot()
        except Exception:
            log.exception("Process snapshot failed")
            continue
        now = datetime.now()
        for key in current.keys() - seen.keys():
            _log_process("Started", current[key], now)
        for key in seen.keys() - current.keys():
            _log_process("Ended", seen[key], now)
        seen = current


def _log_process(activity, info, when):
    name = info.get("name") or "unknown"
    if _settings["hide_system_processes"] and name.lower() in SYSTEM_PROCESSES:
        return
    pid = info.get("pid")
    exe = info.get("exe") or ""
    _emit("process", activity, f"{name}_{pid}", f"{name} (pid {pid}) {exe}".strip(), when,
          pid=pid, process_name=name, exe_path=exe, parent_pid=info.get("ppid"),
          parent_name=info.get("parent_name"))


# ------------------------------------------------------------------
# 2. File source
# ------------------------------------------------------------------
FILE_ACTIONS = {"created": "Created", "modified": "Modified", "moved": "Moved", "deleted": "Deleted"}


def _file_is_ignored(path):
    norm = os.path.normcase(os.path.abspath(path))
    for own_dir in (DATA_DIR, APP_DIR):  # never log our own database / code writes
        own = os.path.normcase(os.path.abspath(own_dir))
        if norm == own or norm.startswith(own + os.sep):
            return True
    if "__pycache__" in norm:
        return True
    name = os.path.basename(norm)
    return (name in IGNORED_FILE_NAMES or name.startswith(IGNORED_FILE_PREFIXES)
            or name.endswith(IGNORED_FILE_SUFFIXES))


def _file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return None  # file is gone or locked


class _FileHandler(FileSystemEventHandler):
    """watchdog calls on_any_event for every change in a watched folder."""

    def __init__(self):
        super().__init__()
        self.case_for_path = {}   # follows renames: new path -> original case id
        self.last_modified = {}   # path -> time, to merge duplicate Modified events

    def on_any_event(self, event):
        if event.is_directory:
            return
        activity = FILE_ACTIONS.get(event.event_type)
        if not activity:
            return
        src = os.fsdecode(event.src_path)
        dest = os.fsdecode(event.dest_path) if event.event_type == "moved" else None
        final_path = dest or src
        if _file_is_ignored(final_path):
            return

        key = os.path.normcase(src)
        if activity == "Modified":
            now = time.monotonic()
            if now - self.last_modified.get(key, 0) < 1.0:
                return  # Windows often sends 2-3 Modified events for one save
            self.last_modified[key] = now

        case_id = self.case_for_path.get(key, os.path.basename(src))
        if activity == "Moved":
            self.case_for_path.pop(key, None)
            self.case_for_path[os.path.normcase(dest)] = case_id
            details = f"{src} -> {dest}"
        elif activity == "Deleted":
            self.case_for_path.pop(key, None)
            details = src
        else:
            details = src

        _emit("file", activity, case_id, details,
              file_path=final_path, old_path=src if dest else None,
              file_size=None if activity == "Deleted" else _file_size(final_path))


# ------------------------------------------------------------------
# 3. Browser source
# ------------------------------------------------------------------
def _browser_loop():
    """Every few seconds, read visits newer than the last one we saved."""
    start_time = browser_history.local_to_chrome_time(datetime.now())
    last_seen = {}  # history file path -> newest visit_time already saved
    while True:
        stopping = _stop_event.wait(BROWSER_POLL_SECONDS)
        for browser in browser_history.BROWSER_USER_DATA:
            _check_browser(browser, last_seen, start_time)
        if stopping:
            break  # we did one last check after Stop was pressed


def _check_browser(browser, last_seen, start_time):
    info = {"last_check": datetime.now().strftime("%H:%M:%S"), "new_visits": 0, "error": None}
    _browser_info[browser] = info
    path = browser_history.find_history_file(browser, BROWSER_PROFILES.get(browser, "auto"))
    if not path:
        info["error"] = "History file not found"
        return
    info["profile"] = os.path.basename(os.path.dirname(path))
    last_seen.setdefault(path, start_time)  # only visits after capture started
    work_dir = os.path.join(tempfile.gettempdir(), "ProcessMiningDemo_history", browser)
    try:
        visits, copied = browser_history.read_new_visits(path, last_seen[path], work_dir)
    except Exception as e:  # locked file, broken copy, ...
        info["error"] = f"{type(e).__name__}: {e}"
        log.warning("[browser] %s: read error: %s", browser, e)
        return

    for v in visits:
        _emit("browser", "Visited", f"Browser_{browser}", f"{v['title']} | {v['url']}",
              v["timestamp"], browser=browser, title=v["title"], url=v["url"], domain=v["domain"])
        last_seen[path] = max(last_seen[path], v["visit_time"])
    info["new_visits"] = len(visits)
    info["copied"] = ["History"] + ["History" + s for s in copied]
    log.info("[browser] %s (%s): %d new visit(s) | copied: %s",
             browser, info["profile"], len(visits), ", ".join(info["copied"]))
