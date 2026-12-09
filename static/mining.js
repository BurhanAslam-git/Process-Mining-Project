// mining.js - the Process Discovery page.
// It sends the chosen options to POST /api/mining and draws what comes back:
// traces, variants, footprint matrix and the three Petri nets.

const $ = (id) => document.getElementById(id);
// Start values can come from the address bar, e.g. /mining?log=L1&model=inductive
const urlParams = new URLSearchParams(location.search);
let data = null;            // last answer from the server
let model = urlParams.get("model") || "alpha";   // which tab is open
let excluded = new Set();   // activities the user unticked
let excludedCases = new Set(); // cases (recordings) the user unticked
let firstLoad = true;

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function toast(msg, isError = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = "toast" + (isError ? " error" : "");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.add("hidden"), 3500);
}

// The options the user picked in the left panel.
function options() {
  return {
    log: $("log-select").value || urlParams.get("log") || "captured",
    case_notion: $("case-notion").value || urlParams.get("case_notion") || "session",
    collapse: $("collapse").checked,
    case: $("case-select").value,
    exclude: [...excluded],
    exclude_cases: [...excludedCases],
  };
}

async function load() {
  const res = await fetch("/api/mining", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(options()),
  });
  data = await res.json();
  if (firstLoad) fillStaticSelects();
  firstLoad = false;
  render();
}

let timer;
function reload() { clearTimeout(timer); timer = setTimeout(() => load().catch((e) => toast(e.message, true)), 150); }

function fillStaticSelects() {
  $("log-select").innerHTML = `<option value="captured">Captured events (events.db)</option>` +
    Object.entries(data.samples).map(([k, v]) => `<option value="${esc(k)}">Sample: ${esc(v)}</option>`).join("");
  $("case-notion").innerHTML = ["session", "original"]
    .map((k) => `<option value="${k}">${esc(data.case_notions[k])}</option>`).join("");
  // Show the options that were actually used for the first request.
  $("log-select").value = urlParams.get("log") || "captured";
  $("case-notion").value = urlParams.get("case_notion") || "session";
  if (urlParams.get("full") === "1") $("full-names").checked = true;
}

// Show a trace as <a,b,c> using the short letters.
const letter = (a) => (data.letters[a] || "?");
const traceLetters = (t) => "&lt;" + t.map((a) => esc(letter(a))).join(",") + "&gt;";

function render() {
  // --- case selector: whole log, or one trace ---
  const sel = $("case-select");
  const keep = sel.value;
  sel.innerHTML = `<option value="">Whole log (all ${data.all_cases.length} cases)</option>` +
    data.all_cases.map((c) => `<option value="${esc(c.id)}">One trace: ${esc(c.id)} (${c.length} events)</option>`).join("");
  sel.value = data.all_cases.some((c) => c.id === keep) ? keep : "";
  $("case-notion-box").style.display = $("log-select").value === "captured" ? "" : "none";

  // --- activity checkboxes ---
  $("activity-list").innerHTML = data.activity_counts.map(([a, n]) => `
    <label title="${esc(a)}"><input type="checkbox" data-act="${esc(a)}" ${excluded.has(a) ? "" : "checked"}>
      <span class="letter">${data.letters[a] ? esc(data.letters[a]) : "–"}</span> ${esc(a)} <span class="muted">(${n})</span></label>`).join("");

  $("case-count").textContent = data.cases.length;
  const msg = $("message");
  if (!data.cases.length) {
    msg.innerHTML = $("log-select").value === "captured"
      ? "No traces yet. Go to <a href='/'>Capture</a>, press Start, do a task, press Stop. Repeat 3&ndash;4 times."
      : "All activities are unticked.";
    msg.classList.remove("hidden");
  } else {
    msg.classList.add("hidden");
  }

  // --- legend: letter = activity ---
  $("legend").innerHTML = Object.entries(data.letters)
    .sort((x, y) => x[1].length - y[1].length || x[1].localeCompare(y[1]))
    .map(([a, l]) => `<span class="chip"><b>${esc(l)}</b> = ${esc(a)}</span>`).join("");

  // --- cases and variants (untick a case to leave a bad recording out of the log) ---
  const used = new Map(data.cases.map((c) => [c.id, c]));
  const single = $("case-select").value;
  const rows = data.all_cases.filter((c) => !single || c.id === single).map((c) => {
    const u = used.get(c.id);
    const trace = u ? `<span class="mono">${traceLetters(u.trace)}</span><div class="muted small">${esc(u.trace.join(" → "))}</div>`
                    : `<span class="muted small">left out</span>`;
    return `<tr class="${u ? "" : "unused"}"><td class="nowrap"><label><input type="checkbox" data-case="${esc(c.id)}"
      ${excludedCases.has(c.id) ? "" : "checked"} ${single ? "disabled" : ""}> ${esc(c.id)}</label></td>
      <td>${trace}</td><td>${u ? u.trace.length : 0}</td></tr>`;
  });
  $("case-rows").innerHTML = rows.join("") || `<tr><td colspan="3" class="empty">No traces</td></tr>`;
  $("variant-rows").innerHTML = data.variants.map((v) =>
    `<tr><td class="mono">${traceLetters(v.trace)}</td><td>${v.count}</td></tr>`).join("");
  $("log-notation").innerHTML = data.variants.length
    ? "L = [ " + data.variants.map((v) => traceLetters(v.trace) + (v.count > 1 ? `<sup>${v.count}</sup>` : "")).join(", ") + " ]"
    : "";

  renderFootprint();
  renderModel();
}

function renderFootprint() {
  const fp = data.footprint;
  if (!fp) { $("footprint").innerHTML = ""; return; }
  const symbol = { "->": "→", "<-": "←", "||": "||", "#": "#" };
  $("footprint").innerHTML = `<table class="matrix"><tr><th></th>${fp.activities.map((a) => `<th title="${esc(a)}">${esc(letter(a))}</th>`).join("")}</tr>` +
    fp.activities.map((a, i) => `<tr><th title="${esc(a)}">${esc(letter(a))}</th>` +
      fp.matrix[i].map((r) => `<td class="rel-${r === "#" ? "choice" : r === "||" ? "par" : "causal"}">${symbol[r]}</td>`).join("") + "</tr>").join("") +
    "</table>";
}

function renderModel() {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.model === model));
  const m = data.models[model];
  if (!m) { $("model-summary").innerHTML = ""; $("net").innerHTML = ""; $("model-steps").textContent = ""; return; }
  if (m.error) {
    $("model-summary").innerHTML = `<div class="notice">${esc(m.error)}</div>`;
    $("net").innerHTML = ""; $("model-steps").textContent = "";
    return;
  }
  const f = m.fitness;
  const fitClass = f.fitting_cases === f.total_cases ? "good" : "bad";
  let html = `<span class="pill ${fitClass}">Replays ${f.fitting_cases} / ${f.total_cases} cases</span>
    <span class="pill">${m.net.places} places</span>
    <span class="pill">${m.net.transitions - m.net.silent} transitions${m.net.silent ? ` + ${m.net.silent} silent (τ)` : ""}</span>
    <span class="pill">${m.net.arcs} arcs</span>`;
  html += m.problems.length
    ? `<span class="pill bad">Not a workflow net</span>`
    : `<span class="pill good">Workflow net</span>`;
  if (m.tree) html += `<div class="tree mono">Process tree: ${esc(m.tree)}</div>`;
  if (m.problems.length) html += `<ul class="problems">${m.problems.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>`;
  const bad = data.variants.filter((v, i) => !f.per_variant[i]);
  if (bad.length) html += `<div class="small muted">Cannot replay: ${bad.map((v) => `<span class="mono">${traceLetters(v.trace)}</span>`).join(", ")}</div>`;
  $("model-summary").innerHTML = html;
  $("model-steps").textContent = m.steps.join("\n");
  drawNet(m.net);
}

// ---------------- Petri net drawing (SVG) ----------------
function drawNet(net) {
  const full = $("full-names").checked;
  const R = 14, H = 34;
  const label = (n) => (n.label === null ? "τ" : full ? n.label : (n.letter || n.label));
  const width = (n) => n.kind === "place" ? 2 * R : n.label === null ? 12 : Math.max(34, label(n).length * 7.5 + 16);

  // Space the layers so the widest box fits.
  const maxW = Math.max(34, ...net.nodes.map(width));
  const step = Math.max(110, maxW + 60);
  const nodes = {};
  net.nodes.forEach((n) => { nodes[n.id] = { ...n, x: 40 + ((n.x - 40) / 120) * step, w: width(n) }; });
  const xs = Object.values(nodes).map((n) => n.x), ys = Object.values(nodes).map((n) => n.y);
  const W = Math.max(...xs) + maxW / 2 + 40, Hh = Math.max(...ys) + 90;
  const midY = (Math.min(...ys) + Math.max(...ys)) / 2;

  // Point where a line from (x,y) towards (tx,ty) leaves the shape.
  function border(n, tx, ty) {
    const dx = tx - n.x, dy = ty - n.y, len = Math.hypot(dx, dy) || 1;
    if (n.kind === "place") return [n.x + (dx / len) * R, n.y + (dy / len) * R];
    const sx = n.w / 2 / Math.abs(dx || 1e-9), sy = H / 2 / Math.abs(dy || 1e-9);
    const s = Math.min(sx, sy);
    return [n.x + dx * s, n.y + dy * s];
  }

  let svg = `<svg viewBox="0 0 ${W} ${Hh}" width="${W}" height="${Hh}" xmlns="http://www.w3.org/2000/svg">
    <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" class="arrowhead"/></marker></defs>`;

  net.edges.forEach((e) => {
    const a = nodes[e.from], b = nodes[e.to];
    if (e.back || b.x <= a.x) {
      // loop-back arc: curve below the nodes
      const drop = 45 + Math.abs(a.x - b.x) * 0.12;
      const cy = Math.max(a.y, b.y) + drop;
      const [x1, y1] = border(a, a.x, cy), [x2, y2] = border(b, b.x, cy);
      svg += `<path d="M${x1},${y1} C${x1},${cy} ${x2},${cy} ${x2},${y2}" class="arc back" marker-end="url(#arrow)"/>`;
    } else if (b.x - a.x > step * 1.5) {
      // arc that skips a layer: bend it above or below so it does not cross other nodes
      const up = (a.y + b.y) / 2 <= midY;
      const cy = up ? Math.min(a.y, b.y) - 38 : Math.max(a.y, b.y) + 38;
      const cx = (a.x + b.x) / 2;
      const [x1, y1] = border(a, cx, cy), [x2, y2] = border(b, cx, cy);
      svg += `<path d="M${x1},${y1} Q${cx},${cy} ${x2},${y2}" class="arc" marker-end="url(#arrow)"/>`;
    } else {
      const [x1, y1] = border(a, b.x, b.y), [x2, y2] = border(b, a.x, a.y);
      svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="arc" marker-end="url(#arrow)"/>`;
    }
  });

  Object.values(nodes).forEach((n) => {
    if (n.kind === "place") {
      svg += `<g><title>${esc(n.label || "place")}</title><circle cx="${n.x}" cy="${n.y}" r="${R}" class="place${n.sink ? " sink" : ""}"/>`;
      if (n.source) svg += `<circle cx="${n.x}" cy="${n.y}" r="4.5" class="token"/>`;
      if (n.source || n.sink) svg += `<text x="${n.x}" y="${n.y + R + 14}" class="plabel">${n.source ? "start" : "end"}</text>`;
      svg += `</g>`;
    } else if (n.label === null) {
      svg += `<g><title>silent transition (tau)</title><rect x="${n.x - 6}" y="${n.y - H / 2}" width="12" height="${H}" class="silent"/></g>`;
    } else {
      svg += `<g><title>${esc(n.label)}</title><rect x="${n.x - n.w / 2}" y="${n.y - H / 2}" width="${n.w}" height="${H}" rx="4" class="trans"/>
        <text x="${n.x}" y="${n.y + 5}" class="tlabel">${esc(label(n))}</text></g>`;
    }
  });
  $("net").innerHTML = svg + "</svg>";
}

// ---------------- wire up ----------------
$("log-select").onchange = () => { excluded.clear(); excludedCases.clear(); $("case-select").value = ""; reload(); };
$("case-notion").onchange = () => { $("case-select").value = ""; reload(); };
$("collapse").onchange = reload;
$("case-select").onchange = reload;
$("activity-list").onchange = (e) => {
  const a = e.target.dataset.act;
  if (a === undefined) return;
  e.target.checked ? excluded.delete(a) : excluded.add(a);
  reload();
};
$("case-rows").onchange = (e) => {
  const c = e.target.dataset.case;
  if (c === undefined) return;
  e.target.checked ? excludedCases.delete(c) : excludedCases.add(c);
  reload();
};
$("acts-all").onclick = () => { excluded.clear(); reload(); };
$("acts-none").onclick = () => { data.activity_counts.forEach(([a]) => excluded.add(a)); reload(); };
document.querySelectorAll(".tab").forEach((t) => (t.onclick = () => { model = t.dataset.model; renderModel(); }));
$("full-names").onchange = renderModel;

$("btn-xes").onclick = async () => {
  const res = await fetch("/api/mining/xes", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(options()),
  });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await res.blob());
  a.download = "event_log.xes";
  a.click();
  URL.revokeObjectURL(a.href);
  toast("event_log.xes downloaded");
};

load().catch((e) => toast("Server not reachable: " + e.message, true));
