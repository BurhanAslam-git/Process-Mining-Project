// app.js - the page logic. Asks the server for data every 2 seconds.

const PAGE_SIZE = 100;
let offset = 0;          // paging: 0 = newest events
let selectedId = null;   // the row whose details are open
let settings = null;

const $ = (id) => document.getElementById(id);

// Small helper: call the API and return JSON (or throw a readable error).
async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function toast(msg, isError = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = "toast" + (isError ? " error" : "");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.add("hidden"), 3500);
}

// Safe text for innerHTML (event data comes from files/pages, never trust it).
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ---------------- status + stats ----------------
async function refreshStatus() {
  const s = await api("/api/status");
  const badge = $("status-badge");
  badge.textContent = s.running ? "RUNNING" : "STOPPED";
  badge.className = "badge " + (s.running ? "running" : "stopped");
  $("started-at").textContent = s.running ? "since " + s.started_at : "";
  $("btn-start").disabled = s.running;
  $("btn-stop").disabled = !s.running;

  $("live-count").textContent = s.total;
  $("stat-total").textContent = s.total;
  $("stat-process").textContent = s.counts.process || 0;
  $("stat-file").textContent = s.counts.file || 0;
  $("stat-browser").textContent = s.counts.browser || 0;
  $("stat-5min").textContent = s.last_5_min;

  // Keep the activity dropdown in sync with what is in the database.
  const sel = $("f-activity");
  const current = sel.value;
  const wanted = ["", ...s.activities];
  const have = [...sel.options].map((o) => o.value);
  if (wanted.join("|") !== have.join("|")) {
    sel.innerHTML = wanted
      .map((a) => `<option value="${esc(a)}">${a ? esc(a) : "All activities"}</option>`)
      .join("");
    sel.value = wanted.includes(current) ? current : "";
  }

  // Show what the browser source did on its last check.
  const info = s.browser_info || {};
  const lines = Object.entries(info).map(([name, b]) => {
    if (b.error) return `<div><b>${esc(name)}</b>: ${esc(b.error)}</div>`;
    return `<div><b>${esc(name)}</b> (${esc(b.profile)}) at ${esc(b.last_check)}: ${b.new_visits} new visit(s)</div>`;
  });
  $("browser-info").innerHTML = lines.length ? lines.join("") : (s.running ? "Waiting for first check..." : "Not running.");
}

// ---------------- event table ----------------
function filterParams() {
  const p = new URLSearchParams();
  const add = (key, id) => { const v = $(id).value.trim(); if (v) p.set(key, v); };
  add("source", "f-source");
  add("activity", "f-activity");
  add("q", "f-text");
  add("since", "f-since");
  add("until", "f-until");
  p.set("limit", PAGE_SIZE);
  p.set("offset", offset);
  return p;
}

// One short line per event for the Details column.
function shortDetails(e) {
  if (e.source === "browser") return `${e.domain || ""} — ${e.title || e.url}`;
  if (e.source === "file") {
    const size = e.file_size != null ? ` (${e.file_size} bytes)` : "";
    return (e.old_path ? `${e.old_path} → ${e.file_path}` : e.file_path) + size;
  }
  if (e.source === "process") return `pid ${e.pid}${e.exe_path ? " · " + e.exe_path : ""}`;
  return e.details;
}

async function refreshEvents() {
  const data = await api("/api/events?" + filterParams());
  const rows = data.events.map((e) => `
    <tr data-id="${e.id}" class="${e.id === selectedId ? "selected" : ""}">
      <td class="ts">${esc(e.timestamp)}</td>
      <td><span class="tag ${esc(e.source)}">${esc(e.source)}</span></td>
      <td>${esc(e.activity)}</td>
      <td>${esc(e.case_id)}</td>
      <td class="details" title="${esc(e.details)}">${esc(shortDetails(e))}</td>
    </tr>`);
  $("event-rows").innerHTML = rows.length
    ? rows.join("")
    : `<tr><td colspan="5" class="empty">No events yet. Press Start, then use your computer.</td></tr>`;

  const from = data.total ? offset + 1 : 0;
  const to = Math.min(offset + PAGE_SIZE, data.total);
  $("page-info").textContent = `${from}–${to} of ${data.total}`;
  $("btn-prev").disabled = offset === 0;
  $("btn-next").disabled = offset + PAGE_SIZE >= data.total;
}

async function showDetail(id) {
  selectedId = id;
  const e = await api("/api/events/" + id);
  $("detail-table").innerHTML = Object.entries(e)
    .map(([k, v]) => `<tr><th>${esc(k)}</th><td>${v === null ? '<span class="muted">—</span>' : esc(v)}</td></tr>`)
    .join("");
  $("detail-panel").classList.remove("hidden");
  document.querySelectorAll("#event-rows tr").forEach((tr) =>
    tr.classList.toggle("selected", Number(tr.dataset.id) === id));
}

// ---------------- settings (left panel) ----------------
async function loadSettings() {
  settings = await api("/api/settings");
  document.querySelectorAll("[data-source]").forEach((cb) => {
    cb.checked = !!settings.sources[cb.dataset.source];
  });
  $("hide-system").checked = settings.hide_system_processes;
  $("folder-list").innerHTML = settings.watched_folders
    .map((f, i) => `<li><span>${esc(f)}</span><button data-remove="${i}" title="Stop watching">&times;</button></li>`)
    .join("") || '<li class="muted">No folders.</li>';
}

async function saveSettings(change) {
  try {
    await api("/api/settings", { method: "POST", body: JSON.stringify(change) });
    $("settings-msg").textContent = "";
    await loadSettings();
    toast("Settings saved");
  } catch (err) {
    $("settings-msg").textContent = err.message;
    toast(err.message, true);
    await loadSettings();
  }
}

// ---------------- refresh loop ----------------
async function refreshAll() {
  try {
    await Promise.all([refreshStatus(), refreshEvents()]);
  } catch (err) {
    $("status-badge").textContent = "SERVER OFFLINE";
    $("status-badge").className = "badge stopped";
  }
}

function resetPaging() { offset = 0; refreshEvents().catch(() => {}); }

// ---------------- wire up the buttons ----------------
$("btn-start").onclick = async () => { await api("/api/start", { method: "POST" }); toast("Capture started"); refreshAll(); };
$("btn-stop").onclick = async () => { await api("/api/stop", { method: "POST" }); toast("Capture stopped"); refreshAll(); };

$("btn-export").onclick = async () => {
  // Fetch first so we can show an error (e.g. the CSV is open in Excel).
  const res = await fetch("/api/export");
  if (!res.ok) { const d = await res.json().catch(() => ({})); toast(d.error || "Export failed", true); return; }
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "event_log.csv";
  a.click();
  URL.revokeObjectURL(a.href);
  toast(`Saved to ${settings ? settings.data_dir : ""}\\event_log.csv and downloaded`);
};

$("btn-clear").onclick = async () => {
  if (!confirm("Delete ALL events from the database? This cannot be undone.")) return;
  await api("/api/clear", { method: "POST", body: JSON.stringify({ confirm: true }) });
  $("detail-panel").classList.add("hidden");
  toast("Log cleared");
  resetPaging();
  refreshStatus();
};

document.querySelectorAll("[data-source]").forEach((cb) => {
  cb.onchange = () => saveSettings({ sources: { [cb.dataset.source]: cb.checked } });
});
$("hide-system").onchange = (e) => saveSettings({ hide_system_processes: e.target.checked });

$("btn-add-folder").onclick = () => {
  const folder = $("folder-input").value.trim();
  if (!folder) return;
  saveSettings({ watched_folders: [...settings.watched_folders, folder] })
    .then(() => { if (!$("settings-msg").textContent) $("folder-input").value = ""; });
};
$("folder-input").onkeydown = (e) => { if (e.key === "Enter") $("btn-add-folder").click(); };
$("folder-list").onclick = (e) => {
  const i = e.target.dataset.remove;
  if (i === undefined) return;
  saveSettings({ watched_folders: settings.watched_folders.filter((_, j) => j !== Number(i)) });
};

["f-source", "f-activity", "f-since", "f-until"].forEach((id) => ($(id).onchange = resetPaging));
let typing;
$("f-text").oninput = () => { clearTimeout(typing); typing = setTimeout(resetPaging, 300); };
$("btn-reset").onclick = () => {
  ["f-source", "f-activity", "f-text", "f-since", "f-until"].forEach((id) => ($(id).value = ""));
  resetPaging();
};
$("btn-prev").onclick = () => { offset = Math.max(0, offset - PAGE_SIZE); refreshEvents(); };
$("btn-next").onclick = () => { offset += PAGE_SIZE; refreshEvents(); };

$("event-rows").onclick = (e) => {
  const tr = e.target.closest("tr[data-id]");
  if (tr) showDetail(Number(tr.dataset.id));
};
$("btn-close-detail").onclick = () => { $("detail-panel").classList.add("hidden"); selectedId = null; };
document.onkeydown = (e) => { if (e.key === "Escape") $("btn-close-detail").click(); };

loadSettings().catch(() => {});
refreshAll();
setInterval(refreshAll, 2000);
