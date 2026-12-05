import { apiGet, esc, openModal, closeModal, parseHash, startSse } from "./api.js";
import { renderBuilds } from "./views/builds.js";
import { renderCompare, patchCompareLive } from "./views/compare.js";
import { renderDoctor } from "./views/doctor.js";
import { renderLedger } from "./views/ledger.js";
import { renderLive, patchLiveProgress } from "./views/live.js";
import { renderOverview, patchOverviewProgress } from "./views/overview.js";
import { renderScenarios } from "./views/scenarios.js";

const ROUTES = {
  overview: renderOverview,
  scenarios: renderScenarios,
  compare: renderCompare,
  ledger: renderLedger,
  builds: renderBuilds,
  live: renderLive,
  doctor: renderDoctor,
};

let activeTab = "overview";
let rerenderTimer = null;
window.__vibqaEvents = [];

function isUserEditingInApp() {
  const modal = document.getElementById("modal-root");
  if (modal && !modal.classList.contains("hidden")) return true;
  const active = document.activeElement;
  if (!active) return false;
  const appEl = document.getElementById("app");
  if (!appEl || !appEl.contains(active)) return false;
  return ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName);
}

function scheduleRenderCurrent() {
  if (rerenderTimer) return;
  rerenderTimer = setTimeout(() => {
    rerenderTimer = null;
    if (isUserEditingInApp()) {
      scheduleRenderCurrent();
      return;
    }
    renderCurrent();
  }, 220);
}

async function renderCurrent() {
  const { tab } = parseHash();
  activeTab = ROUTES[tab] ? tab : "overview";

  document.querySelectorAll("#nav a").forEach((a) => {
    a.classList.toggle("active", a.dataset.tab === activeTab);
  });

  const main = document.getElementById("app");
  if (!main) return;
  try {
    await ROUTES[activeTab](main);
  } catch (err) {
    main.innerHTML = `<div class="card"><div class="card-title">Render Error</div><pre class="code-pre">${esc(err.stack || err.message)}</pre></div>`;
  }
}

window.addEventListener("hashchange", renderCurrent);

document.getElementById("help-btn")?.addEventListener("click", () => {
  openModal(`
    <div class="card-header" style="margin-bottom:10px;">
      <div class="card-title">Keyboard Shortcuts &amp; Quick Controls</div>
      <button id="close-help-top" class="btn btn-sm btn-ghost">Close</button>
    </div>
    <table>
      <tbody>
        <tr><td class="mono">/</td><td>Focus Scenario Picker search box</td></tr>
        <tr><td class="mono">[ / ]</td><td>Previous / next scenario in Compare sidebar</td></tr>
        <tr><td class="mono">&larr; / &rarr;</td><td>Previous / next captured screenshot frame</td></tr>
        <tr><td class="mono">1 &ndash; 7</td><td>Switch view mode (Side-by-Side, Retail, viblivion, Diff &times;4, Blink, Split Wipe, Overlay)</td></tr>
        <tr><td class="mono">Drag on Wipe</td><td>Drag directly across the canvas in <strong>Split Wipe</strong> mode to move the divider</td></tr>
        <tr><td class="mono">Hold Space</td><td>Temporarily peek at Retail 32-bit while in single-pane modes</td></tr>
        <tr><td class="mono">N</td><td>Jump &amp; highlight next differing bounding box</td></tr>
        <tr><td class="mono">0 / + / &minus;</td><td>Reset zoom / zoom in / zoom out (or Ctrl+Wheel &amp; drag)</td></tr>
      </tbody>
    </table>
    <div style="text-align:right;margin-top:14px;"><button id="close-help" class="btn btn-primary">Got it</button></div>
  `);
  document.getElementById("close-help")?.addEventListener("click", closeModal);
  document.getElementById("close-help-top")?.addEventListener("click", closeModal);
});

const ssePill = document.getElementById("sse-pill");
const workerPill = document.getElementById("worker-pill");

function applyWorkerPill(worker) {
  if (!workerPill) return;
  const lbl = workerPill.querySelector(".worker-label");
  if (!worker || !worker.online) {
    workerPill.className = "sse-pill offline";
    if (lbl) lbl.textContent = "Worker: Offline";
    return;
  }
  if (worker.state === "running") {
    workerPill.className = "sse-pill busy";
    const phase = worker.phase ? ` (${worker.phase})` : "";
    if (lbl) lbl.textContent = `Worker: Running #${worker.current_job_id || "?"}${phase}`;
    return;
  }
  workerPill.className = "sse-pill live";
  if (lbl) lbl.textContent = "Worker: Idle";
}

function updateNavBadges(ov) {
  const ledBadge = document.getElementById("nav-badge-ledger");
  const liveBadge = document.getElementById("nav-badge-live");
  if (ledBadge && ov) {
    const led = ov.latest_ledger_counts || {};
    const unresolved = Number(led.NEW_DIFF || 0) + Number(led.REGRESSION || 0);
    if (unresolved > 0) {
      ledBadge.textContent = String(unresolved);
      ledBadge.className = "nav-count is-warn";
    } else {
      ledBadge.className = "nav-count hidden";
    }
  }
  if (liveBadge && ov) {
    const jobs = ov.job_counts || {};
    const busy = Number(jobs.running || 0) + Number(jobs.queued || 0);
    if (busy > 0) {
      liveBadge.textContent = String(busy);
      liveBadge.className = "nav-count is-live";
    } else {
      liveBadge.className = "nav-count hidden";
    }
  }
}

async function refreshWorkerPill() {
  try {
    const [h, ov] = await Promise.all([apiGet("/api/health"), apiGet("/api/overview")]);
    applyWorkerPill(h.worker);
    updateNavBadges(ov);
  } catch {
    applyWorkerPill(null);
  }
}

refreshWorkerPill();
setInterval(refreshWorkerPill, 10000);

startSse(
  (topic, envelope) => {
    if (topic === "ready") return;
    window.__vibqaEvents.unshift({
      id: envelope?.id || "",
      topic,
      payload: envelope?.payload || envelope || {},
      at: new Date().toLocaleTimeString(),
    });
    if (window.__vibqaEvents.length > 40) window.__vibqaEvents.length = 40;

    if (
      [
        "job_queued",
        "job_started",
        "job_stage",
        "job_finished",
        "job_cancelled",
        "worker_started",
        "compare_finished",
        "ledger_classified",
      ].includes(topic)
    ) {
      refreshWorkerPill();
    }

    if (
      activeTab === "compare" &&
      [
        "job_queued",
        "job_started",
        "job_stage",
        "run_progress",
        "run_finished",
        "job_finished",
        "job_cancelled",
        "compare_finished",
      ].includes(topic)
    ) {
      patchCompareLive(topic, envelope?.payload || envelope || {});
    }

    if (topic === "run_progress") {
      const p = envelope?.payload || envelope || {};
      const patchedOverview = activeTab === "overview" && patchOverviewProgress(p);
      const patchedLive = activeTab === "live" && patchLiveProgress(p);
      if (patchedOverview || patchedLive) return;
      if (activeTab === "overview" || activeTab === "live") {
        scheduleRenderCurrent();
      }
      return;
    }

    if (["overview", "live", "doctor", "scenarios", "ledger", "builds"].includes(activeTab)) {
      scheduleRenderCurrent();
    }
  },
  (status, label) => {
    if (!ssePill) return;
    ssePill.className = `sse-pill ${status}`;
    const lbl = ssePill.querySelector(".sse-label");
    if (lbl) lbl.textContent = label;
  }
);

renderCurrent();
