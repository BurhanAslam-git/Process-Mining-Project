# Process Discovery Guide (Alpha, Alpha+, Inductive Miner)

Yeh guide naye page **http://127.0.0.1:5000/mining** ke baare mein hai.
Yahan captured events se **traces** bante hain, aur un se **Petri net** banta hai.

---

## 1. Sir ki baat ka matlab

Process mining ke 3 qadam hain:

| Qadam | Class ka lafz | Hamari app mein |
|------|---------------|-----------------|
| 1 | **Event log** | Capture page: process, file, browser events (`events.db`) |
| 2 | **Traces** | Har case ke events, time ke hisaab se line mein: `<a,b,c,d>` |
| 3 | **Discovery** | Alpha, Alpha+, Inductive Miner → **Petri net** |

Pehle sirf qadam 1 tha. Ab qadam 2 aur 3 bhi hain.

---

## 2. Concepts, hamari app ki zuban mein

**Case notion (case kya hai?)**
- **Session** (default): ek dafa **Start** se **Stop** tak = ek case = ek trace.
- **Original CaseID**: ek process ya ek file = ek case.
- Same kaam 3–4 dafa record karein, to 3–4 traces wala **log** ban jata hai.

**Activity ka naam**
- `Started notepad.exe` → **Open Notepad**, `Ended` → **Close Notepad**
- File `Created / Modified / Moved / Deleted` → **Create file / Edit file / Rename file / Delete file**
- Browser visit → **Visit youtube.com**
- Ek app ke andar ke helper processes (maslan Chrome ke 20 `chrome.exe`) activity nahi bante.
- Windows 11 Notepad pehle ek "launcher" chalata hai jo foran band ho jata hai. App isay bhi theek handle karti hai: **Open** tab jab app ka pehla process shuru ho, **Close** tab jab aakhri process band ho.

**Trace aur variant**
- **Trace**: ek case ki activities, time ki tarteeb mein. Maslan `<a,b,c,e,f>`.
- **Variant**: ek jaisi traces ka group. `<a,b,c,d,c,e,f>^2` ka matlab hai ke 2 cases ki trace bilkul yahi thi.
- **Log notation**: `L = [<a,b,c,d,c,e,f>^2, <a,b,c,e,f>]`, bilkul slides ki tarah.

**Footprint matrix**
- `a > b`: kisi trace mein b, a ke **foran baad** aaya.
- `a → b` (causal): a > b hai lekin b > a nahi.
- `a || b` (parallel): dono taraf se >.
- `a # b` (choice): kabhi ek doosre ke foran baad nahi aaye.

**Alpha algorithm**
- T_L = saari activities, T_I = pehli activities, T_O = aakhri activities.
- X_L = saare pairs (A,B) jahan har a ∈ A → har b ∈ B, aur A ke andar sab #, B ke andar sab #.
- Y_L = sirf sab se bare (maximal) pairs. Har pair ek **place** banta hai.
- Phir start place, end place aur arcs jor diye jate hain.

**Alpha+**
- **Length-1 loop** (`b b`, yaani b > b): pehle log se nikalte hain, aakhir mein self-loop bana kar wapas lagate hain.
- **Length-2 loop** (`a b a` aur `b a b`): a ◇ b. Is surat mein a aur b ko || nahi, balke → maana jata hai.
- Note: Alpha+ ko **dono** patterns chahiye: `a b a` **aur** `b a b`.

**Inductive Miner (IM)**
- DFG (directly-follows graph) mein **cut** dhoondta hai, is tarteeb mein:
  1. **X** (choice): graph alag alag hisson mein toota hua ho.
  2. **→** (sequence): ek hissa doosre tak pahunchta hai, lekin wapas nahi aata.
  3. **+** (parallel): har activity doosre hisse ki har activity ke saath dono taraf.
  4. **\*** (loop): body (start + end activities) aur redo hissa.
- Cut milne par log ko hisson mein baant kar har hisse par dobara yahi karta hai.
- Nateeja ek **process tree** hai, maslan `->( a, X( +( b, c ), e ), d )`. Isay Petri net mein badla jata hai.
- **τ (tau)**: silent transition (kaala patla dabba). Is ki koi activity nahi hoti, yeh sirf raasta jorti hai.
- IM ki guarantee: model **hamesha** sound workflow net hota hai aur log ki har trace replay karta hai.

**Fitness ("Replays X / Y cases")**
- Har trace ko Petri net par token game se chala kar dekhte hain. Start place ke token se end place tak pahunchna zaroori hai.
- "Not a workflow net" ka matlab: koi transition ya place start → end raaste par nahi hai, maslan koi transition jis ka input place hi nahi.

---

## 3. Page ka istemal

1. Capture page par **Process Discovery →** dabayein (ya `http://127.0.0.1:5000/mining` kholein).
2. **1. Event log**: "Captured events", ya koi textbook sample (L1, length-1 loop, length-2 loop, choice + parallel).
3. **2. Case notion**: Session ya Original CaseID. "Merge repeated activities" `Edit file, Edit file` ko ek bana deta hai.
4. **3. One trace or the whole log**: "Whole log" = saari traces. "One trace: S-..." = sirf ek trace par algorithms.
5. **4. Activities**: noise ka tick hata dein (maslan Open Chrome, Visit google.com).
6. Traces table mein **Use** ka tick hata kar koi kharab recording log se nikal dein.
7. Neeche **Alpha / Alpha+ / Inductive Miner** tabs: Petri net, fitness, workflow-net check, aur algorithm ke steps.
8. "Full names on transitions" tick karein to letters ki jagah poore naam aate hain.
9. **Export XES**: wahi log `.xes` file mein, jo ProM, Disco aur PM4Py mein khulti hai.

---

## 4. Hamara asal nateeja (3 sessions, 3 Dec 2026)

Har session mein: Notepad kholo → file banao → (rename + edit) → delete → Notepad band.
Teesre session mein rename nahi kiya.

```
a = Open Notepad, b = Create file, c = Edit file, d = Rename file, e = Delete file, f = Close Notepad
L = [ <a,b,c,d,c,e,f>^2, <a,b,c,e,f> ]
```

| Algorithm | Nateeja | Kyun |
|-----------|---------|------|
| Alpha | 1/3 cases replay. `d` (Rename) disconnected | `c d c` ki wajah se c > d aur d > c, to Alpha samajhta hai c ‖ d |
| Alpha+ | Wahi | Log mein sirf `c d c` hai, `d c d` nahi. Is liye c ◇ d nahi banta |
| Inductive Miner | 3/3 replay, workflow net | Tree: `->( a, b, *( c, d ), e, f )`. Rename ko loop ka redo hissa samjha |

Class mein yahi baat sab se ahem hai: **har algorithm ki apni assumption hai**, aur asal data par
farq saaf nazar aata hai.

---

## 5. Class demo script (taqreeban 7 minute)

**Tayyari:** `python app.py` chalayein. Capture page par **Clear log** dabayein.

| # | Kya karein | Kya dikhayein / kya bolein |
|---|------------|---------------------------|
| 1 | Capture page: **Start** → Notepad kholo → Desktop par file banao → rename karo → kuch likh kar save karo → delete karo → Notepad band karo → **Stop** | "Yeh ek case hai, yaani ek trace." |
| 2 | Same kaam 2 dafa aur karein. Ek dafa rename chhor dein | "Ab mere log mein 3 traces hain." |
| 3 | **Process Discovery →** kholein | Traces table aur variants: `L = [...]` |
| 4 | Activities mein noise untick karein (agar ho) | "Yeh filtering hai. Asal data mein noise hota hai." |
| 5 | Footprint matrix dikhayein | "→ causal, ‖ parallel, # choice." |
| 6 | **Alpha** tab | Y_L ke places, phir "Not a workflow net". "Alpha loop ko nahi samajh saka." |
| 7 | **Alpha+** tab | "Alpha+ ko a b a aur b a b dono chahiye. Hamare paas sirf ek hai." |
| 8 | **Inductive Miner** tab | Process tree aur cuts ke steps. "IM ne loop pakar liya. 3/3 replay." |
| 9 | "One trace" chunein | "Ek trace se sirf ek seedha sequence banta hai. Pattern ke liye bohat si traces chahiye." |
| 10 | Log: **Sample L1** | Textbook wala jawab: Alpha ke 4 places, IM `->( a, X( +( b, c ), e ), d )` |
| 11 | **Export XES** | "Yeh file ProM ya PM4Py mein bhi khulti hai." |

---

## 6. Teacher ke mumkin sawal (discovery)

1. **Case notion kyun session hai?** Ek Start → Stop ek poora kaam hai. Process ID case banayein to har trace sirf `<Open, Close>` hoti hai, jis se koi process nahi nikalta.
2. **Ek trace se kya milta hai?** Sirf ek seedha sequence. Choice, parallel aur loop dekhne ke liye kai traces chahiye.
3. **Alpha yahan kyun fail hua?** `Edit, Rename, Edit` se Alpha ko Edit ‖ Rename lagta hai. Is wajah se Rename ka koi place nahi banta.
4. **Alpha+ ne kyun theek nahi kiya?** Length-2 loop ke liye `a b a` aur `b a b` dono chahiye. Log mein sirf ek pattern tha.
5. **Inductive Miner hamesha theek kyun hota hai?** Woh har qadam par log ko cut se baant'ta hai, aur cut na mile to "flower" model bana deta hai. Is liye model hamesha sound hota hai aur saari traces fit hoti hain. Lekin flower model bohat general (kam precise) ho sakta hai.
6. **τ kya hai?** Silent transition. Process tree ke parallel (+) aur loop (\*) ko Petri net mein jorne ke liye zaroori hai.
7. **Fitness kaise nikali?** Token replay: har trace Petri net par chala kar dekhte hain ke start se end tak pahunchti hai ya nahi.
8. **Yeh algorithms library se hain?** Nahi, `discovery.py` mein khud likhe hain. Tests textbook ke jawab (L1) se check karte hain.
9. **XES kya hai?** Event logs ka standard format (IEEE). ProM, Disco aur PM4Py isay parhte hain.
10. **Noise kya hai?** Woh events jo hamare kaam ka hissa nahi (background programs). Activity filter se nikalte hain.

---

## 7. Limits

- Alpha aur Alpha+ sirf 20 activities tak chalaye jate hain (ziada par bohat slow ho jate hain). Activities untick karein.
- Purane events (pehle version ke) mein session id nahi. Woh 30 minute ke waqfe se cases mein baante jate hain, aur un mein Chrome ka noise hota hai.
- File save karne par Windows kabhi ziada "Edit file" bhejta hai. "Merge repeated activities" isay kam karta hai.
- Inductive Miner basic version (IM) hai, noise wala IMf nahi.
- Petri net ki drawing simple hai. Bare models mein lines ek doosre ke upar aa sakti hain.
