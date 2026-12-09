# Demo Script: Process Mining Demo (class ke liye)

---

## Hissa 1: Main ne kya banaya (simple lafzon mein)

> "Sir, main ne ek local web app banayi hai jo meri computer activity record karti hai.
> Phir us record se **event log** banti hai, log se **traces** bante hain, aur traces par
> main ne class wale teen algorithms chalaye hain: **Alpha, Alpha+ aur Inductive Miner**.
> Har algorithm ek **Petri net** banata hai. Sab kuch mere apne PC par chalta hai.
> Internet par kuch nahi jata."

Teen qadam:

| Qadam | Kya hota hai | App mein kahan |
|------|--------------|----------------|
| 1. Event log | Har kaam record hota hai | Capture page |
| 2. Traces | Har case ke events time ki tarteeb mein | Discovery page: Traces table |
| 3. Discovery | Algorithm traces se model banata hai | Discovery page: Alpha / Alpha+ / IM tabs |

---

## Hissa 2: Concepts, hamari misaal ke saath

**Hamari misaal (task):** Notepad kholna → file banana → (rename) → edit → delete → Notepad band.
Yeh kaam 3 dafa record kiya. Teesri dafa rename nahi kiya.

### Event
Ek kaam ka ek record. Is mein teen zaroori cheezein hoti hain:
- **Case**: kis cheez ka hissa hai (kaun si recording)
- **Activity**: kya hua (maslan "Create file")
- **Timestamp**: kab hua

> "Event ek line hai: kis case mein, kya hua, kab hua."

### Case
Ek dafa poora kaam. Hamari app mein **ek Start se Stop tak = ek case**.
> "Main ne 3 dafa Start-Stop kiya, to 3 cases hain."

### Trace
Ek case ki activities, **time ki tarteeb mein**.
Letters: a = Open Notepad, b = Create file, c = Edit file, d = Rename file, e = Delete file, f = Close Notepad.
- Case 1: `<a, b, c, d, c, e, f>`
- Case 2: `<a, b, c, d, c, e, f>`
- Case 3: `<a, b, c, e, f>` (is mein rename nahi)

> "Trace ek case ki kahani hai, shuru se aakhir tak."

### Event log
Saari traces ka majmua. Jo traces bilkul ek jaisi hon, unhein **variant** kehte hain aur upar power likhte hain:

`L = [ <a,b,c,d,c,e,f>², <a,b,c,e,f> ]`

> "Mere log mein 3 cases hain lekin 2 variants. Pehla variant 2 dafa aaya."

### Directly follows (>) aur Footprint matrix
- `a > b`: kisi trace mein b, a ke **foran baad** aaya.
- **a → b** (causal): a > b hai, lekin b > a kabhi nahi.
- **a || b** (parallel): dono taraf se aaye.
- **a # b** (choice): kabhi ek doosre ke foran baad nahi aaye.

Hamari misaal mein: a → b (pehle Notepad, phir file). Lekin `c, d, c` (Edit, Rename, Edit) ki wajah se c > d bhi hai aur d > c bhi, is liye **c || d**.
> "Footprint matrix algorithm ka nazariya hai. Alpha sirf isi matrix ko dekhta hai."

### Petri net
- **Place** (gol circle): ek halat (state), yaani ab kis cheez ka intezar hai.
- **Transition** (chokor dabba): ek activity.
- **Arc** (teer): kaun kis se juda hai.
- **Token** (kaala dot): abhi process kahan hai. Start place mein ek token hota hai.
- Transition tab **fire** hoti hai jab us ke har input place mein token ho. Fire hone par token aage chala jata hai.
- **Workflow net**: ek start place, ek end place, aur har cheez start se end ke raaste par.
- **τ (tau)**: kaala patla dabba, silent step. Is ki koi activity nahi, sirf raasta jorta hai.

### Fitness ("Replays X / Y cases")
Har trace ko model par token ke saath chala kar dekhte hain. Agar token start se end tak pahunch jaye, to trace **fit** hai.
> "Fitness batati hai ke model mere asal data ko kitna samjha."

---

## Hissa 3: Teeno algorithms simple lafzon mein

### Alpha algorithm
> "Alpha sirf yeh dekhta hai ke kaun si activity kis ke **foran baad** aati hai."

Steps:
1. **T_L**: saari activities.
2. **T_I**: jo activities trace ke shuru mein aati hain. **T_O**: jo aakhir mein aati hain.
3. **X_L**: aise jore (A, B) dhoondo jahan A ki har activity → B ki har activity, aur A ke andar sab #, B ke andar sab #.
4. **Y_L**: sirf sab se bare jore rakho. **Har jora ek place** banta hai.
5. Start place, end place aur arcs jor do.

Kamzoriyan:
- **Short loops nahi samajhta.** `b, b` (length-1 loop) ya `c, d, c` (length-2 loop) par ghalat model deta hai.
- Har activity model mein sirf ek dafa hoti hai.

Hamari misaal par: `c, d, c` ki wajah se Alpha samjha ke c || d. Is liye **Rename file ka koi place nahi bana**, woh akela reh gaya, aur sirf **1 / 3 cases replay** hue.

### Alpha+ (Alpha Plus)
> "Alpha+ Alpha ka behtar version hai jo **chhote loops** pakarta hai."

Do fixes:
1. **Length-1 loop** (`b, b`): pehle aisi activity log se nikal deta hai, Alpha chalata hai, phir use **self-loop** bana kar wapas laga deta hai.
2. **Length-2 loop** (`a, b, a` **aur** `b, a, b`): agar dono patterns hon, to a aur b ko parallel nahi, loop samajhta hai.

Hamari misaal par: log mein `c, d, c` to hai, lekin `d, c, d` nahi. Alpha+ ko **dono** chahiye, is liye yeh bhi fail hua.
> "Yeh algorithm ki ghalti nahi, us ki shart (assumption) hai. Asal data hamesha textbook jaisa nahi hota."

### Inductive Miner (IM)
> "Inductive Miner log ko **tukron mein kaat'ta** hai, aur har tukre par phir se yahi karta hai."

Har qadam par woh ek **cut** dhoondta hai, is tarteeb mein:
1. **X (choice)**: kya activities alag alag groups mein hain jo kabhi saath nahi aate?
2. **→ (sequence)**: kya ek group hamesha doosre se pehle aata hai?
3. **+ (parallel)**: kya do groups kisi bhi tarteeb mein aa sakte hain?
4. **\* (loop)**: kya koi hissa wapas shuru ki taraf jata hai?

Nateeja ek **process tree** hai, jo phir Petri net mein badalta hai.

Hamari misaal par: `->( a, b, *( c, d ), e, f )`, yaani Open Notepad, phir Create file, phir **Edit aur Rename ka loop**, phir Delete, phir Close. Yeh **3 / 3 replay** karta hai aur sahi workflow net hai.

> "IM ki guarantee hai ke model hamesha sound hoga aur log ki har trace fit hogi.
> Is liye asal, noisy data par IM sab se acha chala."

### Ek line mein farq

| Algorithm | Kya dekhta hai | Loops | Hamari misaal |
|-----------|----------------|-------|---------------|
| Alpha | Sirf "foran baad" wala rishta | Nahi | 1/3 fit, Rename akela |
| Alpha+ | Alpha + chhote loops ke patterns | Haan, agar dono patterns hon | 1/3 fit |
| Inductive Miner | Log ko cuts se baant'ta hai | Haan | 3/3 fit, sahi model |

---

## Hissa 4: Demo script (taqreeban 7–8 minute)

### Tayyari (class se pehle)
1. PowerShell mein:
   ```
   cd C:\Users\toshiba\Desktop\ProcessMiningDemo
   python app.py
   ```
2. Chrome mein `http://127.0.0.1:5000` kholein.
3. **Clear log** dabayein.
4. Behtar yeh hai ke 3 recordings class se pehle hi kar lein (neeche Step 3 wala kaam), aur class mein sirf ek recording live karein.

### Step 1: Taaruf (1 minute) · Capture page
**Dikhayein:** Capture page.
**Bolein:** Hissa 1 wala paragraph. Phir:
> "Left side par teen sources hain: programs, files aur browser. Main keystrokes, passwords
> ya screenshots record nahi karta. Sirf yeh ke kaun sa kaam kab hua."

### Step 2: Live recording (2 minute)
**Karein:**
1. **Start** dabayein.
2. Notepad kholein.
3. Desktop par file banayein (right click → New → Text Document).
4. File rename karein.
5. File kholein, kuch likh kar save karein.
6. File delete karein. Notepad band karein.
7. 3 second ruk kar **Stop** dabayein.

**Bolein:**
> "Yeh ek **case** hai. Table mein har line ek **event** hai: case, activity aur time."

Kisi row par click kar ke side panel dikhayein:
> "Har event ki poori detail bhi save hoti hai."

### Step 3: Traces aur log (1.5 minute) · Discovery page
**Karein:** **Process Discovery →** dabayein.
**Dikhayein:** Traces table, letters ki legend, Variants, `L = [ ... ]`.
**Bolein:**
> "Har recording ek **trace** ban gayi, yaani activities time ki tarteeb mein.
> Letters a, b, c class wali notation hai. Saari traces mil kar **event log** banti hain.
> Yeh mera log hai: L = ..."

Agar koi noise activity ho (maslan "Open Chrome"), use left side se untick karein:
> "Asal data mein noise hota hai. Process mining mein pehle filtering karte hain."

### Step 4: Footprint matrix (1 minute)
**Dikhayein:** Footprint matrix.
**Bolein:**
> "Yahan har do activities ka rishta hai: → causal, || parallel, # choice.
> Dekhein, Edit aur Rename || hain, kyunke maine Edit, Rename, Edit kiya."

### Step 5: Alpha (1 minute)
**Karein:** **Alpha** tab.
**Dikhayein:** Petri net, laal "Replays 1/3", neeche T_L, T_I, T_O, Y_L.
**Bolein:**
> "Alpha ne har Y_L jore ka ek place banaya. Lekin Rename file kisi place se nahi juda,
> kyunke Alpha ko lagta hai ke Edit aur Rename parallel hain. Alpha short loops nahi samajhta.
> Is liye sirf 1 case replay hua."

### Step 6: Alpha+ (45 second)
**Karein:** **Alpha+** tab.
**Bolein:**
> "Alpha+ length-1 aur length-2 loops pakar sakta hai. Lekin length-2 loop ke liye use
> Edit-Rename-Edit **aur** Rename-Edit-Rename dono chahiye. Mere log mein sirf pehla hai,
> is liye nateeja wahi raha."

### Step 7: Inductive Miner (1 minute)
**Karein:** **Inductive Miner** tab. "Full names on transitions" tick karein.
**Dikhayein:** Process tree line, hara "Replays 3/3", hara "Workflow net", neeche cuts.
**Bolein:**
> "Inductive Miner ne pehle sequence cut lagaya, phir Edit aur Rename mein loop cut pakra.
> Process tree yeh hai: ->( Open Notepad, Create file, *( Edit, Rename ), Delete, Close ).
> Kaale dabbe τ hain, silent steps. Saare cases fit hain. Yeh sab se sahi model hai."

### Step 8: Ek trace vs. poora log (30 second)
**Karein:** "3. One trace or the whole log" mein ek trace chunein.
**Bolein:**
> "Ek trace se sirf ek seedhi line banti hai. Choice, parallel aur loop dekhne ke liye
> kai traces chahiye. Isi liye process mining poore log par kaam karti hai."
Phir wapas "Whole log" chunein.

### Step 9: Textbook se tasdeeq (1 minute)
**Karein:** "1. Event log" mein **Sample: Textbook L1** chunein.
**Bolein:**
> "Yeh kitaab ka L1 log hai. Alpha ne bilkul wahi 4 places banaye jo kitaab mein hain.
> Inductive Miner ka tree ->( a, X( +( b, c ), e ), d ) hai, yeh bhi kitaab wala hai.
> Yani mere algorithms sahi chal rahe hain."

Waqt ho to **Length-1 loop** sample chunein:
> "Yahan Alpha mein b akela reh gaya. Alpha+ ne b ko self-loop bana diya. Yeh Alpha+ ka fix hai."

### Step 10: Khatma (30 second)
**Karein:** **Export XES** dabayein.
**Bolein:**
> "Yeh log XES format mein bhi nikal sakta hai, jo ProM, Disco aur PM4Py mein khulta hai.
> Khulasa: main ne apni activity ko event log banaya, case notion se traces banaye, aur
> teen algorithms ka farq asal data par dikhaya. Asal data par Inductive Miner sab se
> mazboot nikla."

---

## Hissa 5: Agar sir sawal karein

1. **Case notion kyun session hai?**
   "Agar har program ko case banata to har trace sirf <Open, Close> hoti. Session poora kaam hai."
2. **Create file do dafa kyun aaya?**
   "Windows aur Notepad save karte waqt kabhi temporary file banate aur delete karte hain. Yeh asal data ka noise hai."
3. **Alpha fit kyun nahi hua?**
   "Edit, Rename, Edit ki wajah se Alpha ne inhein parallel samjha. Alpha loops nahi samajhta."
4. **IM hamesha fit kyun hota hai?**
   "Woh log ko cuts se baant'ta hai. Cut na mile to flower model bana deta hai, jo sab kuch allow karta hai. Lekin flower bohat general hota hai."
5. **τ kya hai?**
   "Silent transition. Parallel aur loop ko Petri net mein jorne ke liye zaroori hai. Is ki koi activity nahi."
6. **Algorithms library se hain?**
   "Nahi, maine `discovery.py` mein khud likhe hain, aur kitaab ke L1 log se test kiye hain."
7. **Privacy?**
   "Sirf program ka naam, file ka naam aur website ka address. Keystrokes, passwords, screenshots kuch nahi. Sab mere PC par rehta hai."
