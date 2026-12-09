# Process Mining Demo – Plan

## 1. Architecture

```
Browser (http://127.0.0.1:5000)
   │  fetch() every 2 s  (static/index.html + app.js + style.css)
   ▼
app.py  (Flask, bound to 127.0.0.1 only)
   │  start()/stop()/status()          │ add / query / export / clear
   ▼                                   ▼
capture_engine.py  ─── events ───►  storage.py  ──►  C:\ProcessMiningDemo\events.db
   ├─ process thread  (psutil, every 2 s)
   ├─ file observer   (watchdog)
   └─ browser thread  (browser_history.py, every 5 s)
```

| File | Job |
|------|-----|
| `app.py` | Flask web server and JSON API. Starts on 127.0.0.1:5000. |
| `capture_engine.py` | SETTINGS block at the top (folders, system-process list, poll times). `start()` and `stop()` run the three capture sources in normal (non-daemon) threads that stop through one `threading.Event`. |
| `browser_history.py` | Chrome time conversion; copies `History` plus `History-wal` / `History-journal` into a temp folder and reads new visits from the copy. Used by the engine and by `capture_all.py`. |
| `storage.py` | `EventStore` class: SQLite table `events`, one lock for all writes, short retry on "database is locked", queries with filters, CSV export, clear. |
| `static/` | Single page UI: plain HTML, CSS and JavaScript. No CDN. |
| `capture_all.py` | Original console script, kept. Browser bug fixed by using `browser_history.py`. |
| `tests/` | pytest tests. |
| `C:\ProcessMiningDemo\` | Data folder: `events.db`, `settings.json`, exported `event_log.csv`. Kept outside the code folder, so writing to the database never triggers file events. |

The code stays in `Desktop\ProcessMiningDemo`, where `capture_all.py` already is.

## 2. Data model

Table `events`:

| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER PK | auto increment |
| case_id | TEXT | process: `name_pid`; file: file name (follows renames); browser: `Browser_Chrome` |
| activity | TEXT | Started, Ended, Created, Modified, Moved, Deleted, Visited |
| timestamp | TEXT | local time `YYYY-MM-DD HH:MM:SS` (sorts as text) |
| resource | TEXT | Windows user name |
| source | TEXT | process / file / browser |
| details | TEXT | short human-readable summary (the original CSV column) |
| pid, parent_pid | INTEGER | process only |
| process_name, exe_path | TEXT | process only (exe can be empty: AccessDenied) |
| file_path, old_path | TEXT | file only (old_path for moves) |
| file_size | INTEGER | file only, when the file still exists |
| browser, title, url, domain | TEXT | browser only |

Indexes on `timestamp` and `source`. The database uses WAL mode so that reads do not block the writer.

CSV export uses only the 6 original columns, oldest first: CaseID, Activity, Timestamp, Resource, Source, Details.

## 3. UI layout

- **Top bar**: title, large green **Start** and red **Stop** buttons, a status badge (RUNNING or STOPPED, with the start time), and a live event counter.
- **Left panel**: source checkboxes (process, file, browser), a "Hide system processes" toggle, a list of watched folders with remove buttons, and a field plus button to add a custom folder. A browser status line shows the visit count from the last check for each browser.
- **Main area**:
  - Stats cards: total events, process, file, and browser counts, and events in the last 5 minutes.
  - Filter bar: source dropdown, activity dropdown, text search, from/to time, and buttons for Export CSV and Clear log.
  - Event table: Timestamp, Source, Activity, Case, Details (shortened). Newest first, refreshed every 2 s, with Prev/Next paging.
- **Side panel**: opens when you click a row and shows every field of that event.
- Dark theme with high contrast, using only system fonts.

## 4. Test plan

Automated (pytest):
1. Chrome time conversion: 11644473600 s after 1601-01-01 is 1970-01-01 UTC, and converting there and back gives the same time.
2. WAL bug: build a SQLite database in WAL mode with uncommitted-to-main rows. Copying only the main file misses them; `copy_history_files` finds them.
3. Storage: insert, filter, get one event, count per source, clear.
4. CSV export: header is the 6 columns, and rows come out in time order.
5. API (Flask test client): status, events filters, single event, export, clear needs confirmation, settings validation.

Manual / live:
1. `python app.py`, then start capture.
2. Open YouTube in Chrome for 30 s, open and close Notepad, then create, rename, edit, and delete a Desktop file.
3. Stop capture. Check that the table has process, file, and browser Visited rows.
4. Export the CSV and show the first 20 rows.

## 5. Risks and limits

- Chrome writes history to disk in batches (about every 10 s), so visits show up with a short delay.
- If Chrome holds an exclusive lock, the copy fails for that cycle. The engine logs the error and retries on the next cycle.
- Only the `Default` browser profile is read. Other profiles (`Profile 1`, …) are not read.
- Process polling every 2 s misses processes that live for less than 2 s.
- `exe_path` is empty for protected/system processes (AccessDenied) unless the app runs as admin.
- File events: editors save in several steps (temp file, rename), so one "save" can create several rows. Duplicate Modified events within 1 s are merged.
- "Hide system processes" filters at capture time. Hidden processes are not stored, so turning it off only affects new events.
- Times are local time without a timezone suffix.
- Flask's built-in server is for local use only. It is bound to 127.0.0.1.
- Privacy: no keystrokes, screenshots, clipboard, cookies, passwords, form data, or network capture. The app only reads the browser History files from the copies, and never writes to browser files.

## 6. Phase 2: traces and process discovery

- `traces.py`: case notion = recording session (one Start→Stop; `session_id` column), with the original CaseID as an alternative. Activities are labelled at app level (Open/Close app, Create/Edit/Rename/Delete file, Visit domain). It skips helper processes, merges repeats, filters activities and cases, and exports XES.
- `discovery.py`: footprint; Alpha (X_L by merging valid pairs, Y_L maximal); Alpha+ (length-1 loops removed and re-added as self-loops, length-2 loops via the a◇b triangle relation); Inductive Miner (xor → seq → and → loop cuts, tau-loop and flower fall-throughs) → process tree → Petri net (silent-transition reduction); workflow-net check; token-replay fitness; layered layout.
- `/mining` page + `POST /api/mining`, `POST /api/mining/xes`.
- Tests compare against textbook answers (L1 places, IM trees, Alpha's failure on short loops).
- New columns `session_id` and `parent_name` are added automatically to old databases.
