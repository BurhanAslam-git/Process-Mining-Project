"""
traces.py - turn captured events into TRACES (the input of process mining).

Three decisions make an event log out of raw events:
  1. CASE NOTION   - which events belong to the same case?
       "session"  : one Start -> Stop recording = one case   (default)
       "original" : the CaseID column (one process / one file = one case)
  2. ACTIVITY NAME - a readable label, e.g. 'Started notepad.exe' -> 'Open Notepad'
  3. ORDER         - sort the events of a case by time -> that list is the trace

The result is a Counter {trace_tuple: number_of_cases}, used by discovery.py.
"""
import string
from collections import Counter, OrderedDict
from datetime import datetime, timedelta
from xml.sax.saxutils import quoteattr

# ======================= SETTINGS =======================
# Friendly names for common programs ("Open Excel" instead of "Open EXCEL.EXE").
APP_NAMES = {
    "chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox",
    "notepad.exe": "Notepad", "excel.exe": "Excel", "winword.exe": "Word",
    "powerpnt.exe": "PowerPoint", "code.exe": "VS Code", "explorer.exe": "Explorer",
    "mspaint.exe": "Paint", "calculatorapp.exe": "Calculator", "calc.exe": "Calculator",
    "whatsapp.exe": "WhatsApp", "teams.exe": "Teams", "ms-teams.exe": "Teams",
}
# Background helpers that are never part of "what the user did".
IGNORED_APPS = {
    "openwith.exe", "filecoauth.exe", "searchapp.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe",
    "msedgewebview2.exe", "crashpad_handler.exe", "identity_helper.exe",
    "screenclippinghost.exe", "lockapp.exe", "ctfmon.exe", "onedrive.exe",
    "elevation_service.exe", "notification_helper.exe", "setup.exe",
}
# Events without a session id (recorded by an older version) are split into
# cases wherever there is a pause longer than this.
SESSION_GAP_MINUTES = 30
# ========================================================

CASE_NOTIONS = {"session": "Recording session (Start -> Stop)",
                "original": "Original CaseID (one process / one file)"}

# Textbook logs (W. van der Aalst, Process Mining) to show what each algorithm does.
SAMPLE_LOGS = {
    "L1": ("Textbook L1: [<a,b,c,d>^3, <a,c,b,d>^2, <a,e,d>]",
           {("a", "b", "c", "d"): 3, ("a", "c", "b", "d"): 2, ("a", "e", "d"): 1}),
    "loop1": ("Length-1 loop: [<a,c>, <a,b,c>^2, <a,b,b,c>, <a,b,b,b,c>]  (Alpha fails, Alpha+ works)",
              {("a", "c"): 1, ("a", "b", "c"): 2, ("a", "b", "b", "c"): 1, ("a", "b", "b", "b", "c"): 1}),
    "loop2": ("Length-2 loop: [<a,b,d>^2, <a,b,c,b,d>, <a,b,c,b,c,b,d>]  (Alpha fails, Alpha+ works)",
              {("a", "b", "d"): 2, ("a", "b", "c", "b", "d"): 1, ("a", "b", "c", "b", "c", "b", "d"): 1}),
    "choice": ("Choice + parallel: [<a,b,c,e>, <a,c,b,e>, <a,d,e>^2]",
               {("a", "b", "c", "e"): 1, ("a", "c", "b", "e"): 1, ("a", "d", "e"): 2}),
}


def app_name(process_name):
    name = (process_name or "unknown").lower()
    return APP_NAMES.get(name, (process_name or "unknown").rsplit(".", 1)[0])


def process_label(e, pid_names, running):
    """
    'Open X' / 'Close X' at APP level, not process level.
    One app often has many processes (Chrome starts ~20 helpers; Windows 11
    Notepad starts a launcher that starts the real window and then exits).
    running = {app: set of pids of this app started in this case}
      Started: count the process unless it is a helper of an app that was
               already open before the case. First one -> 'Open X'.
      Ended:   last counted process gone -> 'Close X'.
               An app that was open before the case and now closes -> 'Close X'.
    """
    name = (e.get("process_name") or "").lower()
    if name in IGNORED_APPS:
        return None
    app = app_name(e.get("process_name"))
    parent = (e.get("parent_name") or pid_names.get(e.get("parent_pid")) or "").lower()
    child_of_same_app = parent == name
    pids = running.setdefault(app, set())
    if e["activity"] == "Started":
        if child_of_same_app and e.get("parent_pid") not in pids:
            return None                      # helper of an app that was already open
        pids.add(e.get("pid"))
        return f"Open {app}" if len(pids) == 1 else None
    if e["activity"] == "Ended":
        if e.get("pid") in pids:
            pids.discard(e.get("pid"))
            return None if pids else f"Close {app}"
        return None if child_of_same_app or pids else f"Close {app}"
    return None


def activity_label(e, pid_names, running):
    """The activity name of one event in the trace, or None to leave it out."""
    if e["source"] == "process":
        return process_label(e, pid_names, running)
    if e["source"] == "file":
        if e["activity"] == "Moved":
            same_folder = (e.get("old_path") or "").rsplit("\\", 1)[0] == (e.get("file_path") or "").rsplit("\\", 1)[0]
            return "Rename file" if same_folder else "Move file"
        return {"Created": "Create file", "Modified": "Edit file", "Deleted": "Delete file"}.get(e["activity"])
    if e["source"] == "browser":
        domain = (e.get("domain") or "").lower()
        domain = domain[4:] if domain.startswith("www.") else domain
        return f"Visit {domain or 'page'}"
    return e["activity"]


def _session_of(events):
    """Give every event a case id = its recording session."""
    cases, last_time, current = [], None, None
    for e in events:
        if e.get("session_id"):
            cases.append(e["session_id"])
            continue
        t = datetime.strptime(e["timestamp"], "%Y-%m-%d %H:%M:%S")
        if last_time is None or t - last_time > timedelta(minutes=SESSION_GAP_MINUTES):
            current = "Old-" + t.strftime("%Y-%m-%d_%H-%M")
        last_time = t
        cases.append(current)
    return cases


def build_cases(events, case_notion="session", collapse=True):
    """
    events: rows from the database, oldest first.
    Returns an OrderedDict  case_id -> list of {activity, timestamp, event_id}.
    """
    pid_names = {e["pid"]: e["process_name"] for e in events if e["source"] == "process"}
    case_ids = _session_of(events) if case_notion == "session" else [e["case_id"] for e in events]
    cases = OrderedDict()
    running = {}  # case_id -> {app: pids}, for app-level Open/Close
    for e, case_id in zip(events, case_ids):
        label = activity_label(e, pid_names, running.setdefault(case_id, {}))
        if not label:
            continue
        trace = cases.setdefault(case_id, [])
        if collapse and trace and trace[-1]["activity"] == label:
            continue  # "Edit file, Edit file, Edit file" -> one "Edit file"
        trace.append({"activity": label, "timestamp": e["timestamp"], "event_id": e["id"],
                      "resource": e.get("resource")})
    return cases


def filter_cases(cases, exclude=(), only_case=None, exclude_cases=(), collapse=False):
    """Remove unwanted activities and cases, or keep a single case. Drops empty traces.
    collapse=True also merges repeats that appear after removing an activity."""
    exclude, exclude_cases = set(exclude), set(exclude_cases)
    out = OrderedDict()
    for cid, events in cases.items():
        if only_case and cid != only_case:
            continue
        if not only_case and cid in exclude_cases:
            continue
        kept, last = [], None
        for ev in events:
            if ev["activity"] in exclude or (collapse and ev["activity"] == last):
                continue
            kept.append(ev)
            last = ev["activity"]
        if kept:
            out[cid] = kept
    return out


def to_log(cases):
    """Cases -> multiset of traces, the input of the mining algorithms."""
    return Counter(tuple(ev["activity"] for ev in evs) for evs in cases.values())


def sample_cases(name):
    """A textbook log, as cases, so it goes through the same pipeline."""
    _, log = SAMPLE_LOGS[name]
    cases, k = OrderedDict(), 1
    for trace, n in log.items():
        for _ in range(n):
            cases[f"case {k}"] = [{"activity": a, "timestamp": None, "event_id": None} for a in trace]
            k += 1
    return cases


def letters_for(activities):
    """a, b, c, ... z, aa, ab ... - short names like in the lecture slides.
    If the activities already are single letters (textbook logs), keep them."""
    if all(len(a) == 1 and a.islower() for a in activities):
        return {a: a for a in activities}
    out = {}
    for i, act in enumerate(activities):
        letters = string.ascii_lowercase
        out[act] = letters[i] if i < 26 else letters[i // 26 - 1] + letters[i % 26]
    return out


def to_xes(cases):
    """Write cases as XES (the standard event log format of ProM / PM4Py / Disco)."""
    offset = datetime.now().astimezone().strftime("%z")
    offset = offset[:3] + ":" + offset[3:]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<log xes.version="1.0" xes.features="nested-attributes" xmlns="http://www.xes-standard.org/">',
             '  <extension name="Concept" prefix="concept" uri="http://www.xes-standard.org/concept.xesext"/>',
             '  <extension name="Time" prefix="time" uri="http://www.xes-standard.org/time.xesext"/>',
             '  <extension name="Organizational" prefix="org" uri="http://www.xes-standard.org/org.xesext"/>',
             '  <string key="concept:name" value="ProcessMiningDemo"/>']
    base = datetime(2000, 1, 1)
    for cid, events in cases.items():
        lines.append("  <trace>")
        lines.append(f'    <string key="concept:name" value={quoteattr(str(cid))}/>')
        for i, ev in enumerate(events):
            ts = ev["timestamp"] or (base + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
            lines.append("    <event>")
            lines.append(f'      <string key="concept:name" value={quoteattr(ev["activity"])}/>')
            lines.append(f'      <date key="time:timestamp" value="{ts.replace(" ", "T")}.000{offset}"/>')
            if ev.get("resource"):
                lines.append(f'      <string key="org:resource" value={quoteattr(ev["resource"])}/>')
            lines.append("    </event>")
        lines.append("  </trace>")
    lines.append("</log>")
    return "\n".join(lines) + "\n"
