"""
app.py - the local web app.

Run:   python app.py
Open:  http://127.0.0.1:5000

It only listens on 127.0.0.1, so other computers on the network cannot open it.
"""
import logging
import os
from collections import Counter
from datetime import datetime, timedelta

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

import capture_engine
import discovery
import traces
from storage import EventStore

HOST = "127.0.0.1"   # localhost only - never "0.0.0.0"
PORT = 5000
MAX_ALPHA_ACTIVITIES = 20  # Alpha's search for place pairs grows very fast with more
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def create_app(data_dir=capture_engine.DATA_DIR):
    """Build the Flask app. Tests pass a temporary data_dir."""
    os.makedirs(data_dir, exist_ok=True)
    store = EventStore(os.path.join(data_dir, "events.db"))
    capture_engine.init(store, os.path.join(data_dir, "settings.json"))
    csv_path = os.path.join(data_dir, "event_log.csv")

    app = Flask(__name__, static_folder=None)

    # ---------- the web page ----------
    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.get("/static/<path:name>")
    def static_files(name):
        return send_from_directory(STATIC_DIR, name)

    # ---------- status / start / stop ----------
    @app.get("/api/status")
    def api_status():
        counts = store.counts()
        five_min_ago = (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        return jsonify({
            **capture_engine.status(),
            "counts": counts,
            "total": sum(counts.values()),
            "last_5_min": store.count_since(five_min_ago),
            "activities": store.activities(),
        })

    @app.post("/api/start")
    def api_start():
        started = capture_engine.start()
        return jsonify({"ok": True, "changed": started, **capture_engine.status()})

    @app.post("/api/stop")
    def api_stop():
        stopped = capture_engine.stop()
        return jsonify({"ok": True, "changed": stopped, **capture_engine.status()})

    # ---------- events ----------
    @app.get("/api/events")
    def api_events():
        a = request.args

        def time_arg(name):
            # The HTML time input sends "2025-01-01T10:30"; the DB uses "2025-01-01 10:30:00".
            value = a.get(name, "").strip().replace("T", " ")
            if value and len(value) == 16:
                value += ":59" if name == "until" else ":00"
            return value or None

        try:
            limit = max(1, min(int(a.get("limit", 100)), 1000))
            offset = max(0, int(a.get("offset", 0)))
        except ValueError:
            return jsonify({"error": "limit and offset must be numbers"}), 400
        events, total = store.query(
            limit=limit, offset=offset,
            source=a.get("source") or None, activity=a.get("activity") or None,
            text=a.get("q") or a.get("text") or None,
            since=time_arg("since"), until=time_arg("until"))
        return jsonify({"events": events, "total": total, "limit": limit, "offset": offset})

    @app.get("/api/events/<int:event_id>")
    def api_event(event_id):
        event = store.get(event_id)
        if not event:
            return jsonify({"error": "not found"}), 404
        return jsonify(event)

    # ---------- export / clear ----------
    @app.get("/api/export")
    def api_export():
        try:
            rows = store.export_csv(csv_path)
        except PermissionError:
            return jsonify({"error": f"{csv_path} is open in another program (Excel?). Close it and try again."}), 409
        app.logger.info("Exported %d rows to %s", rows, csv_path)
        return send_file(csv_path, mimetype="text/csv", as_attachment=True,
                         download_name="event_log.csv", max_age=0)

    @app.post("/api/clear")
    def api_clear():
        # The UI shows a confirm() box first and then sends {"confirm": true}.
        if not (request.get_json(silent=True) or {}).get("confirm"):
            return jsonify({"error": "send {\"confirm\": true} to clear"}), 400
        store.clear()
        return jsonify({"ok": True})

    # ---------- process mining (traces + Alpha / Alpha+ / Inductive Miner) ----------
    @app.get("/mining")
    def mining_page():
        return send_from_directory(STATIC_DIR, "mining.html")

    def cases_from_request(body):
        """Build the cases the user asked for: which log, case notion, filters."""
        log_name = body.get("log", "captured")
        collapse = bool(body.get("collapse", True))
        if log_name in traces.SAMPLE_LOGS:
            all_cases = traces.sample_cases(log_name)
            collapse = False  # textbook logs are used exactly as written (a,b,b,c stays)
        else:
            all_cases = traces.build_cases(store.all_events(), body.get("case_notion", "session"),
                                           collapse=collapse)
        chosen = traces.filter_cases(all_cases, exclude=body.get("exclude", []),
                                     only_case=body.get("case") or None,
                                     exclude_cases=body.get("exclude_cases", []),
                                     collapse=collapse)
        return all_cases, chosen

    @app.post("/api/mining")
    def api_mining():
        body = request.get_json(silent=True) or {}
        all_cases, cases = cases_from_request(body)

        # All activities (before the activity filter), so the UI can show checkboxes.
        act_counts = Counter(ev["activity"] for evs in all_cases.values() for ev in evs)
        log = traces.to_log(cases)
        acts = discovery.activities_of(log)
        letters = traces.letters_for(acts)
        result = {
            "case_notions": traces.CASE_NOTIONS,
            "samples": {k: v[0] for k, v in traces.SAMPLE_LOGS.items()},
            "all_cases": [{"id": cid, "length": len(evs), "trace": [ev["activity"] for ev in evs]}
                          for cid, evs in all_cases.items()],
            "activity_counts": act_counts.most_common(),
            "letters": letters,
            "cases": [{"id": cid, "trace": [ev["activity"] for ev in evs],
                       "start": evs[0]["timestamp"], "end": evs[-1]["timestamp"]}
                      for cid, evs in cases.items()],
            "variants": [{"trace": list(t), "count": n} for t, n in log.most_common()],
            "models": {},
        }
        if not log:
            return jsonify(result)

        fp_acts, matrix = discovery.footprint(log)
        result["footprint"] = {"activities": fp_acts,
                               "matrix": [[matrix[(a, b)] for b in fp_acts] for a in fp_acts]}

        def model(name, run):
            try:
                net, steps, extra = run()
                fit = discovery.fitness(net, log)
                result["models"][name] = {"net": net.to_dict(letters), "steps": steps,
                                          "fitness": fit,
                                          "problems": discovery.workflow_net_problems(net),
                                          **extra}
            except Exception as e:  # show the problem in the UI instead of crashing
                app.logger.exception("%s failed", name)
                result["models"][name] = {"error": f"{type(e).__name__}: {e}"}

        if len(acts) > MAX_ALPHA_ACTIVITIES:
            msg = (f"{len(acts)} activities: too many for Alpha (it tries many place pairs). "
                   f"Untick some activities to get <= {MAX_ALPHA_ACTIVITIES}.")
            result["models"]["alpha"] = result["models"]["alpha_plus"] = {"error": msg}
        else:
            model("alpha", lambda: (*discovery.alpha(log), {}))
            model("alpha_plus", lambda: (*discovery.alpha_plus(log), {}))

        def run_im():
            tree, steps = discovery.inductive_miner(log)
            return discovery.tree_to_petri_net(tree), steps, {"tree": discovery.tree_to_text(tree)}
        model("inductive", run_im)
        return jsonify(result)

    @app.post("/api/mining/xes")
    def api_mining_xes():
        _, cases = cases_from_request(request.get_json(silent=True) or {})
        return Response(traces.to_xes(cases), mimetype="application/xml",
                        headers={"Content-Disposition": "attachment; filename=event_log.xes"})

    # ---------- settings ----------
    @app.get("/api/settings")
    def api_get_settings():
        return jsonify({
            **capture_engine.get_settings(),
            "default_folders": capture_engine.DEFAULT_WATCH_DIRS,
            "system_processes": sorted(capture_engine.SYSTEM_PROCESSES),
            "data_dir": data_dir,
        })

    @app.post("/api/settings")
    def api_set_settings():
        try:
            return jsonify(capture_engine.update_settings(request.get_json(force=True) or {}))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)  # hide the 2-second poll requests
    app = create_app()
    print(f"Open http://{HOST}:{PORT} in your browser. Press Ctrl+C to quit.")
    try:
        app.run(host=HOST, port=PORT, debug=False, use_reloader=False, threaded=True)
    finally:
        capture_engine.stop()  # make sure every capture thread ends before we exit
