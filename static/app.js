// ---- elements ----
const $ = (id) => document.getElementById(id);
const urlEl = $("url"), repairEl = $("repair");
const srsEl = $("srs"), charsEl = $("chars"), fileEl = $("file"), fileInfo = $("fileinfo");
const runBtn = $("run"), stopBtn = $("stop"), conn = $("conn");
const logEl = $("log"), storiesEl = $("stories");
const banner = $("result-banner"), dashLink = $("dash-link");
const demoBtn = $("demo");

let ws = null;
let pendingUpload = null;
const cards = new Map();

// ---- load defaults from server ----
fetch("/api/config").then(async response => {
  const cfg = await response.json();
  if (!response.ok) throw new Error(cfg.error || "Could not load server configuration.");
  if (!urlEl.value) urlEl.value = cfg.target_url || "";
  if (repairEl.value === repairEl.defaultValue) repairEl.value = cfg.max_repair_cycles ?? 3;
  if (!cfg.has_api_key && !ws) setConn("warn", "Demo available · Groq key missing");
}).catch(error => {
  if (!conn.classList.contains("idle")) return;
  setConn("error", "server configuration unavailable");
  showInterruption("Could not load server configuration. " + error.message);
});

// ---- SRS char count + file upload ----
srsEl.addEventListener("input", () => {
  if (pendingUpload) pendingUpload.abort();
  pendingUpload = null;
  runBtn.disabled = Boolean(ws);
  fileEl.value = "";
  fileInfo.textContent = "";
  charsEl.textContent = srsEl.value.length;
});

fileEl.addEventListener("change", async () => {
  const f = fileEl.files[0];
  if (!f) return;
  if (pendingUpload) pendingUpload.abort();
  const upload = new AbortController();
  pendingUpload = upload;
  runBtn.disabled = true;
  fileInfo.textContent = `reading ${f.name}…`;
  const fd = new FormData();
  fd.append("file", f);
  try {
    const res = await fetch("/api/upload", { method: "POST", body: fd, signal: upload.signal });
    const data = await res.json();
    if (upload.signal.aborted) return;
    if (!res.ok) { fileInfo.textContent = "⚠ " + (data.error || "upload failed"); return; }
    srsEl.value = data.text;
    charsEl.textContent = data.text.length;
    fileInfo.textContent = `✓ ${data.filename} — ${data.chars} chars`;
  } catch (e) {
    if (!upload.signal.aborted) fileInfo.textContent = "⚠ " + e.message;
  } finally {
    if (pendingUpload === upload) {
      pendingUpload = null;
      runBtn.disabled = Boolean(ws);
    }
  }
});

// ---- tabs ----
document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach(x => x.classList.remove("active"));
  document.querySelectorAll(".tabpane").forEach(x => x.classList.remove("active"));
  t.classList.add("active");
  $("tab-" + t.dataset.tab).classList.add("active");
  if (t.dataset.tab === "history") loadHistory();
}));

// ---- helpers ----
function setConn(state, text) {
  conn.className = "conn " + state;
  conn.textContent = "● " + text;
}
function logLine(level, msg) {
  const span = document.createElement("span");
  span.className = "l-" + (level || "info");
  span.textContent = msg + "\n";
  logEl.appendChild(span);
  logEl.scrollTop = logEl.scrollHeight;
}

function ensureCard(id, label) {
  if (cards.has(id)) return cards.get(id);
  if (storiesEl.querySelector(".placeholder"))
    storiesEl.innerHTML = "";
  const el = document.createElement("div");
  el.className = "scard waiting";
  el.innerHTML = `
    <div class="st"><span class="label"></span>
      <span class="pill waiting">waiting</span></div>
    <div class="rate">—</div>
    <div class="repair"></div>
    <div class="barwrap"><div class="bar"></div></div>
    <div class="tcdots"></div>`;
  el.querySelector(".label").textContent = label || id;
  storiesEl.appendChild(el);
  const card = {
    el,
    pill: el.querySelector(".pill"),
    rate: el.querySelector(".rate"),
    repair: el.querySelector(".repair"),
    bar: el.querySelector(".bar"),
  };
  cards.set(id, card);
  return card;
}

function showInterruption(message) {
  banner.textContent = message;
  banner.className = "result-banner warn";
  banner.hidden = false;
  const placeholder = storiesEl.querySelector(".placeholder");
  if (placeholder) placeholder.textContent = message;
  for (const card of cards.values()) {
    if (card.el.classList.contains("running") || card.el.classList.contains("waiting")) {
      card.el.className = "scard waiting";
      card.pill.className = "pill waiting";
      card.pill.textContent = "unfinished";
    }
  }
}

// ---- run ----
runBtn.addEventListener("click", () => {
  if (!srsEl.value.trim()) { alert("Please provide an SRS (upload a file or paste text)."); return; }
  if (!urlEl.value.trim()) { alert("Please enter a target URL."); return; }
  if (!repairEl.reportValidity()) return;
  const params = {
    target_url: urlEl.value.trim(),
    model: "",
    srs_text: srsEl.value,
    max_repair_cycles: repairEl.valueAsNumber,
  };
  startRun(params);
});

demoBtn.addEventListener("click", () => startRun({demo: true}));

function startRun(params) {
  if (ws) return;
  document.querySelector('[data-tab="stories"]').click();
  // reset UI
  logEl.innerHTML = "";
  storiesEl.innerHTML = '<div class="placeholder">Preparing the test plan…</div>';
  cards.clear();
  banner.hidden = true; dashLink.hidden = true;
  runBtn.disabled = true; stopBtn.hidden = false;
  demoBtn.disabled = true;
  setConn("running", "connecting…");

  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/run`);

  ws.onopen = () => {
    setConn("running", "running");
    ws.send(JSON.stringify(params));
  };

  ws.onmessage = (ev) => handleEvent(JSON.parse(ev.data));

  ws.onclose = () => {
    ws = null;
    demoBtn.disabled = false;
    if ($("tab-history").classList.contains("active")) loadHistory();
    runBtn.disabled = Boolean(pendingUpload); stopBtn.hidden = true;
    if (conn.classList.contains("running")) {
      setConn("error", "connection lost");
      showInterruption("The connection closed before the pipeline returned a result.");
    }
  };
  ws.onerror = () => {
    if (!conn.classList.contains("running")) return;
    setConn("error", "connection error");
    showInterruption("Could not communicate with the pipeline server.");
  };
}

stopBtn.addEventListener("click", () => {
  if (!ws) return;
  ws.onmessage = null;
  ws.onopen = null;
  setConn("idle", "stop requested");
  stopBtn.hidden = true;
  showInterruption("Stopping after the current step. Open Run history to resume once the worker pauses.");
  ws.close();
});

// ---- event handling ----
function handleEvent(e) {
  switch (e.type) {
    case "stage":
      logLine("stage", "» " + e.msg);
      break;
    case "stories":
      logLine("ok", e.msg);
      storiesEl.innerHTML = "";
      e.stories.forEach(s => ensureCard(s.id, s.label));
      break;
    case "story_start": {
      const c = ensureCard(e.story_id, e.label);
      c.el.className = "scard running";
      c.pill.className = "pill running"; c.pill.textContent = "running";
      break;
    }
    case "story_result": {
      const c = ensureCard(e.story_id, e.label);
      const incomplete = e.unreported > 0 || !e.total_tcs;
      const ok = !incomplete && !e.failed;
      c.el.className = "scard " + (ok ? "ok" : "warn");
      c.pill.className = "pill " + (ok ? "ok" : "warn");
      c.pill.textContent = incomplete ? "incomplete" : ok ? "pass" : "review";
      c.rate.textContent = e.total_tcs ? `${e.passed}/${e.total_tcs}` : "Unmapped";
      c.bar.style.width = e.pass_rate + "%";
      c.bar.style.background = ok ? "#22c55e" : "#f59e0b";
      c.repair.textContent = e.repair_count ? `${e.repair_count} repair(s)` : "";
      // color the per-TC dots
      const dots = c.el.querySelector(".tcdots");
      dots.replaceChildren();
      e.case_ids.forEach((id, i) => {
        const d = document.createElement("div");
        d.dataset.tc = id;
        d.textContent = i + 1;
        const r = e.tc_results[id];
        d.className = "dot" + (r === "PASS" ? " pass" : r === "FAIL" ? " fail" : "");
        d.title = d.dataset.tc + " · " + (r || "unreported");
        dots.append(d);
      });
      break;
    }
    case "log":
      logLine(e.level, e.msg);
      break;
    case "error":
      logLine("err", "ERROR: " + e.msg);
      setConn("error", "error");
      showInterruption(e.msg);
      stopBtn.hidden = true;
      break;
    case "done": {
      const incomplete = e.unreported > 0 || e.status !== "completed";
      const ok = !incomplete && !e.failed;
      logLine(ok ? "ok" : "warn", e.msg);
      setConn(ok ? "done" : "warn", incomplete ? "incomplete" : ok ? "done" : "review mismatches");
      const coverage = incomplete ? `Incomplete · ${e.unreported} unreported · ` : "";
      banner.hidden = false;
      banner.className = "result-banner " + (ok ? "ok" : "warn");
      banner.textContent =
        `${coverage}${e.total_pass}/${e.total_tcs} checks passed (${e.overall_rate}%) · ${e.failed} mismatches · ` +
        `${e.checked}/${e.requirements} requirements checked · ${e.repairs} repairs · ${e.elapsed}s`;
      if (e.status === "partial") banner.textContent += " Resume from Run history.";
      if (e.issues.run) storiesEl.querySelector(".placeholder").textContent = e.issues.run;
      dashLink.href = e.dashboard;
      dashLink.hidden = false;
      stopBtn.hidden = true;
      break;
    }
  }
}

// Fetch a fresh snapshot on entry. A stopped worker may still be finishing a step.
$("refresh").addEventListener("click", loadHistory);
async function loadHistory() {
  const history = $("history");
  history.textContent = "Loading…";
  try {
    const response = await fetch("/api/runs");
    if (!response.ok) throw new Error("History unavailable.");
    const runs = await response.json();
    history.textContent = runs.length ? "" : "No saved runs yet.";
    for (const run of runs) {
      const item = document.createElement("article");
      const title = document.createElement("strong");
      title.textContent = run.target_url;
      const meta = document.createElement("p");
      meta.textContent = [run.status, new Date(run.created_at).toLocaleString(), run.model, run.run_id.slice(0, 8)].join(" · ");
      item.append(title, meta);
      if (run.dashboard) {
        const link = document.createElement("a");
        link.textContent = "View report";
        link.href = run.dashboard;
        link.target = "_blank";
        link.rel = "noopener";
        item.append(link);
      }
      if (["partial", "paused", "interrupted", "pending"].includes(run.status)) {
        const resume = document.createElement("button");
        resume.className = "secondary";
        resume.disabled = Boolean(ws);
        resume.textContent = "Resume";
        resume.addEventListener("click", () => startRun({resume: run.run_id}));
        item.append(resume);
      }
      history.append(item);
    }
  } catch (error) {
    history.textContent = "Could not load saved runs. Try Refresh.";
  }
}
