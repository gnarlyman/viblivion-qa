import { apiGet, esc, openModal, parseHash, startSse } from "./api.js";
import { renderAi } from "./views/ai.js";
import { renderBuilds } from "./views/builds.js";
import { renderCompare, patchCompareLive } from "./views/compare.js";
import { renderDoctor } from "./views/doctor.js";
import { renderLedger } from "./views/ledger.js";
import { renderLive, patchLiveProgress, patchLiveEvents } from "./views/live.js";
import { renderMotion } from "./views/motion.js";
import { initOpsDrawer, patchOpsLiveEvent, renderOps, syncOpsDrawerRoute } from "./views/ops.js";
import { renderOverview, patchOverviewProgress } from "./views/overview.js";
import { renderPerf } from "./views/perf.js";
import { renderRuns } from "./views/runs.js";
import { renderScenarios } from "./views/scenarios.js";
import { renderSettings } from "./views/settings.js";

const ROUTES = {
  overview: renderOverview,
  runs: renderRuns,
  compare: renderCompare,
  motion: renderMotion,
  live: renderLive,
  ai: renderAi,
  ops: renderOps,
  scenarios: renderScenarios,
  ledger: renderLedger,
  builds: renderBuilds,
  perf: renderPerf,
  doctor: renderDoctor,
  settings: renderSettings,
};

// Views that fill the full main width (no max-width container).
const WIDE_VIEWS = new Set(["compare", "motion", "ai", "ops"]);

let activeTab = "overview";
let viewRoot = null;
let rerenderTimer = null;
window.__vibqaEvents = [];

// ---- Pick up UI updates without a manual reload -------------------------------------------
const UI_FILES = ["/static/app.js", "/static/api.js", "/static/markdown.js", "/static/styles.css", "/static/index.html", "/static/views/ai_start.js",
  ...["ai_video", "ai_watch", "ai_panels", "ai_shared", "ai_words", "overview", "runs", "compare", "motion", "live", "ai", "ops", "scenarios", "ledger", "builds", "perf", "doctor", "settings"].map((v) => `/static/views/${v}.js`)];
let uiSignature = "";
async function uiFilesSignature() {
  const tags = await Promise.all(
    UI_FILES.map((u) => fetch(u, { method: "HEAD", cache: "no-store" }).then((r) => r.headers.get("etag") || r.headers.get("last-modified") || "").catch(() => ""))
  );
  return tags.join("|");
}
async function checkUiUpdate() {
  try {
    const sig = await uiFilesSignature();
    if (!uiSignature) { uiSignature = sig; return; }
    if (sig && sig !== uiSignature) {
      if (isUserEditingInApp()) return; // try again next tick
      location.reload();
    }
  } catch { /* server restarting; retry next tick */ }
}
checkUiUpdate();
setInterval(checkUiUpdate, 15000);

function isUserEditingInApp() {
  const modal = document.getElementById("modal-root");
  if (modal && !modal.classList.contains("hidden")) return true;
  const active = document.activeElement;
  if (!active) return false;
  const drawerEl = document.getElementById("ops-drawer-root");
  if (drawerEl && drawerEl.contains(active) && ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName)) return true;
  const appEl = document.getElementById("app");
  if (!appEl || !appEl.contains(active)) return false;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName)) return true;
  // An open INI panel counts as editing too.
  return Boolean(appEl.querySelector(".ini-override-panel:not(.hidden)"));
}

// Event-driven re-renders are coalesced: never start one while a render is still loading
// (during a sweep, SSE events arrive faster than a page can fetch its data, and overlapping
// renders used to pile up identical requests), and leave a short gap after each render.
const MIN_RENDER_GAP_MS = 1500;
let rendersInFlight = 0;
let renderQueued = false;
let lastRenderEnd = 0;

function scheduleRenderCurrent(delay = 400) {
  if (rerenderTimer) return;
  if (rendersInFlight > 0) {
    renderQueued = true;
    return;
  }
  const wait = Math.max(delay, lastRenderEnd + MIN_RENDER_GAP_MS - Date.now());
  rerenderTimer = setTimeout(() => {
    rerenderTimer = null;
    if (isUserEditingInApp()) {
      scheduleRenderCurrent(delay);
      return;
    }
    initOpsDrawer();
renderCurrent();
  }, wait);
}

async function renderCurrent() {
  rendersInFlight += 1;
  try {
    await renderCurrentInner();
  } finally {
    rendersInFlight -= 1;
    lastRenderEnd = Date.now();
    if (renderQueued && rendersInFlight === 0) {
      renderQueued = false;
      scheduleRenderCurrent();
    }
  }
}

async function renderCurrentInner() {
  const { tab } = parseHash();
  const prevTab = activeTab;
  activeTab = ROUTES[tab] ? tab : "overview";

  document.querySelectorAll("#nav a").forEach((a) => {
    a.classList.toggle("active", a.dataset.tab === activeTab);
  });

  const main = document.getElementById("app");
  if (!main) return;
  main.classList.toggle("is-wide", WIDE_VIEWS.has(activeTab));
  layoutNav();
  syncOpsDrawerRoute(activeTab);
  // Each tab visit renders into its own wrapper (display: contents, so the layout is
  // unchanged). A slow render of the tab you just left then finishes into a detached
  // wrapper instead of replacing the tab you switched to.
  // AI list, launch form and session detail have independent polling lifetimes on the same tab.
  if (prevTab !== activeTab || activeTab === "ai" || !viewRoot || !main.contains(viewRoot)) {
    viewRoot = document.createElement("div");
    viewRoot.className = "view-root";
    viewRoot.dataset.tab = activeTab;
    if (activeTab !== "compare") viewRoot.innerHTML = `<div class="page-loading"><div class="spinner"></div></div>`;
    main.replaceChildren(viewRoot);
  }
  const root = viewRoot;
  try {
    await ROUTES[activeTab](root);
  } catch (err) {
    if (!root.isConnected) return; // a stale render failed after the user moved on
    root.innerHTML = `
      <section class="card">
        <div class="card-head"><h2 class="card-title">Something went wrong rendering this view</h2></div>
        <pre class="code-pre">${esc(err.stack || err.message)}</pre>
      </section>`;
  }
}

window.addEventListener("hashchange", renderCurrent);

// ---------------------------------------------------------------------------
// Sidebar collapse (persisted)
// ---------------------------------------------------------------------------

const NAV_KEY = "vibqa.navCollapsed";
// The game picture needs the width: AI Sessions starts with the narrow bar and remembers its own choice.
const NAV_KEY_AI = "vibqa.navCollapsed.ai";

function layoutNav() {
  const shell = document.getElementById("app-shell");
  const ai = activeTab === "ai";
  shell?.classList.toggle("is-ai", ai);
  shell?.classList.remove("nav-open");
  shell?.classList.toggle("nav-collapsed", ai ? localStorage.getItem(NAV_KEY_AI) !== "0" : localStorage.getItem(NAV_KEY) === "1");
}

document.getElementById("nav-collapse")?.addEventListener("click", () => {
  const collapsed = !document.getElementById("app-shell")?.classList.contains("nav-collapsed");
  localStorage.setItem(activeTab === "ai" ? NAV_KEY_AI : NAV_KEY, collapsed ? "1" : "0");
  layoutNav();
});
// On a phone AI Sessions hides the bar behind a button of its own.
window.addEventListener("vibqa:menu", () => {
  const shell = document.getElementById("app-shell");
  shell?.classList.add("nav-open");
  shell?.classList.remove("nav-collapsed");
  document.querySelector("#nav a.active")?.focus();
});
document.addEventListener("click", (event) => {
  const shell = document.getElementById("app-shell");
  if (shell?.classList.contains("nav-open") && !event.target.closest(".app-nav, [data-do=menu]")) layoutNav();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.getElementById("app-shell")?.classList.contains("nav-open")) layoutNav();
});

// ---------------------------------------------------------------------------
// Shortcuts
// ---------------------------------------------------------------------------

function openShortcuts() {
  const rows = [
    ["?", "Show this help"],
    ["Ctrl + .", "Toggle global Ops & Agent Chat drawer from any page"],
    ["/", "Search scenarios (Compare)"],
    ["[ / ]", "Previous / next scenario (Compare)"],
    ["← / →", "Previous / next captured frame"],
    ["1 – 7", "View mode: Side-by-side, Retail, viblivion, Diff ×4, Blink, Split wipe, Overlay"],
    ["Space (hold)", "Peek at Retail in single-pane modes"],
    ["N / Shift+N", "Next / previous differing region"],
    ["0 / + / −", "Reset zoom / zoom in / zoom out (Ctrl+wheel also zooms)"],
    ["Drag", "Pan when zoomed · move divider in Split wipe"],
  ];
  openModal({
    title: "Keyboard shortcuts",
    body: `<table class="kbd-table"><tbody>${rows
      .map(([k, d]) => `<tr><td><kbd>${esc(k)}</kbd></td><td>${esc(d)}</td></tr>`)
      .join("")}</tbody></table>`,
    footer: `<button type="button" class="btn btn-primary" data-close>Done</button>`,
  });
}

document.getElementById("help-btn")?.addEventListener("click", openShortcuts);
window.addEventListener("keydown", (ev) => {
  if (ev.key !== "?") return;
  const tag = document.activeElement?.tagName;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(tag)) return;
  ev.preventDefault();
  openShortcuts();
});

// ---------------------------------------------------------------------------
// Worker / SSE status + queue badge
// ---------------------------------------------------------------------------

const ssePill = document.getElementById("sse-pill");
const workerPill = document.getElementById("worker-pill");

function applyWorkerPill(worker, activeRuns = []) {
  if (!workerPill) return;
  const lbl = workerPill.querySelector(".worker-label");
  // Runs started outside the queue (CLI sweep) count as activity too.
  const busyRuns = (activeRuns || []).length;
  const live = (worker && worker.workers) || [];
  const busyWorkers = live.filter((w) => w.state === "running");
  if (live.length > 1) {
    // Several worker processes share the queue: show them all.
    workerPill.className = `status-line ${busyWorkers.length || busyRuns ? "is-busy" : "is-live"}`;
    if (lbl) lbl.textContent = `${live.length} workers · ${busyWorkers.length} busy${busyRuns ? ` · ${busyRuns} run${busyRuns === 1 ? "" : "s"}` : ""}`;
    workerPill.title = live.map((w) => `pid ${w.pid}: ${w.state === "running" ? `job #${w.current_job_id}${w.phase ? ` · ${w.phase}` : ""}` : "idle"}`).join("\n");
    return;
  }
  if (busyRuns && !(worker && worker.state === "running")) {
    workerPill.className = "status-line is-busy";
    if (lbl) lbl.textContent = `${busyRuns} run${busyRuns === 1 ? "" : "s"} active`;
    workerPill.title = (activeRuns || []).map((r) => `${r.engine_kind || ""} #${r.run_id ?? r.id ?? "?"} ${r.scenario_name || r.scenario || ""}`).join(" · ");
    return;
  }
  if (!worker || !worker.online) {
    workerPill.className = "status-line is-offline";
    if (lbl) lbl.textContent = "Worker offline";
    return;
  }
  if (worker.state === "running") {
    workerPill.className = "status-line is-busy";
    const phase = worker.phase ? ` · ${worker.phase}` : "";
    if (lbl) lbl.textContent = `Job #${worker.current_job_id || "?"}${phase}`;
    workerPill.title = `Worker running job #${worker.current_job_id || "?"}${phase}`;
    return;
  }
  workerPill.className = "status-line is-live";
  if (lbl) lbl.textContent = "Worker idle";
}

function updateNavBadges(ov, activeRuns = []) {
  const liveBadge = document.getElementById("nav-badge-live");
  if (!liveBadge || !ov) return;
  const jobs = ov.job_counts || {};
  const busy = Math.max(Number(jobs.running || 0), (activeRuns || []).length) + Number(jobs.queued || 0);
  if (busy > 0) {
    liveBadge.textContent = String(busy);
    liveBadge.className = "nav-count is-live";
  } else {
    liveBadge.className = "nav-count hidden";
  }
}

let statusInFlight = false;
async function refreshStatus() {
  if (statusInFlight) return; // job events can arrive in bursts
  statusInFlight = true;
  try {
    // /api/active carries job_counts, so the badge no longer needs the heavy /api/overview.
    const [h, act] = await Promise.all([apiGet("/api/health"), apiGet("/api/active").catch(() => ({}))]);
    applyWorkerPill(h.worker, act.active_runs || []);
    updateNavBadges({ job_counts: act.job_counts || {} }, act.active_runs || []);
    const aiBadge = document.getElementById("nav-badge-ai");
    const nAi = (act.ai_sessions || []).length;
    if (aiBadge) {
      aiBadge.textContent = String(nAi);
      aiBadge.className = nAi ? "nav-count is-live" : "nav-count hidden";
    }
  } catch {
    applyWorkerPill(null);
  } finally {
    statusInFlight = false;
  }
}

refreshStatus();
setInterval(refreshStatus, 10000);

const JOB_TOPICS = [
  "job_queued",
  "job_started",
  "job_stage",
  "job_finished",
  "job_cancelled",
  "worker_started",
  "compare_finished",
  "ledger_classified",
];
const COMPARE_TOPICS = [
  "job_queued",
  "job_started",
  "job_stage",
  "run_progress",
  "run_finished",
  "job_finished",
  "job_cancelled",
  "compare_finished",
];

startSse(
  (topic, envelope) => {
    if (topic === "ready") {
      patchOpsLiveEvent(topic, {});
      return;
    }
    const payload = envelope?.payload || envelope || {};
    window.__vibqaEvents.unshift({
      id: envelope?.id || "",
      topic,
      payload,
      at: new Date().toLocaleTimeString(),
    });
    if (window.__vibqaEvents.length > 60) window.__vibqaEvents.length = 60;

    if (topic && topic.startsWith("ops_")) {
      patchOpsLiveEvent(topic, payload);
      return;
    }

    if (JOB_TOPICS.includes(topic)) refreshStatus();
    if (activeTab === "live") patchLiveEvents();

    if (activeTab === "compare" && COMPARE_TOPICS.includes(topic)) {
      patchCompareLive(topic, payload);
    }

    if (topic === "run_progress") {
      const patched =
        (activeTab === "overview" && patchOverviewProgress(payload)) ||
        (activeTab === "live" && patchLiveProgress(payload));
      if (!patched && (activeTab === "overview" || activeTab === "live")) scheduleRenderCurrent();
      return;
    }

    if (activeTab === "runs" && !["run_finished", "run_started", "compare_finished"].includes(topic)) return;
    if (["overview", "runs", "live", "doctor", "scenarios", "ledger", "builds"].includes(activeTab)) {
      scheduleRenderCurrent(activeTab === "overview" ? 800 : 400);
    }
  },
  (status, label) => {
    if (!ssePill) return;
    ssePill.className = `status-line is-${status}`;
    const lbl = ssePill.querySelector(".sse-label");
    if (lbl) lbl.textContent = status === "live" ? "Events live" : label;
  }
);

initOpsDrawer();
renderCurrent();
