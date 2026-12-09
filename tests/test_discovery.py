"""Tests for traces.py and discovery.py, checked against textbook answers."""
from collections import Counter

import discovery as d
import traces as tr

L1 = Counter(tr.SAMPLE_LOGS["L1"][1])
LOOP1 = Counter(tr.SAMPLE_LOGS["loop1"][1])
LOOP2 = Counter(tr.SAMPLE_LOGS["loop2"][1])


def places_of(net):
    """Places as (inputs, outputs) sets of activity labels, ignoring start/end."""
    out = set()
    for p in net.places:
        if p in (net.source, net.sink):
            continue
        ins = frozenset(net.transitions[t] for t in net.preset(p))
        outs = frozenset(net.transitions[t] for t in net.postset(p))
        out.add((ins, outs))
    return out


def test_footprint_L1():
    acts, m = d.footprint(L1)
    assert m[("a", "b")] == "->" and m[("b", "a")] == "<-"
    assert m[("b", "c")] == "||"
    assert m[("a", "d")] == "#" and m[("b", "e")] == "#"


def test_alpha_L1_matches_textbook():
    net, _ = d.alpha(L1)
    F = frozenset
    assert places_of(net) == {(F("a"), F("be")), (F("a"), F("ce")), (F("be"), F("d")), (F("ce"), F("d"))}
    assert d.fitness(net, L1)["fitting_cases"] == 6
    assert d.workflow_net_problems(net) == []


def test_alpha_fails_on_length_one_loop_but_alpha_plus_works():
    net, _ = d.alpha(LOOP1)
    assert any("'b'" in p for p in d.workflow_net_problems(net))  # b is disconnected
    net, steps = d.alpha_plus(LOOP1)
    assert d.workflow_net_problems(net) == []
    assert d.fitness(net, LOOP1)["fitting_cases"] == sum(LOOP1.values())
    b = next(t for t, l in net.transitions.items() if l == "b")
    assert net.preset(b) == net.postset(b)  # b is a self-loop on one place


def test_alpha_fails_on_length_two_loop_but_alpha_plus_works():
    net, _ = d.alpha(LOOP2)
    assert d.fitness(net, LOOP2)["fitting_cases"] < sum(LOOP2.values())
    net, _ = d.alpha_plus(LOOP2)
    F = frozenset
    assert places_of(net) == {(F("ac"), F("b")), (F("b"), F("cd"))}
    assert d.fitness(net, LOOP2)["fitting_cases"] == sum(LOOP2.values())


def test_inductive_miner_trees():
    assert d.tree_to_text(d.inductive_miner(L1)[0]) == "->( a, X( +( b, c ), e ), d )"
    assert d.tree_to_text(d.inductive_miner(LOOP1)[0]) == "->( a, X( tau, *( b, tau ) ), c )"
    assert d.tree_to_text(d.inductive_miner(LOOP2)[0]) == "->( a, *( b, c ), d )"


def test_inductive_miner_always_fits_and_is_workflow_net():
    logs = [L1, LOOP1, LOOP2, Counter({("x", "y", "x", "y", "z"): 1, ("z",): 1, ("y", "x"): 2})]
    for log in logs:
        net = d.tree_to_petri_net(d.inductive_miner(log)[0])
        assert d.fitness(net, log)["fitting_cases"] == sum(log.values())
        assert d.workflow_net_problems(net) == []


def test_single_trace_gives_a_sequence():
    log = Counter({("Open Notepad", "Create file", "Edit file", "Close Notepad"): 1})
    assert d.tree_to_text(d.inductive_miner(log)[0]) == "->( Open Notepad, Create file, Edit file, Close Notepad )"
    net, _ = d.alpha(log)
    assert len(places_of(net)) == 3 and d.fitness(net, log)["fitting_cases"] == 1


# ---------------- traces.py ----------------
def ev(i, source, activity, ts, session="S1", **kw):
    return {"id": i, "source": source, "activity": activity, "timestamp": ts,
            "case_id": kw.pop("case_id", "c"), "session_id": session, "resource": "u", **kw}


def test_build_cases_labels_and_helpers():
    events = [
        ev(1, "process", "Started", "2025-01-01 10:00:00", pid=10, process_name="notepad.exe", parent_pid=1),
        ev(2, "process", "Started", "2025-01-01 10:00:01", pid=11, process_name="chrome.exe", parent_pid=5,
           parent_name="explorer.exe"),
        ev(3, "process", "Started", "2025-01-01 10:00:02", pid=12, process_name="chrome.exe", parent_pid=11),  # helper
        ev(4, "browser", "Visited", "2025-01-01 10:00:03", domain="www.youtube.com"),
        ev(5, "file", "Created", "2025-01-01 10:00:04", file_path=r"C:\d\a.txt"),
        ev(6, "file", "Modified", "2025-01-01 10:00:05", file_path=r"C:\d\a.txt"),
        ev(7, "file", "Modified", "2025-01-01 10:00:06", file_path=r"C:\d\a.txt"),
        ev(8, "file", "Moved", "2025-01-01 10:00:07", old_path=r"C:\d\a.txt", file_path=r"C:\d\b.txt"),
        ev(9, "process", "Started", "2025-01-01 10:00:08", pid=13, process_name="OpenWith.exe", parent_pid=1),
        ev(10, "process", "Ended", "2025-01-01 10:00:09", pid=10, process_name="notepad.exe", parent_pid=1),
        ev(11, "file", "Deleted", "2025-01-01 11:00:00", session="S2", file_path=r"C:\d\b.txt"),
    ]
    cases = tr.build_cases(events, "session")
    assert list(cases) == ["S1", "S2"]
    assert [e["activity"] for e in cases["S1"]] == [
        "Open Notepad", "Open Chrome", "Visit youtube.com", "Create file", "Edit file",
        "Rename file", "Close Notepad"]
    log = tr.to_log(tr.filter_cases(cases, exclude=["Open Chrome"]))
    assert log[("Delete file",)] == 1
    one = tr.filter_cases(cases, only_case="S2")
    assert list(one) == ["S2"]


def test_app_level_open_close():
    # Windows 11 Notepad: launcher (pid 1) starts the real window (pid 2) and exits.
    # Chrome was already open (pid 50, not in the log): its helpers must be ignored.
    events = [
        ev(1, "process", "Started", "2025-01-01 10:00:00", pid=1, process_name="Notepad.exe", parent_pid=9, parent_name="powershell.exe"),
        ev(2, "process", "Started", "2025-01-01 10:00:00", pid=2, process_name="Notepad.exe", parent_pid=1, parent_name="Notepad.exe"),
        ev(3, "process", "Ended", "2025-01-01 10:00:02", pid=1, process_name="Notepad.exe", parent_pid=9),
        ev(4, "process", "Started", "2025-01-01 10:00:03", pid=60, process_name="chrome.exe", parent_pid=50, parent_name="chrome.exe"),
        ev(5, "process", "Ended", "2025-01-01 10:00:04", pid=61, process_name="chrome.exe", parent_pid=50, parent_name="chrome.exe"),
        ev(6, "file", "Created", "2025-01-01 10:00:05", file_path=r"C:\d\a.txt"),
        ev(7, "process", "Ended", "2025-01-01 10:00:09", pid=2, process_name="Notepad.exe", parent_pid=1),
    ]
    trace = [e["activity"] for e in tr.build_cases(events, "session")["S1"]]
    assert trace == ["Open Notepad", "Create file", "Close Notepad"]


def test_old_events_without_session_split_by_gap():
    events = [ev(1, "file", "Created", "2025-01-01 10:00:00", session=None),
              ev(2, "file", "Deleted", "2025-01-01 10:05:00", session=None),
              ev(3, "file", "Created", "2025-01-01 12:00:00", session=None)]
    assert len(tr.build_cases(events, "session")) == 2


def test_xes_export_is_valid_xml():
    import xml.etree.ElementTree as ET
    xes = tr.to_xes(tr.sample_cases("L1"))
    root = ET.fromstring(xes)
    ns = "{http://www.xes-standard.org/}"
    assert len(root.findall(f"{ns}trace")) == 6
    assert root.find(f"{ns}trace/{ns}event/{ns}string").get("value") == "a"


def test_mining_api(tmp_path):
    from app import create_app
    c = create_app(str(tmp_path)).test_client()
    body = c.post("/api/mining", json={"log": "L1"}).get_json()
    assert body["models"]["inductive"]["tree"] == "->( a, X( +( b, c ), e ), d )"
    assert body["models"]["alpha"]["fitness"]["fitting_cases"] == 6
    assert len(body["variants"]) == 3
    one = c.post("/api/mining", json={"log": "L1", "case": "case 6"}).get_json()
    assert one["variants"] == [{"trace": ["a", "e", "d"], "count": 1}]
    assert c.post("/api/mining/xes", json={"log": "L1"}).data.startswith(b"<?xml")
    assert c.get("/mining").status_code == 200
    # repeated activities in a sample must survive (they are the length-1 loop)
    loop = c.post("/api/mining", json={"log": "loop1", "collapse": True}).get_json()
    assert ["a", "b", "b", "c"] in [v["trace"] for v in loop["variants"]]
    assert loop["models"]["alpha_plus"]["problems"] == []
    assert loop["models"]["alpha"]["problems"]  # Alpha leaves b disconnected
