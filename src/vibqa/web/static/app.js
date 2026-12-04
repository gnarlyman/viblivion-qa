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

function scheduleRenderCurrent() {
  if (rerenderTimer) return;
  rerenderTimer = setTimeout(() => {
    rerenderTimer = null;
    renderCurrent();
  }, 150);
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
    <h3 style="margin-top:0;">Compare View Shortcuts</h3>
    <table>
      <tbody>
        <tr><td class="mono">1 – 7</td><td>Switch view mode (Retail|viblivion, Retail, viblivion, DIFF x4, BLINK, WIPE, OVERLAY)</td></tr>
        <tr><td class="mono">← / →</td><td>Previous / next shot frame</td></tr>
        <tr><td class="mono">N</td><td>Jump &amp; highlight next diff bounding box</td></tr>
        <tr><td class="mono">0</td><td>Reset zoom and pan</td></tr>
        <tr><td class="mono">Ctrl+Wheel / Drag</td><td>Zoom &amp; pan (plain wheel scrolls page)</td></tr>
      </tbody>
    </table>
    <div style="text-align:right;margin-top:14px;"><button id="close-help" class="btn btn-primary">Close</button></div>
  `);
  document.getElementById("close-help")?.addEventListener("click", closeModal);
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

async function refreshWorkerPill() {
  try {
    const h = await apiGet("/api/health");
    applyWorkerPill(h.worker);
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

    if (["job_started", "job_stage", "job_finished", "job_cancelled", "worker_started"].includes(topic)) {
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
