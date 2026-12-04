import { apiGet, apiPost, badge, esc, fmtTime, showToast } from "../api.js";

function renderLiveRunCard(r) {
  const target = r.target_exit_frame || 1;
  const pct = Math.min(99.0, Math.round((1000 * (r.frames_run || 0)) / Math.max(1, target)) / 10);
  const shotsExp = r.summary?.shots_expected ?? "?";
  const shotsCap = r.shots_captured ?? r.summary?.shots_captured ?? 0;
  const elapsed = r.summary?.elapsed_s ?? "—";
  const media = r.latest_shot_sha
    ? `<img id="live-run-img-${r.id}" class="live-thumb" src="/api/artifacts/${esc(r.latest_shot_sha)}" alt="Latest captured shot">`
    : `<div class="empty-state" style="padding:16px;">Waiting for first screenshot...</div>`;

  return `
    <div class="live-run-card" id="live-run-card-${r.id}">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div style="display:flex;align-items:center;gap:8px;">
          ${badge(r.engine_kind === "retail" ? "intentional" : "ok", r.engine_kind)}
          <strong class="mono">${esc(r.scenario_name)}</strong>
        </div>
        <span class="mono muted" id="live-run-meta-${r.id}">run #${r.id} · ${elapsed}s</span>
      </div>
      <div class="progress-track"><div class="progress-fill" id="live-run-bar-${r.id}" style="width:${pct}%;"></div></div>
      <div class="mono muted" style="font-size:12px;" id="live-run-stats-${r.id}">
        frame ${r.frames_run || 0} / ${target} (${pct}%) · shots ${shotsCap}/${shotsExp}
      </div>
      <div id="live-run-media-${r.id}">${media}</div>
    </div>`;
}

export function patchLiveProgress(p) {
  if (!p?.run_id) return false;
  const card = document.getElementById(`live-run-card-${p.run_id}`);
  if (!card) return false;
  const bar = document.getElementById(`live-run-bar-${p.run_id}`);
  const meta = document.getElementById(`live-run-meta-${p.run_id}`);
  const stats = document.getElementById(`live-run-stats-${p.run_id}`);
  const media = document.getElementById(`live-run-media-${p.run_id}`);
  if (bar) bar.style.width = `${p.pct ?? 0}%`;
  if (meta) meta.textContent = `run #${p.run_id} · ${p.elapsed_s ?? 0}s`;
  if (stats) {
    stats.textContent = `frame ${p.frame ?? 0} / ${p.exit_frame ?? "?"} (${p.pct ?? 0}%) · shots ${p.shots_captured ?? 0}/${p.shots_expected ?? "?"}`;
  }
  if (media && p.latest_shot_sha) {
    let img = document.getElementById(`live-run-img-${p.run_id}`);
    const nextSrc = `/api/artifacts/${p.latest_shot_sha}`;
    if (!img) {
      media.innerHTML = `<img id="live-run-img-${p.run_id}" class="live-thumb" src="${esc(nextSrc)}" alt="Latest captured shot">`;
    } else if (!img.src.endsWith(nextSrc)) {
      img.src = nextSrc;
    }
  }
  const evBox = document.getElementById("sse-event-log");
  if (evBox) {
    const items = window.__vibqaEvents || [];
    evBox.innerHTML = items
      .map((ev) => `<div><span class="muted">${esc(ev.at)}</span> <strong>${esc(ev.topic)}</strong> ${esc(JSON.stringify(ev.payload))}</div>`)
      .join("");
  }
  return true;
}

export async function renderLive(root) {
  const [activeResp, scResp] = await Promise.all([
    apiGet("/api/active"),
    apiGet("/api/scenarios?status=confirmed"),
  ]);
  const activeRuns = activeResp.active_runs || [];
  const jobs = activeResp.jobs || [];
  const scenarios = scResp.scenarios || [];

  const scOpts = scenarios
    .map((s) => `<option value="${esc(s.name)}">${esc(s.name)} (${esc(s.subsystem)})</option>`)
    .join("");

  const rows = jobs
    .map((j) => {
      const canCancel = j.status === "queued" || j.status === "running";
      return `
        <tr>
          <td class="mono">#${j.id}</td>
          <td class="mono">${esc(j.kind)}</td>
          <td>${badge(j.status)}</td>
          <td class="mono">${j.priority}</td>
          <td class="mono muted">${esc(JSON.stringify(j.payload))}</td>
          <td class="muted">${fmtTime(j.created_at)}</td>
          <td class="mono muted">${esc(j.error || "")}</td>
          <td>${canCancel ? `<button class="btn btn-sm btn-cancel" data-id="${j.id}">Cancel</button>` : ""}</td>
        </tr>`;
    })
    .join("");

  const eventsHtml = (window.__vibqaEvents || [])
    .map((ev) => `<div><span class="muted">${esc(ev.at)}</span> <strong>${esc(ev.topic)}</strong> ${esc(JSON.stringify(ev.payload))}</div>`)
    .join("");

  root.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div class="card-title">Live Active Runs (${activeRuns.length})</div>
        <span class="muted" style="font-size:12px;">Streams frame progress and PNG screenshots via SSE in real time</span>
      </div>
      ${
        activeRuns.length
          ? `<div class="live-grid">${activeRuns.map(renderLiveRunCard).join("")}</div>`
          : `<div class="empty-state">No game instances currently running. Enqueue a scenario below to watch live activity.</div>`
      }
    </div>

    <div class="card">
      <div class="card-header">
        <div class="card-title">Enqueue Background Job</div>
        <span class="muted" style="font-size:12px;">Claimed atomically by <code>vibqa worker</code></span>
      </div>
      <div class="toolbar">
        <select id="job-kind" class="select">
          <option value="viblivion_run">viblivion_run (Run Scenario on 64-bit Vulkan)</option>
          <option value="retail_capture">retail_capture (Capture Golden Reference)</option>
          <option value="compare_runs">compare_runs (Diff Baseline vs Candidate)</option>
          <option value="fetch_release">fetch_release (Download Official Release)</option>
          <option value="doctor">doctor (Preflight Checks)</option>
          <option value="viblivion_build">viblivion_build (Isolated Worktree Build)</option>
        </select>
        <select id="job-scenario" class="select">${scOpts}</select>
        <label id="job-autocompare-wrap" class="muted" style="display:inline-flex;align-items:center;gap:5px;">
          <input id="job-autocompare" type="checkbox" checked> Auto-compare vs Retail
        </label>
        <span id="job-compare-wrap" class="toolbar hidden">
          <input id="job-base-id" class="input" type="number" placeholder="Baseline run ID" style="width:140px;">
          <input id="job-cand-id" class="input" type="number" placeholder="Candidate run ID" style="width:140px;">
        </span>
        <button id="job-submit" class="btn btn-primary">Enqueue Job</button>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header"><div class="card-title">Job Queue (${jobs.length})</div></div>
        ${
          rows
            ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Kind</th><th>Status</th><th>Prio</th><th>Payload</th><th>Created</th><th>Error</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
            : `<div class="empty-state">Queue is empty.</div>`
        }
      </div>

      <div class="card">
        <div class="card-header"><div class="card-title">Recent SSE Event Stream</div></div>
        <div class="event-log" id="sse-event-log">${eventsHtml || `<span class="muted">Waiting for live SSE events...</span>`}</div>
      </div>
    </div>
  `;

  const kindSel = document.getElementById("job-kind");
  const scSel = document.getElementById("job-scenario");
  const autoWrap = document.getElementById("job-autocompare-wrap");
  const cmpWrap = document.getElementById("job-compare-wrap");

  const syncKindControls = () => {
    const k = kindSel.value;
    scSel.classList.toggle("hidden", !["viblivion_run", "retail_capture"].includes(k));
    autoWrap.classList.toggle("hidden", k !== "viblivion_run");
    cmpWrap.classList.toggle("hidden", k !== "compare_runs");
  };
  kindSel?.addEventListener("change", syncKindControls);
  syncKindControls();

  document.getElementById("job-submit")?.addEventListener("click", async () => {
    const kind = kindSel.value;
    let payload = {};
    if (kind === "retail_capture") {
      payload = { scenario: scSel.value };
    } else if (kind === "viblivion_run") {
      payload = {
        scenario: scSel.value,
        auto_compare: Boolean(document.getElementById("job-autocompare")?.checked),
      };
    } else if (kind === "compare_runs") {
      payload = {
        baseline_run_id: Number(document.getElementById("job-base-id")?.value),
        candidate_run_id: Number(document.getElementById("job-cand-id")?.value),
      };
    }
    const res = await apiPost("/api/jobs", { kind, payload, priority: 60 });
    showToast(`Queued job #${res.job_id} (${kind})`, "ok");
    renderLive(root);
  });

  root.querySelectorAll(".btn-cancel").forEach((b) =>
    b.addEventListener("click", async () => {
      await apiPost(`/api/jobs/${b.dataset.id}/cancel`);
      showToast(`Cancelled job #${b.dataset.id}`, "warn");
      renderLive(root);
    })
  );
}
