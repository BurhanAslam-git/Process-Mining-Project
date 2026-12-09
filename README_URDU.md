# Process Mining Demo – Local Web App

Yeh app aap ke computer par hone wali activity ko **events** ki shakal mein record karti hai:
kaun sa program chala ya band hua, kaun si file bani, badli ya delete hui, aur browser mein kaun si
website khuli. Phir yeh events ek CSV file mein export ho jate hain, jise process mining tools
(jaise Disco, ProM, PM4Py) mein khola ja sakta hai.

Sab kuch sirf aap ke apne computer par chalta hai: `http://127.0.0.1:5000`.

---

## 1. Har file kya karti hai

| File | Kaam |
|------|------|
| `app.py` | Web server (Flask). Page dikhata hai aur API deta hai. Sirf 127.0.0.1 par sunta hai. |
| `capture_engine.py` | Asal recording. Teen sources: process, file, browser. Upar **SETTINGS** block hai (folders, system process list, timing). `start()` aur `stop()` functions. |
| `browser_history.py` | Chrome/Edge ki History file ki copy bana kar nayi visits parhta hai. Chrome time ko normal time mein badalta hai. |
| `storage.py` | SQLite database (`events.db`) mein events save karta hai, filter karta hai, CSV export aur clear karta hai. |
| `traces.py` | Events se **traces** banata hai: case notion (session), activity ke naam (Open Notepad, Edit file...), filters, XES export, textbook sample logs. |
| `discovery.py` | **Alpha, Alpha+, Inductive Miner**, Petri net, footprint, fitness (token replay). |
| `static/mining.html`, `static/mining.js` | Process Discovery page (`/mining`): traces, footprint, Petri nets. |
| `DISCOVERY_GUIDE.md` | Discovery page aur algorithms ki wazahat, demo script, sawal jawab. |
| `static/index.html` | Page ka dhancha (layout). |
| `static/style.css` | Dark mode design. |
| `static/app.js` | Page ka dimagh: har 2 second baad server se naya data leta hai, buttons chalata hai. |
| `capture_all.py` | Purana console script (bina web page ke). Browser wala bug is mein bhi theek kar diya gaya hai. |
| `tests/` | Automatic tests (pytest). |
| `requirements.txt` | Zaroori Python packages ki list. |
| `PLAN.md` | Design plan (English). |

Data yahan save hota hai: `C:\ProcessMiningDemo\`
- `events.db` – saare events (database)
- `settings.json` – UI se badli gayi settings
- `event_log.csv` – Export CSV ka nateeja

---

## 2. Zaroori cheezein aur installation

Zaroorat: Windows 10/11, Python 3.13, Chrome ya Edge (browser events ke liye).

Har step ek command hai. PowerShell kholein:

1. Project folder mein jayein:
   ```
   cd C:\Users\toshiba\Desktop\ProcessMiningDemo
   ```
2. Packages install karein:
   ```
   python -m pip install -r requirements.txt
   ```
3. Check karein ke sab theek hai (tests chalayein):
   ```
   python -m pytest -v
   ```

---

## 3. App chalana aur page kholna

1. App start karein:
   ```
   python app.py
   ```
2. Browser mein yeh address kholein: **http://127.0.0.1:5000**
3. App band karne ke liye PowerShell window mein **Ctrl + C** dabayein. Capture khud ba khud ruk jata hai.

---

## 4. App istemal karne ka tareeqa

1. **Sources chunein** (left panel): Process, File, Browser. Jo nahi chahiye uska tick hata dein.
2. **Hide system processes**: On rakhein, taa ke `svchost.exe` jaise Windows ke background programs table ko na bharein.
3. **Folder add karein**: neeche wale box mein poora path likhein (maslan `D:\Projects`) aur **Add** dabayein. `×` se folder hata sakte hain.
4. **Start** (hara button) dabayein. Badge **RUNNING** ho jayega.
5. Computer istemal karein: program kholein, file banayein, website kholein.
6. Table har 2 second mein update hoti hai. Sab se naya event sab se upar hota hai.
7. **Filters**: source, activity, text search, aur From/To time se events chhantein. **Reset** sab filters saaf kar deta hai.
8. Kisi **row par click** karein: right side par panel khulega jis mein us event ki har detail hai (pid, exe path, file size, URL, domain waghera).
9. **Stop** (laal button) dabayein.
10. **Export CSV** dabayein: file `C:\ProcessMiningDemo\event_log.csv` mein save hogi aur download bhi hogi. Columns: `CaseID, Activity, Timestamp, Resource, Source, Details`.
11. **Clear log**: saare events delete karta hai. Pehle confirmation poochta hai.
12. **Process Discovery →**: traces aur Alpha / Alpha+ / Inductive Miner ke Petri nets. Tafseel: `DISCOVERY_GUIDE.md`.

"Browser check" box batata hai ke aakhri check par kitni nayi visits mili aur kaun si Chrome profile parhi gayi.

---

## 5. Class ke liye 5 minute demo script

| Waqt | Kya karein | Kya dikhayein | Kya bolein |
|------|------------|---------------|------------|
| 0:00 | `python app.py` chalayein, `127.0.0.1:5000` kholein | Khali table, STOPPED badge | "Yeh ek local app hai jo meri computer activity ko event log banati hai. Internet par kuch nahi jata." |
| 0:45 | Left panel dikhayein | Sources, folders, hide system | "Main khud chunta hoon kya record ho. Keystrokes, screenshots, passwords kuch record nahi hota." |
| 1:15 | **Start** dabayein | RUNNING badge | "Ab teen sources chal rahe hain: process, file aur browser." |
| 1:30 | Chrome mein YouTube kholein | ~10–15 sec baad `Visited` row | "Chrome apni history thori der baad save karta hai, is liye visit kuch second baad aati hai." |
| 2:15 | Notepad kholein aur band karein | `Started` / `Ended` rows | "Har program ka ek case hai: naam + pid. Start aur End do activities hain." |
| 2:45 | Desktop par file banayein, rename, edit, delete | Created, Moved, Modified, Deleted | "Rename ke baad bhi Case ID wahi rehta hai, is liye poora safar ek case mein nazar aata hai." |
| 3:30 | Ek row par click karein | Side panel | "Har event ki poori detail: path, size, pid, URL, domain." |
| 3:50 | Filter: source = file | Sirf file events | "Filters se hum ek process ko alag kar sakte hain." |
| 4:15 | **Stop**, phir **Export CSV** | CSV file | "Yeh CaseID, Activity, Timestamp wala format hai, jo har process mining tool samajhta hai." |
| 4:45 | Sawal jawab | | "Is log se process model (flow diagram) banaya ja sakta hai." |

---

## 6. Masail ka hal (Troubleshooting)

**Browser history khali hai / Visited events nahi aa rahe**
- Chrome visits ko ~10 second baad save karta hai. Thora intezar karein.
- App sirf woh visits laati hai jo **Start dabane ke baad** hui hon.
- App woh Chrome profile parhti hai jo aap ne **aakhri dafa** istemal ki thi ("Browser check" box mein naam dikhta hai, maslan `Profile 11`). Ghalat profile ho to `capture_engine.py` ke SETTINGS mein `BROWSER_PROFILES = {"Chrome": "Profile 11", ...}` likhein.
- Pehle masla yeh tha ke script sirf `Default` profile aur sirf `History` file copy karti thi. Ab `History-wal` aur `History-journal` bhi copy hoti hain.

**Chrome locked / "PermissionError" ya "database is locked"**
- App browser ki file ki copy banati hai, asal file nahi kholti. Agar copy bhi fail ho to app agli baar (5 sec baad) dobara koshish karti hai. "Browser check" mein error dikhega.
- Phir bhi masla rahe to Chrome band karke dobara kholein.

**Port 5000 pehle se istemal mein hai**
- Error: `Address already in use`. Kahin purani `python app.py` chal rahi hogi; usay Ctrl + C se band karein.
- Ya dekhein kaun use kar raha hai: `netstat -ano | findstr :5000`
- Ya `app.py` mein `PORT = 5000` ko `5050` kar dein aur `http://127.0.0.1:5050` kholein.

**Permission errors**
- Kuch system programs ka exe path khali aata hai (Windows ijazat nahi deta). Yeh normal hai.
- Export par error "open in another program": `event_log.csv` Excel mein khuli hai. Excel band karein aur dobara Export karein.
- Folder add nahi ho raha: path ghalat hai ya folder maujood nahi.

---

## 7. Privacy aur limits (saaf saaf)

**App kya record karti hai:**
- Programs ka start/end: naam, pid, parent pid, exe path.
- Sirf chune hue folders mein files ka banna, badalna, rename aur delete: path, purana path, size. **File ke andar ka content nahi parha jata.**
- Chrome/Edge ki history se: URL, page title, domain, time. Sirf aap ki apni Windows profile, sirf aakhri istemal hui browser profile.

**App kya KABHI nahi karti:**
- Keystroke logging, screenshots, clipboard, passwords, cookies, form data, network packet capture.
- Browser files mein kuch likhna. Hum sirf copy parhte hain (temp folder mein).
- Chhup kar chalna. Sab kuch page par nazar aata hai, aur Stop ya Ctrl + C se sab ruk jata hai.
- Network par khulna. Server sirf `127.0.0.1` par hai.

**Limits:**
- 2 second se kam chalne wale programs miss ho sakte hain (har 2 sec baad check hota hai).
- Browser visit ~10 sec der se aati hai.
- Ek file save karne par kabhi 2–3 events bante hain (editor aise hi save karte hain).
- "Hide system processes" on ho to woh events save hi nahi hote. Baad mein off karne se purane wapas nahi aate.
- Sirf Chrome aur Edge. Firefox support nahi hai.
- Time local time hai (timezone ke baghair).
