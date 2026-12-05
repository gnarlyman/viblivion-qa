import {
  apiGet,
  apiPost,
  badge,
  buildRunSettingsPayload,
  esc,
  fmtTime,
  parseIniOverridesText,
  showToast,
  workerBadge,
} from "../api.js";

const liveState = {
  scenario: "s_look_around",
  buildId: "",
  mode: "ab_smart",
  lock60Fps: false,
  useShim: false,
  iniOverridesText: "",
  settingsOpen: false,
  advOpen: false,
  releaseTag: "v0.0.2",
  gitRef: "HEAD",
  rediffBaseId: "",
  rediffCandId: "",
};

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
  const [activeResp, scResp, buildsResp, runsResp] = await Promise.all([
    apiGet("/api/active"),
    apiGet("/api/scenarios?status=confirmed"),
    apiGet("/api/builds?limit=50"),
    apiGet("/api/runs?limit=80"),
  ]);
  const activeRuns = activeResp.active_runs || [];
  const jobs = activeResp.jobs || [];
  const worker = activeResp.worker || null;
  const scenarios = scResp.scenarios || [];
  const readyBuilds = (buildsResp.builds || []).filter(
    (b) => b.engine_kind === "viblivion" && b.status === "ready"
  );
  const runs = runsResp.runs || [];

  if (scenarios.length && !scenarios.some((s) => s.name === liveState.scenario)) {
    liveState.scenario = scenarios[0].name;
  }
  if (liveState.buildId && !readyBuilds.some((b) => String(b.id) === String(liveState.buildId))) {
    liveState.buildId = "";
  }
  const retailRuns = runs.filter((r) => r.engine_kind === "retail");
  const vibRuns = runs.filter((r) => r.engine_kind === "viblivion");
  if (!liveState.rediffBaseId && retailRuns[0]) {
    liveState.rediffBaseId = String(retailRuns[0].id);
  } else if (liveState.rediffBaseId && !retailRuns.some((r) => String(r.id) === String(liveState.rediffBaseId))) {
    liveState.rediffBaseId = retailRuns[0] ? String(retailRuns[0].id) : "";
  }
  if (!liveState.rediffCandId && vibRuns[0]) {
    liveState.rediffCandId = String(vibRuns[0].id);
  } else if (liveState.rediffCandId && !vibRuns.some((r) => String(r.id) === String(liveState.rediffCandId))) {
    liveState.rediffCandId = vibRuns[0] ? String(vibRuns[0].id) : "";
  }

  const scOpts = scenarios
    .map(
      (s) =>
        `<option value="${esc(s.name)}" ${s.name === liveState.scenario ? "selected" : ""}>${esc(
          s.name
        )} (${esc(s.subsystem)})</option>`
    )
    .join("");

  const buildOpts = [
    `<option value="">Auto (Latest Ready${readyBuilds[0] ? ` · #${readyBuilds[0].id} ${esc(readyBuilds[0].label)}` : ""})</option>`,
    ...readyBuilds.map(
      (b) =>
        `<option value="${b.id}" ${String(liveState.buildId) === String(b.id) ? "selected" : ""}>#${
          b.id
        } · ${esc(b.label || b.branch || "viblivion")}</option>`
    ),
  ].join("");

  const engineRunOpts = (list, selectedId) =>
    list
      .map(
        (r) =>
          `<option value="${r.id}" ${String(r.id) === String(selectedId) ? "selected" : ""}>#${
            r.id
          } · ${esc(r.scenario_name)} (${esc(r.status)})</option>`
      )
      .join("");

  const runningJob = jobs.find((j) => j.status === "running");
  const stageBanner = runningJob
    ? `<div class="stage-banner">
         <div>
           ${badge("running", runningJob.kind)}
           <strong class="mono" style="margin-left:6px;">Job #${runningJob.id}</strong>
           ${runningJob.payload?.scenario ? `<span class="mono" style="margin-left:6px;">(${esc(runningJob.payload.scenario)})</span>` : ""}
           ${worker?.phase ? `<span class="badge badge-intentional" style="margin-left:8px;">Stage: ${esc(worker.phase)}</span>` : ""}
         </div>
         <button class="btn btn-sm btn-cancel" data-id="${runningJob.id}">Cancel Running Job</button>
       </div>`
    : "";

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

  const parsedLiveIni = parseIniOverridesText(liveState.iniOverridesText);
  const liveIniSummaryBadge = parsedLiveIni.error
    ? "Invalid syntax"
    : parsedLiveIni.count > 0
      ? `${parsedLiveIni.count} custom override(s)`
      : "Defaults";

  root.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div class="toolbar">
          <div class="card-title">Live Active Runs (${activeRuns.length})</div>
          ${workerBadge(worker)}
        </div>
        <span class="muted" style="font-size:12px;">Streams frame progress and PNG screenshots via SSE in real time</span>
      </div>
      ${stageBanner}
      ${
        activeRuns.length
          ? `<div class="live-grid">${activeRuns.map(renderLiveRunCard).join("")}</div>`
          : `<div class="empty-state">No game instances currently running. Use <strong>Run Live Test</strong> below to launch Retail and/or viblivion.</div>`
      }
    </div>

    <div class="card launcher-card">
      <div class="card-header">
        <div>
          <div class="card-title">Run Live Test (Launches Real Game Binaries)</div>
          <div class="muted" style="font-size:12px;">Serialized safely through the background worker so GPU runs never collide</div>
        </div>
        <span class="pill-info">Real Engine Execution</span>
      </div>
      <div class="launcher-grid">
        <div class="field-col">
          <label class="field-label" for="live-sc">Scenario</label>
          <select id="live-sc" class="select mono">${scOpts}</select>
        </div>
        <div class="field-col">
          <label class="field-label" for="live-build">Target viblivion Build</label>
          <select id="live-build" class="select mono">${buildOpts}</select>
        </div>
        <div class="field-col">
          <label class="field-label" for="live-mode">Test Execution Mode</label>
          <select id="live-mode" class="select">
            <option value="ab_smart" ${liveState.mode === "ab_smart" ? "selected" : ""}>Full A/B Test (Auto Retail if missing/stale + viblivion + diff)</option>
            <option value="ab_fresh" ${liveState.mode === "ab_fresh" ? "selected" : ""}>Fresh Both Engines (Re-capture Retail + run viblivion + diff)</option>
            <option value="vib_only" ${liveState.mode === "vib_only" ? "selected" : ""}>viblivion 64-bit Only (+ auto-diff vs latest Retail)</option>
            <option value="retail_only" ${liveState.mode === "retail_only" ? "selected" : ""}>Capture Retail 32-bit Golden Only</option>
          </select>
        </div>
        <div class="field-col" style="align-self:end;display:flex;flex-direction:row;gap:8px;flex-wrap:wrap;">
          <label class="toggle-pill" title="Cap viblivion Display:iMaxFPS to 60 (unchecked = default unlocked FPS)">
            <input id="live-lock60" type="checkbox" ${liveState.lock60Fps ? "checked" : ""} ${liveState.mode === "retail_only" || liveState.useShim ? "disabled" : ""}>
            <span>Lock 60 FPS</span>
          </label>
          <label class="toggle-pill" title="Tier-2 SDL2 proxy shim: virtual fixed 60 Hz clock + raw input replay">
            <input id="live-shim" type="checkbox" ${liveState.useShim ? "checked" : ""} ${liveState.mode === "retail_only" ? "disabled" : ""}>
            <span>Shim 60Hz</span>
          </label>
        </div>
        <div class="field-col">
          <button id="live-start-btn" class="btn btn-primary" style="height:36px;">&#9654; Start Live Test</button>
        </div>
      </div>

      <details id="live-ini-details" class="ini-override-details" ${liveState.settingsOpen ? "open" : ""}>
        <summary>
          <span>INI Overrides (Defaults unless set)</span>
          <span id="live-ini-badge" class="badge badge-muted">${esc(liveIniSummaryBadge)}</span>
        </summary>
        <div style="display:flex;flex-direction:column;gap:8px;margin-top:10px;">
          <textarea
            id="live-ini-text"
            class="textarea ini-textarea"
            rows="3"
            placeholder="Optional Section:Key=Value overrides (one per line, e.g. BlurShaderHDR:bDoHighDynamicRange=0). Leave blank for defaults."
          >${esc(liveState.iniOverridesText)}</textarea>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
            <span id="live-ini-status" class="mono muted" style="font-size:11.5px;">${esc(
              parsedLiveIni.error || (parsedLiveIni.count > 0 ? `${parsedLiveIni.count} override(s) active` : "Using pinned sandbox defaults")
            )}</span>
            <button id="live-ini-reset" type="button" class="btn btn-sm btn-ghost">Reset to Defaults</button>
          </div>
        </div>
      </details>
    </div>

    <details class="card details-box" id="live-adv-details" ${liveState.advOpen ? "open" : ""}>
      <summary>
        <span>Maintenance &amp; Re-Diff Tools (Advanced)</span>
        <span class="badge badge-muted">Re-diff stored captures · Build/Fetch binaries · Doctor</span>
      </summary>
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-2);">
          <div class="toolbar" style="justify-content:space-between;margin-bottom:10px;">
            <strong>Re-diff Stored Captures</strong>
            <span class="badge badge-muted">No game launch</span>
          </div>
          <div class="launcher-grid">
            <div class="field-col">
              <label class="field-label" for="rediff-base">Left · Retail 32-bit Run (Stored)</label>
              <select id="rediff-base" class="select mono">${engineRunOpts(retailRuns, liveState.rediffBaseId) || `<option value="">No retail runs</option>`}</select>
            </div>
            <div class="field-col">
              <label class="field-label" for="rediff-cand">Right · viblivion 64-bit Run (Stored)</label>
              <select id="rediff-cand" class="select mono">${engineRunOpts(vibRuns, liveState.rediffCandId) || `<option value="">No viblivion runs</option>`}</select>
            </div>
            <div class="field-col">
              <button id="rediff-submit" class="btn" ${retailRuns.length && vibRuns.length ? "" : "disabled"}>Compute Diff Only</button>
            </div>
          </div>
        </div>

        <div class="toolbar" style="justify-content:space-between;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-2);">
          <div class="toolbar">
            <input id="maint-tag" class="input mono" style="width:120px;" value="${esc(liveState.releaseTag)}" placeholder="v0.0.2">
            <button id="maint-fetch-btn" class="btn btn-sm">Fetch Release</button>
            <input id="maint-ref" class="input mono" style="width:140px;" value="${esc(liveState.gitRef)}" placeholder="HEAD / branch">
            <button id="maint-build-btn" class="btn btn-sm">Build Local Git Ref</button>
          </div>
          <button id="maint-doctor-btn" class="btn btn-sm btn-ghost">Enqueue Doctor Preflight</button>
        </div>
      </div>
    </details>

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

  const syncLiveIniUi = () => {
    const p = parseIniOverridesText(liveState.iniOverridesText);
    const bdg = document.getElementById("live-ini-badge");
    const st = document.getElementById("live-ini-status");
    if (bdg) {
      bdg.textContent = p.error
        ? "Invalid syntax"
        : p.count > 0
          ? `${p.count} custom override(s)`
          : "Defaults";
    }
    if (st) {
      st.textContent = p.error || (p.count > 0 ? `${p.count} override(s) active` : "Using pinned sandbox defaults");
      st.style.color = p.error ? "var(--coral)" : "";
    }
  };

  document.getElementById("live-sc")?.addEventListener("change", (e) => {
    liveState.scenario = e.target.value;
  });
  document.getElementById("live-build")?.addEventListener("change", (e) => {
    liveState.buildId = e.target.value;
  });
  document.getElementById("live-mode")?.addEventListener("change", (e) => {
    liveState.mode = e.target.value;
    const isRetail = liveState.mode === "retail_only";
    const cb = document.getElementById("live-lock60");
    if (cb) cb.disabled = isRetail || liveState.useShim;
    const cbShim = document.getElementById("live-shim");
    if (cbShim) cbShim.disabled = isRetail;
  });
  document.getElementById("live-lock60")?.addEventListener("change", (e) => {
    liveState.lock60Fps = Boolean(e.target.checked);
  });
  document.getElementById("live-shim")?.addEventListener("change", (e) => {
    liveState.useShim = Boolean(e.target.checked);
    const cb = document.getElementById("live-lock60");
    if (cb) {
      if (liveState.useShim) {
        liveState.lock60Fps = false;
        cb.checked = false;
      }
      cb.disabled = liveState.mode === "retail_only" || liveState.useShim;
    }
  });
  document.getElementById("live-ini-details")?.addEventListener("toggle", (e) => {
    liveState.settingsOpen = Boolean(e.currentTarget.open);
  });
  document.getElementById("live-ini-text")?.addEventListener("input", (e) => {
    liveState.iniOverridesText = e.target.value;
    syncLiveIniUi();
  });
  document.getElementById("live-ini-reset")?.addEventListener("click", () => {
    liveState.lock60Fps = false;
    liveState.useShim = false;
    liveState.iniOverridesText = "";
    const cb = document.getElementById("live-lock60");
    if (cb) {
      cb.checked = false;
      cb.disabled = liveState.mode === "retail_only";
    }
    const cbShim = document.getElementById("live-shim");
    if (cbShim) cbShim.checked = false;
    const ta = document.getElementById("live-ini-text");
    if (ta) ta.value = "";
    syncLiveIniUi();
  });
  document.getElementById("live-adv-details")?.addEventListener("toggle", (e) => {
    liveState.advOpen = Boolean(e.currentTarget.open);
  });
  document.getElementById("rediff-base")?.addEventListener("change", (e) => {
    liveState.rediffBaseId = e.target.value;
  });
  document.getElementById("rediff-cand")?.addEventListener("change", (e) => {
    liveState.rediffCandId = e.target.value;
  });
  document.getElementById("maint-tag")?.addEventListener("input", (e) => {
    liveState.releaseTag = e.target.value;
  });
  document.getElementById("maint-ref")?.addEventListener("input", (e) => {
    liveState.gitRef = e.target.value;
  });

  document.getElementById("live-start-btn")?.addEventListener("click", async (e) => {
    const isRetailOnly = liveState.mode === "retail_only";
    const built = buildRunSettingsPayload({
      lock60: liveState.lock60Fps,
      useShim: liveState.useShim,
      iniText: liveState.iniOverridesText,
      includeFps: !isRetailOnly,
    });
    if (built.error) {
      showToast(`Invalid INI override: ${built.error}`, "fail");
      return;
    }
    const btn = e.currentTarget;
    btn.disabled = true;
    const scName = liveState.scenario;
    const buildId = liveState.buildId ? Number(liveState.buildId) : null;
    let kind = "scenario_ab_test";
    let payload = { scenario: scName, build_id: buildId, refresh_retail: false, ...built.patch };
    if (liveState.mode === "ab_fresh") {
      kind = "scenario_ab_test";
      payload = { scenario: scName, build_id: buildId, refresh_retail: true, ...built.patch };
    } else if (liveState.mode === "vib_only") {
      kind = "viblivion_run";
      payload = { scenario: scName, build_id: buildId, auto_compare: true, ...built.patch };
    } else if (isRetailOnly) {
      kind = "retail_capture";
      payload = { scenario: scName, ...built.patch };
    }
    try {
      const res = await apiPost("/api/jobs", { kind, payload, priority: 75 });
      showToast(`Queued live test #${res.job_id} (${kind}: ${scName}${built.patch.harness_mode === "shim" ? " · Shim 60Hz" : built.patch.parity_fps === 60 ? " · 60 FPS" : ""})`, "ok");
      renderLive(root);
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("rediff-submit")?.addEventListener("click", async () => {
    const res = await apiPost("/api/jobs", {
      kind: "compare_runs",
      payload: {
        baseline_run_id: Number(liveState.rediffBaseId),
        candidate_run_id: Number(liveState.rediffCandId),
      },
      priority: 50,
    });
    showToast(`Queued stored-capture diff #${res.job_id} (no game launched)`, "info");
    renderLive(root);
  });

  document.getElementById("maint-fetch-btn")?.addEventListener("click", async () => {
    const tag = (liveState.releaseTag || "v0.0.2").trim();
    const res = await apiPost("/api/jobs", { kind: "fetch_release", payload: { tag }, priority: 60 });
    showToast(`Queued release fetch #${res.job_id} (${tag})`, "ok");
    renderLive(root);
  });

  document.getElementById("maint-build-btn")?.addEventListener("click", async () => {
    const ref = (liveState.gitRef || "HEAD").trim();
    const res = await apiPost("/api/jobs", { kind: "viblivion_build", payload: { ref }, priority: 60 });
    showToast(`Queued local worktree build #${res.job_id} (${ref})`, "ok");
    renderLive(root);
  });

  document.getElementById("maint-doctor-btn")?.addEventListener("click", async () => {
    const res = await apiPost("/api/jobs", { kind: "doctor", payload: {}, priority: 50 });
    showToast(`Queued Doctor preflight #${res.job_id}`, "info");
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
