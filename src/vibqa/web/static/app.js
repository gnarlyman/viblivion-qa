import { esc, openModal, closeModal, parseHash, startSse } from "./api.js";
import { renderBuilds } from "./views/builds.js";
import { renderCompare } from "./views/compare.js";
import { renderDoctor } from "./views/doctor.js";
import { renderLedger } from "./views/ledger.js";
import { renderLive } from "./views/live.js";
import { renderOverview } from "./views/overview.js";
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
        <tr><td class="mono">1 – 7</td><td>Switch view mode (A|B, A, B, DIFF x4, BLINK, WIPE, OVERLAY)</td></tr>
        <tr><td class="mono">← / →</td><td>Previous / next shot frame</td></tr>
        <tr><td class="mono">N</td><td>Jump &amp; highlight next diff bounding box</td></tr>
        <tr><td class="mono">0</td><td>Reset zoom and pan</td></tr>
        <tr><td class="mono">Wheel / Drag</td><td>Synchronized zoom and pan</td></tr>
      </tbody>
    </table>
    <div style="text-align:right;margin-top:14px;"><button id="close-help" class="btn btn-primary">Close</button></div>
  `);
  document.getElementById("close-help")?.addEventListener("click", closeModal);
});

const ssePill = document.getElementById("sse-pill");
startSse(
  (topic) => {
    if (topic === "ready") return;
    if (["overview", "live", "doctor", "scenarios", "ledger", "builds"].includes(activeTab)) {
      renderCurrent();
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
