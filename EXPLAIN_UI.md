# UI ki Wazahat (EXPLAIN_UI)

Yeh file batati hai ke page par har cheez kya karti hai. Yeh bhi batati hai ke use karne par code mein kya hota hai.
Page ka address: `http://127.0.0.1:5000`

---

## 1. Page ke saare elements (upar se neeche, left se right)

### Top bar

**1. Start button (hara)**
- Kaam: recording shuru karta hai.
- Code: `app.js` `POST /api/start` bhejta hai. `app.py` `capture_engine.start()` chalata hai. `_start_sources()` process aur browser ke threads aur file ke liye watchdog `Observer` start karta hai. Recording chal rahi ho to yeh button band (disabled) rehta hai.

**2. Stop button (laal)**
- Kaam: recording rokta hai.
- Code: `POST /api/stop` → `capture_engine.stop()`. Yeh `_stop_event.set()` karta hai. Har thread yeh signal dekh kar ruk jata hai. `join()` threads ke khatam hone ka intezar karta hai. Browser thread rukne se pehle aakhri dafa history check karta hai.

**3. Status badge (RUNNING / STOPPED)**
- Kaam: batata hai ke recording chal rahi hai ya nahi.
- Code: `refreshStatus()` har 2 second baad `GET /api/status` mangwata hai aur `running` dekhta hai. Server band ho to badge par "SERVER OFFLINE" likha aata hai.

**4. "since ..." time**
- Kaam: batata hai ke recording kab shuru hui.
- Code: `/api/status` ka `started_at` field. Yeh `start()` ke andar `datetime.now()` se banta hai. Stop karne par yeh khali ho jata hai.

**5. Event counter ("N events")**
- Kaam: database mein kul events ki ginti.
- Code: `store.counts()` har source ke events SQL `GROUP BY source` se ginta hai. `app.py` in ka total (`sum`) bhejta hai. Yeh bhi har 2 second baad update hota hai.

### Left panel

**6. Teen source checkboxes (Process, File, Browser)**
- Kaam: har source ko alag alag on/off karte hain.
- Code: `saveSettings({sources: ...})` → `POST /api/settings` → `update_settings()`. Settings `C:\ProcessMiningDemo\settings.json` mein save hoti hain. Recording chal rahi ho to `_restart()` sources ko nayi settings ke saath dobara chalata hai.

**7. "Hide system processes"**
- Kaam: Windows ke background programs (svchost.exe, RuntimeBroker.exe, dllhost.exe…) record nahi hote.
- Code: `_log_process()` program ka naam `SYSTEM_PROCESSES` list mein dhoondta hai. Naam mil jaye to event save nahi hota. Yeh list `capture_engine.py` ke upar SETTINGS block mein hai.

**8. Watched folders list (× aur Add)**
- Kaam: jin folders ki files par nazar rakhi jati hai. Default folders: Desktop, Documents, Downloads.
- `×` dabane par: `app.js` folder ko list se nikal kar nayi list `POST /api/settings` ko bhejta hai.
- Add (ya Enter) dabane par: naya path list mein add ho kar bheja jata hai. `update_settings()` `os.path.isdir()` se check karta hai. Folder maujood na ho to error aata hai aur laal message dikhta hai.

**9. Browser Check box**
- Kaam: browser ke aakhri check ka nateeja dikhata hai, maslan "Chrome (Profile 11) at 22:42:49: 1 new visit(s)".
- Code: `_check_browser()` har 5 second baad `_browser_info` bharta hai: profile, time, nayi visits ki ginti, ya error. `/api/status` yeh data `browser_info` mein bhejta hai.

**10. Privacy note**
- Kaam: sirf text hai. Batata hai ke kya record hota hai aur kya nahi. Is ke peeche koi code nahi chalta.

### Main area

**11. Paanch stat cards**
- **Total events**: kul events.
- **Process / File / Browser**: har source ke events. Yeh `store.counts()` se aate hain.
- **Last 5 minutes**: `store.count_since()` sirf pichle 5 minute ke events ginta hai.
- Paanchon cards har 2 second baad `/api/status` se update hote hain.

**12. Filters**
- **Source dropdown**: sirf process, file ya browser events dikhata hai. Server par SQL `WHERE source = ?` lagta hai.
- **Activity dropdown**: Started, Ended, Created, Modified, Moved, Deleted, Visited. Is ki options `store.activities()` database se bharta hai.
- **Search box**: likhna rukne ke 300 ms baad search hoti hai. `storage.py` case, details, title, URL, file path aur process name mein `LIKE` se dhoondta hai.
- **From / To**: time range. Browser `2025-01-01T10:30` bhejta hai. `app.py` `T` hata kar seconds jorta hai (From mein `:00`, To mein `:59`). Phir `timestamp >= since` aur `timestamp <= until` lagta hai.
- **Reset**: saare filters khali kar deta hai.
- Koi bhi filter badalne par table pehle page par wapas chali jati hai.

**13. Export CSV**
- Kaam: saare events ki CSV file banata hai.
- Code: `GET /api/export` → `store.export_csv()`. Yeh `C:\ProcessMiningDemo\event_log.csv` likhta hai. Is mein 6 columns hote hain (CaseID, Activity, Timestamp, Resource, Source, Details) aur rows purane se naye ki tarteeb mein hoti hain. Browser yahi file download bhi karta hai. File Excel mein khuli ho to error 409 aata hai aur message dikhta hai.

**14. Clear log**
- Kaam: saare events delete karta hai.
- Code: pehle `confirm()` box poochta hai. "OK" dabane par `POST /api/clear` `{"confirm": true}` ke saath jata hai aur `DELETE FROM events` chalta hai. Confirmation ke baghair server error 400 deta hai.

**15. Table columns**
- **Timestamp**: event ka local time.
- **Source**: rangeen tag (process = jamni, file = narangi, browser = neela).
- **Activity**: kya hua.
- **Case**: kis cheez ke saath hua. Process ka case `naam_pid` hota hai, file ka case file ka naam (rename ke baad bhi wahi), browser ka case `Browser_Chrome`.
- **Details**: chhoti line jo `shortDetails()` banata hai. Browser ke liye domain aur title. File ke liye path aur size. Process ke liye pid aur exe path. Mouse upar le jane se poori details dikhti hain.
- Table har 2 second baad `GET /api/events` se update hoti hai. Sab se naya event sab se upar hota hai (`ORDER BY timestamp DESC`). Ek page par 100 rows hoti hain. "Newer / Older" buttons se page badalte hain.

**16. Side panel (row par click)**
- Kaam: us event ke saare fields dikhata hai: id, pid, parent_pid, exe_path, file_path, old_path, file_size, browser, title, url, domain waghera.
- Code: `showDetail(id)` → `GET /api/events/<id>` → `store.get(id)`. Jo field khali ho us par "—" likha aata hai. `×` ya Esc dabane se panel band hota hai.

**17. Toast (neeche chhota message)**
- "Capture started", "Settings saved" jaise messages 3.5 second ke liye dikhata hai. Error ho to laal border aata hai.

---

## 2. Class demo script (taqreeban 5 minute)

**Tayyari (class se pehle):**
- `python app.py` chalayein aur page kholein.
- **Clear log** dabayein, taa ke purane (personal) events na dikhein.
- Desktop par koi zaroori file khuli na ho.

| # | Waqt | Kya click / kya karein | Screen par kya dikhayein |
|---|------|------------------------|--------------------------|
| 1 | 0:00 | Page dikhayein | STOPPED badge, khali table, 0 counter |
| 2 | 0:30 | Left panel ki taraf ishara karein | 3 sources, Hide system processes, folders, privacy note |
| 3 | 1:00 | **Start** dabayein | Badge RUNNING ho jata hai, "since" time aata hai. Browser Check box mein "0 new visit(s)" aata hai |
| 4 | 1:15 | Chrome mein `youtube.com` kholein, 15–20 second rukein | Pehle `chrome.exe` Started rows aati hain, phir ~10–15 second baad `Visited` row. Browser card barhta hai |
| 5 | 2:00 | Notepad kholein, phir band karein | `Notepad.exe_<pid>` Started aur Ended |
| 6 | 2:30 | Desktop par `demo.txt` banayein, rename karein, kuch likh kar save karein, delete karein | Created → Moved → Modified → Deleted, sab ka Case ek hi |
| 7 | 3:15 | Kisi `Moved` row par click karein | Side panel: file_path, old_path, file_size |
| 8 | 3:40 | Source dropdown = file, phir Search mein "demo" likhein | Sirf us file ka safar. Phir **Reset** |
| 9 | 4:00 | **Stop** dabayein | Badge STOPPED |
| 10 | 4:15 | **Export CSV** dabayein, file Excel/Notepad mein kholein | 6 columns: CaseID, Activity, Timestamp, Resource, Source, Details |
| 11 | 4:45 | Khatam | "Yeh file process mining tool mein ja kar flow diagram banati hai." |

---

## 3. Apne PC par zero se chalana

PowerShell kholein aur yeh commands ek ek kar ke chalayein.

**1. Folder mein jayein**
```
cd C:\Users\toshiba\Desktop\ProcessMiningDemo
```
Kuch print nahi hota.

**2. Python check karein**
```
python --version
```
Print hota hai: `Python 3.13.2`

**3. Packages install karein**
```
python -m pip install -r requirements.txt
```
Print hota hai: `Successfully installed flask-...` ya, pehle se install hon to, `Requirement already satisfied: ...`

**4. Tests chalayein (zaroori nahi, lekin acha hai)**
```
python -m pytest -v
```
Aakhir mein print hota hai: `12 passed`

**5. App chalayein**
```
python app.py
```
Print hota hai:
```
Open http://127.0.0.1:5000 in your browser. Press Ctrl+C to quit.
 * Serving Flask app 'app'
 * Debug mode: off
```
Yeh window khuli rakhein.

**6. Browser mein kholein:** `http://127.0.0.1:5000`

**7. Start dabane ke baad** PowerShell mein aisi lines aati hain:
```
22:42:34 capture Watching folder: C:\Users\toshiba\Desktop
22:42:34 capture Capture started
22:42:39 capture [browser] Chrome (Profile 11): 0 new visit(s) | copied: History, History-journal
```
Browser wali line har 5 second baad aati hai.

**8. Band karna:** PowerShell window mein **Ctrl + C** dabayein. Recording chal rahi ho to `Capture stopped` print hota hai.

---

## 4. Teacher ke mumkin sawal

**1. Event log kya hota hai?**
Events ki list. Har event mein kam az kam teen cheezein hoti hain: Case (kis cheez ka), Activity (kya hua), Timestamp (kab hua). Process mining isi se process ka flow banati hai.

**2. Teen sources kyun?**
Computer par kaam teen jagah hota hai: programs, files aur web. Teeno mil kar poori kahani batate hain.

**3. Downloads kyun record hota hai?**
Woh Desktop aur Documents ke saath default watched folder hai, kyunke download hone wali files bhi kaam ka hissa hain. Agar na chahiye to `×` se hata dein.

**4. Kya record NAHI hota, aur kyun?**
Keystrokes, screenshots, clipboard, passwords, cookies, form data, network packets aur file ke andar ka content. Yeh privacy ke liye zaroori hai. Process mining ke liye sirf "kya, kab, kis ka" kaafi hai.

**5. Data kahan save hota hai?**
`C:\ProcessMiningDemo\events.db` (SQLite database) mein. Export ki gayi file `C:\ProcessMiningDemo\event_log.csv` hai. Kuch bhi internet par nahi jata.

**6. CSV process mining input se kaise match karti hai?**
CaseID = case, Activity = activity, Timestamp = time, Resource = user. Disco, ProM aur PM4Py inhi columns se process model banate hain.

**7. Browser history kaise parhte ho jab Chrome khula ho?**
Chrome ki `History` file (aur `-wal` / `-journal`) ki copy temp folder mein banti hai. Hum copy parhte hain. Chrome ki asal file ko kabhi nahi chhote aur nahi likhte.

**8. Visit der se kyun aati hai?**
Chrome history ko foran disk par nahi likhta, taqreeban har 10 second baad likhta hai. Hum bhi har 5 second baad check karte hain.

**9. Do threads ek saath database mein likhein to kya hoga?**
`storage.py` mein ek `Lock` hai, is liye ek waqt mein sirf ek write hota hai. "database is locked" aaye to thora ruk kar 5 dafa tak dobara koshish hoti hai.

**10. Kya doosre computer se yeh page khul sakta hai?**
Nahi. Server sirf `127.0.0.1` (localhost) par chalta hai, network par nahi.

---

## 5. Limits (seedhi zuban mein)

- 2 second se kam chalne wala program miss ho sakta hai, kyunke program list har 2 second baad check hoti hai.
- Browser visit 10–15 second der se table mein aati hai.
- Sirf Chrome aur Edge. Har browser ki sirf aakhri istemal hui profile parhi jati hai.
- Ek dafa save karne par kabhi 2–3 Modified events bante hain. 1 second ke andar wale doubles mila diye jate hain.
- Chrome ek saath kai `chrome.exe` chalata hai, is liye process rows zyada lagti hain.
- Kuch system programs ka exe path khali aata hai (Windows ijazat nahi deta).
- "Hide system processes" on ho to woh events save hi nahi hote. Baad mein off karne se purane wapas nahi aate.
- Time local hai, timezone ke baghair.
- Watched folders mein aap ki asli files ke naam bhi record hote hain. Demo se pehle **Clear log** karein.
