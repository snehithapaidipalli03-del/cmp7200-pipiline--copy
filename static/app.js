// ---- elements ----
const $ = (id) => document.getElementById(id);
const urlEl = $("url"), repairEl = $("repair");
const srsEl = $("srs"), charsEl = $("chars"), fileEl = $("file"), fileInfo = $("fileinfo");
const runBtn = $("run"), stopBtn = $("stop"), conn = $("conn");
const logEl = $("log"), storiesEl = $("stories");
const banner = $("result-banner"), dashLink = $("dash-link");

let ws = null;
const cards = {};          // story_id -> card element refs

// ---- load defaults from server ----
fetch("/api/config").then(r => r.json()).then(cfg => {
  urlEl.value = cfg.target_url || "";
  repairEl.value = cfg.max_repair_cycles || 3;
  if (!cfg.has_api_key) setConn("error", "no API key on server");
}).catch(() => {});

// ---- SRS char count + file upload ----
srsEl.addEventListener("input", () => charsEl.textContent = srsEl.value.length);

fileEl.addEventListener("change", async () => {
  const f = fileEl.files[0];
  if (!f) return;
  fileInfo.textContent = `reading ${f.name}…`;
  const fd = new FormData();
  fd.append("file", f);
  try {
    const res = await fetch("/api/upload", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) { fileInfo.textContent = "⚠ " + (data.error || "upload failed"); return; }
    srsEl.value = data.text;
    charsEl.textContent = data.text.length;
    fileInfo.textContent = `✓ ${data.filename} — ${data.chars} chars`;
  } catch (e) {
    fileInfo.textContent = "⚠ " + e.message;
  }
});

// ---- tabs ----
document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach(x => x.classList.remove("active"));
  document.querySelectorAll(".tabpane").forEach(x => x.classList.remove("active"));
  t.classList.add("active");
  $("tab-" + t.dataset.tab).classList.add("active");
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
  if (cards[id]) return cards[id];
  if (storiesEl.querySelector(".placeholder"))
    storiesEl.innerHTML = "";
  const el = document.createElement("div");
  el.className = "scard waiting";
  el.innerHTML = `
    <div class="st"><span class="label">${label || id}</span>
      <span class="pill waiting">waiting</span></div>
    <div class="rate">—</div>
    <div class="repair"></div>
    <div class="barwrap"><div class="bar"></div></div>
    <div class="tcdots">${[1,2,3,4,5,6,7].map(i => `<div class="dot" data-tc="TC${i}">${i}</div>`).join("")}</div>`;
  storiesEl.appendChild(el);
  cards[id] = {
    el,
    pill: el.querySelector(".pill"),
    rate: el.querySelector(".rate"),
    repair: el.querySelector(".repair"),
    bar: el.querySelector(".bar"),
  };
  return cards[id];
}

// ---- run ----
runBtn.addEventListener("click", () => {
  if (!srsEl.value.trim()) { alert("Please provide an SRS (upload a file or paste text)."); return; }
  if (!urlEl.value.trim()) { alert("Please enter a target URL."); return; }

  // reset UI
  logEl.innerHTML = "";
  storiesEl.innerHTML = `<div class="placeholder">Extracting user stories from the SRS…</div>`;
  for (const k in cards) delete cards[k];
  banner.hidden = true; dashLink.hidden = true;
  runBtn.disabled = true; stopBtn.hidden = false;
  setConn("running", "connecting…");

  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/run`);

  ws.onopen = () => {
    setConn("running", "running");
    ws.send(JSON.stringify({
      target_url: urlEl.value.trim(),
      model: "",
      srs_text: srsEl.value,
      max_repair_cycles: parseInt(repairEl.value, 10) || 3,
    }));
  };

  ws.onmessage = (ev) => handleEvent(JSON.parse(ev.data));

  ws.onclose = () => {
    runBtn.disabled = false; stopBtn.hidden = true;
    if (conn.classList.contains("running")) setConn("idle", "disconnected");
  };
  ws.onerror = () => setConn("error", "connection error");
});

stopBtn.addEventListener("click", () => { if (ws) ws.close(); });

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
      const ok = e.pass_rate >= 80;
      c.el.className = "scard " + (ok ? "ok" : "warn");
      c.pill.className = "pill " + (ok ? "ok" : "warn");
      c.pill.textContent = ok ? "pass" : "low";
      c.rate.textContent = `${e.passed}/7`;
      c.bar.style.width = e.pass_rate + "%";
      c.bar.style.background = ok ? "#22c55e" : "#f59e0b";
      c.repair.textContent = e.repair_count ? `${e.repair_count} repair(s)` : "";
      // color the per-TC dots
      c.el.querySelectorAll(".dot").forEach(d => {
        const r = e.tc_results[d.dataset.tc];
        d.className = "dot" + (r === "PASS" ? " pass" : r === "FAIL" ? " fail" : "");
      });
      break;
    }
    case "log":
      logLine(e.level, e.msg);
      break;
    case "error":
      logLine("err", "ERROR: " + e.msg);
      setConn("error", "error");
      break;
    case "done": {
      logLine("ok", "✓ " + e.msg);
      setConn("done", `done · ${e.overall_rate}%`);
      const ok = e.overall_rate >= 80;
      banner.hidden = false;
      banner.className = "result-banner " + (ok ? "ok" : "warn");
      banner.textContent =
        `Overall pass rate ${e.overall_rate}% · ${e.total_pass}/${e.total_tcs} TCs · ${e.elapsed}s`;
      dashLink.hidden = false;
      dashLink.href = "/results/dashboard.html?t=" + Date.now();
      break;
    }
  }
}
