# Process Mining Demo

Records your own Windows activity as an **event log**, builds **traces**, and discovers **Petri nets** with **Alpha**, **Alpha+** and the **Inductive Miner**, all written from scratch in Python.

Course project for *Process Mining & Simulation*, by **Burhan Aslam** (23I-3097, BS Software Engineering).

![Capture page while recording](docs/screenshots/capture_running.png)

## Features

- **Live capture** from three sources:
  - **Programs** (`psutil`): Started and Ended
  - **Files** (`watchdog`): Created, Modified, Moved and Deleted
  - **Browser history** (Chrome and Edge): Visited
- **Capture page:** Start and Stop, choose sources, watched folders, a live event table with filters, event details, and CSV export.
- **Trace building:** a recording session (Start → Stop) is a case. Events get readable activity names (*Open Notepad*, *Rename file*, *Visit youtube.com*). The page shows variants and the log in `L = [<a,b,c>^2, …]` notation.
- **Process discovery:** footprint matrix, then Alpha, Alpha+ and Inductive Miner (process tree), each drawn as a Petri net (SVG). Each model shows its algorithm steps.
- **Model quality checks:** token-replay fitness ("Replays X / Y cases") and a workflow-net check.
- **Textbook sample logs** (van der Aalst: L1, length-1 and length-2 loops, choice and parallel) to check the algorithms.
- **XES export** for ProM, Disco and PM4Py.

## Quick start

Requirements: Windows 10/11, Python 3.10 or newer. Chrome or Edge is needed only for browser events.

```powershell
git clone https://github.com/BurhanAslam-git/Process-Mining-Project.git
cd Process-Mining-Project
python -m pip install -r requirements.txt
python -m pytest        # 24 tests
python app.py           # open http://127.0.0.1:5000
```

1. Press **Start**. Then do a task: open Notepad, create, edit, rename and delete a Desktop file, and close Notepad. Press **Stop**.
2. Repeat this 2–3 times.
3. Click **Process Discovery →** and compare the three algorithm tabs.

Press `Ctrl + C` in the terminal to quit. Data is stored in `C:\ProcessMiningDemo\`: `events.db`, `settings.json` and `event_log.csv`.

## How traces are captured

| Source | Method | Activities |
|---|---|---|
| Programs | `psutil` snapshot every 2 s, compared with the previous snapshot. The key is (pid, create time). | Started, Ended |
| Files | `watchdog` events for the watched folders. The case id follows a file through renames. | Created, Modified, Moved, Deleted |
| Browser | Every 5 s, copy `History` with its `-wal` and `-journal` files, then read visits made after Start. Chrome time is µs since 1601. | Visited |

Each event is stored in SQLite with case id, activity, timestamp, resource, source and session id. `traces.py` then:

- groups the events by case notion: a session by default, or the original case id;
- gives each event a readable name at the app level, skipping helper processes;
- sorts each case by time to make its trace.

## Example result

I recorded the same task 3 times: create, edit, rename, edit, delete. The third time had no rename. The log is
`L = [<a,b,c,b,d>^2, <a,b,d>]`.

| Algorithm | Fitness | Workflow net | Why |
|---|---|---|---|
| Alpha | 1/3 | No | `b,c,b` (Edit, Rename, Edit) looks like parallelism |
| Alpha+ | 1/3 | No | Needs both `b c b` and `c b c` |
| Inductive Miner | 3/3 | Yes | Tree `->( a, *( b, c ), d )` |

| Alpha | Inductive Miner |
|---|---|
| ![Alpha](docs/screenshots/alpha.png) | ![Inductive Miner](docs/screenshots/inductive_miner.png) |

The traces, variants and footprint matrix for this log:

![Traces and footprint](docs/screenshots/traces_footprint.png)

## Project structure

| File | Purpose |
|---|---|
| `app.py` | Flask server and JSON API (127.0.0.1:5000 only) |
| `capture_engine.py` | Process, file and browser capture threads; start/stop; settings |
| `browser_history.py` | Safe copy and read of Chrome/Edge history |
| `storage.py` | SQLite event store, filters, CSV export |
| `traces.py` | Case notion, activity labels, traces, sample logs, XES export |
| `discovery.py` | Footprint, Alpha, Alpha+, Inductive Miner, Petri nets, fitness |
| `static/` | Capture page and Process Discovery page (HTML/CSS/JS, no CDN) |
| `tests/` | pytest suite (24 tests) |
| `Project_Guide.pdf` | Submission guide with screenshots |
| `README_URDU.md`, `DISCOVERY_GUIDE.md`, `DEMO_SCRIPT.md` | Detailed guides in Roman Urdu |

## Privacy

The app records only program names, file paths and visited URLs. It **never** records keystrokes, screenshots, the clipboard, passwords, cookies or file contents. It reads only a copy of the browser history and never writes to browser files. The server listens on `127.0.0.1` only.

**Limits:**
- Programs that run for less than 2 s can be missed.
- Browser visits arrive about 10 s late.
- Only Chrome and Edge are supported.
