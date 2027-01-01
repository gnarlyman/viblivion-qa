/** Queue: batch progress, what is running right now, ordered queue, history, and launch tools. */
import {
  activityHistory,
  directRuns,
  apiGet,
  apiPost,
  badge,
  bindRunSettings,
  cardHead,
  emptyState,
  engineTag,
  enqueueJob,
  esc,
  fmtDuration,
  fmtRelative,
  fmtTime,
  jobKindLabel,
  jobSummary,
  fpsText,
  liveRunCardHtml,
  runRealFps,
  pageHeader,
  patchLiveRunCard,
  progressBar,
  reconcileRunBuild,
  runSettingsHtml,
  runSettingsPatch,
  setRunSettingsFpsDisabled,
  showToast,
  statTile,
  workerBadge,
} from "../api.js";

const RS_IDS = {
  build: "live-build",
  lock60: "live-lock60",
  shim: "live-shim",
  iniToggle: "live-ini-toggle",
  iniPanel: "live-ini-panel",
  iniText: "live-ini-text",
  iniStatus: "live-ini-status",
  iniReset: "live-ini-reset",
};

const liveState = {
  scenario: "",
  mode: "ab_smart",
  historyFilter: "all", // all | failed
  rediffBaseId: "",
  rediffCandId: "",
};

const MODES = [
  ["ab_smart", "A/B test (Retail if missing/stale + viblivion + diff)"],
  ["ab_fresh", "A/B test with fresh Retail golden"],
  ["vib_only", "viblivion only (+ diff vs latest Retail)"],
  ["retail_only", "Retail golden only"],
];

export function patchLiveProgress(p) {
  return patchLiveRunCard("live", p);
}

function eventLogHtml() {
  const items = window.__vibqaEvents || [];
  if (!items.length) return `<div class="muted">Waiting for events…</div>`;
  return items
    .map((ev) => {
      const p = ev.payload || {};
      const bits = [];
      if (p.job_id) bits.push(`job #${p.job_id}`);
      if (p.run_id) bits.push(`run #${p.run_id}`);
      if (p.scenario || p.scenario_name) bits.push(p.scenario || p.scenario_name);
      if (p.stage || p.phase) bits.push(p.stage || p.phase);
      if (p.frame !== undefined) bits.push(`f${p.frame}/${p.exit_frame ?? "?"}`);
      if (p.status) bits.push(p.status);
      return `<div class="event-row"><span class="muted">${esc(ev.at)}</span><strong>${esc(ev.topic)}</strong><span title="${esc(
        JSON.stringify(p)
      )}">${esc(bits.join(" · "))}</span></div>`;
    })
    .join("");
}

export function patchLiveEvents() {
  const box = document.getElementById("sse-event-log");
  if (box) box.innerHTML = eventLogHtml();
}

/** "Batch" = every job from the oldest still-open job onward; gives a meaningful progress bar. */
function batchStats(jobs) {
  const open = jobs.filter((j) => j.status === "queued" || j.status === "running");
  if (!open.length) return null;
  const firstOpen = Math.min(...open.map((j) => Number(j.id)));
  const batch = jobs.filter((j) => Number(j.id) >= firstOpen);
  const done = batch.filter((j) => j.status === "done").length;
  const failed = batch.filter((j) => j.status === "failed").length;
  const cancelled = batch.filter((j) => j.status === "cancelled").length;
  const finished = done + failed + cancelled;
  const durations = batch
    .filter((j) => j.started_at && j.finished_at && j.status === "done")
    .map((j) => (new Date(j.finished_at) - new Date(j.started_at)) / 1000)
    .filter((s) => s > 0);
  const avg = durations.length ? durations.reduce((a, b) => a + b, 0) / durations.length : null;
  const remaining = batch.length - finished;
  return { total: batch.length, done, failed, cancelled, finished, remaining, avg, eta: avg ? avg * remaining : null };
}

function fmtSecs(s) {
  if (s === null || s === undefined) return "—";
  const m = Math.round(s / 60);
  if (m < 1) return `${Math.round(s)}s`;
  if (m < 60) return `${m}m`;
  return `${Math.floor(m / 60)}h ${m % 60}m`;
}

export async function renderLive(root) {
  const [activeResp, jobsResp, cmpResp, scResp, buildsResp, retailResp, batchResp, vibResp] = await Promise.all([
    apiGet("/api/active"),
    apiGet("/api/jobs?limit=400"),
    apiGet("/api/comparisons?running_only=true"),
    apiGet("/api/scenarios?status=confirmed&choices=true"),
    apiGet("/api/builds?compact=true&limit=50"),
    // Separate fetch: the newest 200 runs are often all viblivion, which left the re-diff form with no Retail runs.
    apiGet("/api/runs?compact=true&engine_kind=retail&limit=200"),
    apiGet("/api/batches?limit=12&hours=24").catch(() => ({ batches: [], counts: null })),
    apiGet("/api/runs?compact=true&engine_kind=viblivion&limit=500"),
  ]);
  const activeRuns = activeResp.active_runs || [];
  const worker = activeResp.worker || null;
  const jobs = jobsResp.jobs || [];
  const runningItems = cmpResp.running || [];
  const scenarios = scResp.scenarios || [];
  const readyBuilds = (buildsResp.builds || []).filter((b) => b.engine_kind === "viblivion" && b.status === "ready");
  const batches = batchResp.batches || [];
  const counts = batchResp.counts || null;
  reconcileRunBuild(readyBuilds);

  if (!liveState.scenario || !scenarios.some((s) => s.name === liveState.scenario)) {
    liveState.scenario = scenarios[0]?.name || "";
  }
  const retailRuns = retailResp.runs || [];
  const vibRuns = vibResp.runs || [];
  const runs = [...retailRuns, ...vibRuns].sort((a, b) => Number(b.id) - Number(a.id)).slice(0, 200);
  if (!retailRuns.some((r) => String(r.id) === String(liveState.rediffBaseId))) {
    liveState.rediffBaseId = retailRuns[0] ? String(retailRuns[0].id) : "";
  }
  const vibRunsForBase = (baseId) => {
    const base = retailRuns.find((r) => String(r.id) === String(baseId));
    return base ? vibRuns.filter((r) => r.scenario_name === base.scenario_name) : vibRuns;
  };
  const activeVibRuns = vibRunsForBase(liveState.rediffBaseId);
  if (!activeVibRuns.some((r) => String(r.id) === String(liveState.rediffCandId))) {
    liveState.rediffCandId = activeVibRuns[0] ? String(activeVibRuns[0].id) : "";
  }

  const runningJobs = jobs.filter((j) => j.status === "running");
  const queued = jobs
    .filter((j) => j.status === "queued")
    .sort((a, b) => Number(b.priority) - Number(a.priority) || Number(a.id) - Number(b.id));
  const isFailed = (e) => !["done", "cancelled"].includes(e.status);
  const allHistory = activityHistory(jobs, runs);
  const history = allHistory.filter((e) => liveState.historyFilter !== "failed" || isFailed(e));
  // Runs started outside the queue (CLI / sweep / other agents) that are executing right now.
  const directActive = directRuns(activeRuns, runningJobs);
  const batch = batchStats(jobs);

  // ---- Batch progress ----
  const batchHtml = batch
    ? `
      <section class="card batch-card">
        <div class="batch-head">
          <div>
            <div class="batch-title">Current batch</div>
            <div class="batch-nums mono"><strong>${batch.finished}</strong> / ${batch.total} finished
              ${batch.failed ? `· <span class="text-danger">${batch.failed} failed</span>` : ""}
              ${batch.cancelled ? `· ${batch.cancelled} cancelled` : ""}</div>
          </div>
          <div class="batch-eta">
            <div class="stat-label">Est. remaining</div>
            <div class="mono">${fmtSecs(batch.eta)}</div>
            <div class="muted small">avg ${fmtSecs(batch.avg)} / job</div>
          </div>
        </div>
        ${progressBar((100 * batch.finished) / Math.max(1, batch.total), { live: true })}
      </section>`
    : "";

  // ---- CLI batches (vibqa sweep / compare-builds run outside the job queue) ----
  const openBatches = batches.filter((b) => b.status === "running" || b.status === "stalled");
  const recentBatches = batches.filter((b) => !openBatches.includes(b)).slice(0, 5);
  const batchParams = (b) => {
    const p = b.params || {};
    const bits = [];
    if (p.parallel_viblivion) bits.push(`${p.parallel_retail ?? "?"} Retail / ${p.parallel_viblivion} vib / ${p.parallel_compare ?? "?"} compare`);
    if (p.parallel) bits.push(`${p.parallel} parallel`);
    if (p.weather_sync) bits.push("weather sync");
    if (p.missing_retail) bits.push(`${p.missing_retail} new Retail`);
    if (p.resumed) bits.push(`${p.resumed} resumed`);
    if (p.runs_needed !== undefined) bits.push(`${p.runs_needed} runs needed`);
    return bits.join(" · ");
  };
  const openBatchHtml = (b) => {
    const fin = Number(b.done) + Number(b.failed);
    const total = Math.max(fin, Number(b.total) || 0);
    const elapsed = (Date.now() - Date.parse(b.started_at)) / 1000;
    const eta = fin > 0 && total > fin ? (elapsed / fin) * (total - fin) : null;
    const stalled = b.status === "stalled";
    return `
      <div class="batch-item ${stalled ? "is-stalled" : ""}">
        <div class="batch-head">
          <div>
            <div class="batch-title">${stalled ? badge("failed", "stalled") : `<span class="pulse-dot"></span>`} ${esc(b.label || b.kind)}
              <span class="muted small mono">batch #${b.id} · pid ${b.pid ?? "?"}</span></div>
            <div class="batch-nums mono"><strong>${fin}</strong> / ${total} finished
              ${Number(b.failed) ? `· <span class="text-danger">${b.failed} failed</span>` : ""}
              ${b.last_item ? `<span class="muted">· last: ${esc(b.last_item)}</span>` : ""}</div>
            <div class="muted small">${esc(batchParams(b))}</div>
          </div>
          <div class="batch-eta">
            <div class="stat-label">${stalled ? "No heartbeat" : "Est. remaining"}</div>
            <div class="mono">${stalled ? esc(fmtRelative(b.updated_at)) : fmtSecs(eta)}</div>
            <div class="muted small">running ${fmtSecs(elapsed)}</div>
          </div>
        </div>
        ${progressBar((100 * fin) / Math.max(1, total), { live: !stalled })}
      </div>`;
  };
  const cliBatchHtml =
    openBatches.length || recentBatches.length
      ? `
      <section class="card batch-card">
        ${cardHead(`Batches <span class="count">${openBatches.length} running</span>`, {
          sub: "vibqa sweep and compare-builds, which run outside the job queue",
        })}
        ${openBatches.map(openBatchHtml).join("")}
        ${
          recentBatches.length
            ? `<div class="table-wrap"><table class="data-table">
                 <thead><tr><th>Status</th><th>Batch</th><th class="num">Finished</th><th class="num">Failed</th><th>Settings</th><th>Duration</th><th>Ended</th></tr></thead>
                 <tbody>${recentBatches
                   .map(
                     (b) => `<tr class="${b.status === "done" ? "" : "is-bad"}">
                       <td>${badge(b.status === "done" ? "done" : "failed", b.status)}</td>
                       <td>${esc(b.label || b.kind)} <span class="muted small mono">#${b.id}</span></td>
                       <td class="mono num">${Number(b.done) + Number(b.failed)} / ${b.total}</td>
                       <td class="mono num ${Number(b.failed) ? "text-danger" : ""}">${b.failed}</td>
                       <td class="muted small">${esc(batchParams(b))}</td>
                       <td class="mono">${esc(fmtDuration(b.started_at, b.finished_at))}</td>
                       <td class="muted" title="${esc(fmtTime(b.finished_at))}">${esc(fmtRelative(b.finished_at))}</td>
                     </tr>`
                   )
                   .join("")}</tbody></table></div>`
            : ""
        }
      </section>`
      : "";

  // ---- Now running ----
  const nowRunningHtml = runningJobs.length
    ? runningJobs
        .map((j) => {
          const item = runningItems.find((r) => r.job_id === j.id);
          const jobRuns = activeRuns.filter((r) => !j.payload?.scenario || r.scenario_name === j.payload.scenario);
          return `
            <div class="now-job">
              <div class="now-job-head">
                <span class="pulse-dot"></span>
                <strong>${esc(jobKindLabel(j.kind))}</strong>
                <span class="mono">job #${j.id}</span>
                ${j.payload?.scenario ? `<a class="mono" href="#compare?scenario=${encodeURIComponent(j.payload.scenario)}">${esc(j.payload.scenario)}</a>` : ""}
                ${item?.phase || worker?.phase ? badge("running", item?.phase || worker?.phase) : ""}
                ${item?.active_engine ? engineTag(item.active_engine, item.active_run_id) : ""}
                <span class="muted">${esc(jobSummary(j))}</span>
                <span class="spacer"></span>
                <span class="muted mono">${esc(fmtDuration(j.started_at))}</span>
                <button class="btn btn-sm btn-danger-ghost btn-cancel" data-id="${j.id}">Cancel</button>
              </div>
              ${jobRuns.length ? `<div class="live-grid">${jobRuns.map((r) => liveRunCardHtml(r, "live")).join("")}</div>` : ""}
            </div>`;
        })
        .join("") +
      (directActive.length
        ? `<div class="now-job">
             <div class="now-job-head"><span class="pulse-dot"></span><strong>Direct runs</strong>
               <span class="muted">started outside the queue (CLI / sweep)</span></div>
             <div class="live-grid">${directActive.map((r) => liveRunCardHtml(r, "live")).join("")}</div>
           </div>`
        : "")
    : activeRuns.length
      ? `<div class="live-grid">${activeRuns.map((r) => liveRunCardHtml(r, "live")).join("")}</div>`
      : emptyState("Nothing running", worker?.online ? "The worker is idle." : "The worker is offline. Start it with <code>vibqa worker</code>.");

  // ---- Queued ----
  const queuedHtml = queued.length
    ? `<div class="table-wrap"><table class="data-table">
         <thead><tr><th>#</th><th>Job</th><th>Kind</th><th>Details</th><th class="num">Prio</th><th>Queued</th><th></th></tr></thead>
         <tbody>${queued
           .map(
             (j, i) => `
             <tr>
               <td class="mono muted">${i + 1}</td>
               <td class="mono">#${j.id}</td>
               <td>${esc(jobKindLabel(j.kind))}</td>
               <td class="mono">${esc(jobSummary(j))}</td>
               <td class="mono num">${j.priority}</td>
               <td class="muted" title="${esc(fmtTime(j.created_at))}">${esc(fmtRelative(j.created_at))}</td>
               <td class="row-actions"><button class="btn btn-sm btn-ghost btn-cancel" data-id="${j.id}">Cancel</button></td>
             </tr>`
           )
           .join("")}</tbody></table></div>`
    : emptyState("Queue is empty");

  // ---- History: queue jobs + direct runs in one timeline ----
  const historyRow = (e) => {
    const scLink = e.scenario
      ? `<a class="mono" href="#compare?scenario=${encodeURIComponent(e.scenario)}">${esc(e.scenario)}</a>`
      : "";
    if (e.type === "job") {
      const j = e.job;
      const extraDetail = scLink && jobSummary(j) !== e.scenario ? jobSummary(j).replace(e.scenario, "").replace(/^\s*·\s*/, "") : "";
      return `
        <tr class="${j.status === "failed" ? "is-bad" : ""}">
          <td>${badge(j.status)}</td>
          <td class="mono">job #${j.id}</td>
          <td>${esc(jobKindLabel(j.kind))}</td>
          <td class="mono wrap-cell">${scLink || esc(jobSummary(j))}${extraDetail ? ` <span class="muted">· ${esc(extraDetail)}</span>` : ""}</td>
          <td class="mono">${esc(fmtDuration(j.started_at, j.finished_at))}</td>
          <td class="muted" title="${esc(fmtTime(j.finished_at))}">${esc(fmtRelative(j.finished_at))}</td>
          <td class="mono wrap-cell text-danger small">${esc(j.error || "")}</td>
        </tr>`;
    }
    const r = e.run;
    const bad = isFailed(e);
    return `
      <tr class="${bad ? "is-bad" : ""}">
        <td>${badge(e.status, r.status === "ok" ? "done" : undefined)}</td>
        <td>${engineTag(r.engine_kind, r.id)}</td>
        <td>Direct run</td>
        <td class="mono wrap-cell">${scLink}${r.frames_run ? ` <span class="muted">· ${Number(r.frames_run)} frames</span>` : ""}${
          fpsText(r.status === "running" ? r.summary?.fps : runRealFps(r)) ? ` <span class="muted">· ${esc(fpsText(r.status === "running" ? r.summary?.fps : runRealFps(r)))}</span>` : ""
        }</td>
        <td class="mono">${esc(fmtDuration(r.started_at, r.finished_at))}</td>
        <td class="muted" title="${esc(fmtTime(r.finished_at))}">${esc(fmtRelative(r.finished_at))}</td>
        <td class="mono wrap-cell text-danger small">${esc(r.stuck_warning || (bad && r.exit_code ? `exit ${r.exit_code}` : ""))}</td>
      </tr>`;
  };
  const historyHtml = history.length
    ? `<div class="table-wrap is-scroll"><table class="data-table">
         <thead><tr><th>Status</th><th>Job / run</th><th>Kind</th><th>Scenario</th><th>Duration</th><th>Finished</th><th>Error</th></tr></thead>
         <tbody>${history.slice(0, 200).map(historyRow).join("")}</tbody></table></div>`
    : emptyState(liveState.historyFilter === "failed" ? "Nothing failed" : "Nothing has finished yet");

  const scOpts = scenarios
    .map(
      (s) =>
        `<option value="${esc(s.name)}" ${s.name === liveState.scenario ? "selected" : ""}>${esc(s.name)} · ${esc(s.subsystem)}</option>`
    )
    .join("");
  const runOpts = (list, selectedId) =>
    list
      .map(
        (r) =>
          `<option value="${r.id}" ${String(r.id) === String(selectedId) ? "selected" : ""}>#${r.id} · ${esc(r.scenario_name)} (${esc(
            r.status
          )})</option>`
      )
      .join("");

  root.innerHTML = `
    ${pageHeader({
      title: "Queue",
      subtitle: "Progress of CLI batches, queued jobs and running games. Each worker process runs one job at a time, highest priority first.",
      actions: workerBadge(worker),
    })}

    <section class="stat-row">
      ${statTile("Running", String(runningJobs.length + directActive.length),
        [openBatches.length ? `${openBatches.length} batch${openBatches.length === 1 ? "" : "es"}` : "", runningJobs.length ? `${runningJobs.length} job${runningJobs.length === 1 ? "" : "s"}` : "", directActive.length ? `${directActive.length} game${directActive.length === 1 ? "" : "s"}` : "", worker?.phase ? esc(worker.phase) : ""].filter(Boolean).join(" · "), {
        color: runningJobs.length + directActive.length ? "var(--accent)" : "",
      })}
      ${statTile("Queued", String(queued.length), queued[0] ? `next: ${esc(queued[0].payload?.scenario || jobKindLabel(queued[0].kind))}` : "")}
      ${
        counts
          ? statTile("Finished · 24h", String(counts.runs_ok), `runs: ${counts.runs_by_engine?.retail?.ok || 0} Retail · ${counts.runs_by_engine?.viblivion?.ok || 0} viblivion · ${counts.comparisons} comparisons`)
          : statTile("Finished", "—", "counts unavailable")
      }
      ${
        counts
          ? statTile("Failed · 24h", String(counts.runs_failed + Number(counts.jobs?.failed || 0)), `${counts.runs_failed} run${counts.runs_failed === 1 ? "" : "s"} · ${Number(counts.jobs?.failed || 0)} job${Number(counts.jobs?.failed || 0) === 1 ? "" : "s"}`, {
              color: counts.runs_failed + Number(counts.jobs?.failed || 0) ? "var(--coral)" : "",
            })
          : ""
      }
    </section>

    ${cliBatchHtml}
    ${batchHtml}

    <div class="split-layout">
      <div class="split-main">
        <section class="card">
          ${cardHead("Now running")}
          ${nowRunningHtml}
        </section>

        <section class="card">
          ${cardHead(`Up next <span class="count">${queued.length}</span>`, { sub: "Execution order: priority, then oldest first" })}
          ${queuedHtml}
        </section>

        <section class="card">
          ${cardHead("History", {
            actions: `<div class="segmented" id="hist-filter">
              <button type="button" data-h="all" class="${liveState.historyFilter === "all" ? "active" : ""}">All</button>
              <button type="button" data-h="failed" class="${liveState.historyFilter === "failed" ? "active" : ""}">Failed</button>
            </div>`,
          })}
          ${historyHtml}
        </section>
      </div>

      <aside class="split-side">
        <section class="card">
          ${cardHead("Launch a run")}
          <div class="form-stack">
            <label class="field">
              <span class="field-label">Scenario</span>
              <select id="live-sc" class="select mono">${scOpts}</select>
            </label>
            <label class="field">
              <span class="field-label">Mode</span>
              <select id="live-mode" class="select">
                ${MODES.map(([v, l]) => `<option value="${v}" ${liveState.mode === v ? "selected" : ""}>${esc(l)}</option>`).join("")}
              </select>
            </label>
            ${runSettingsHtml(RS_IDS, { builds: readyBuilds, disabledFps: liveState.mode === "retail_only" })}
            <button id="live-start-btn" class="btn btn-primary btn-block">▶ Queue run</button>
          </div>
        </section>

        <section class="card">
          ${cardHead("Re-diff stored runs", { sub: "Recompute a comparison without launching the game" })}
          <div class="form-stack">
            <label class="field">
              <span class="field-label">Retail run</span>
              <select id="rediff-base" class="select mono">${runOpts(retailRuns, liveState.rediffBaseId) || `<option value="">No Retail runs</option>`}</select>
            </label>
            <label class="field">
              <span class="field-label">viblivion run <span class="muted">(same scenario)</span></span>
              <select id="rediff-cand" class="select mono">${runOpts(activeVibRuns, liveState.rediffCandId) || `<option value="">No matching viblivion runs</option>`}</select>
            </label>
            <button id="rediff-submit" class="btn btn-block" ${retailRuns.length && activeVibRuns.length ? "" : "disabled"}>Queue re-diff</button>
          </div>
        </section>

        <section class="card">
          ${cardHead("Event stream")}
          <div class="event-log" id="sse-event-log">${eventLogHtml()}</div>
        </section>
      </aside>
    </div>
  `;

  bindRunSettings(RS_IDS);

  document.getElementById("live-sc")?.addEventListener("change", (e) => {
    liveState.scenario = e.target.value;
  });
  document.getElementById("live-mode")?.addEventListener("change", (e) => {
    liveState.mode = e.target.value;
    setRunSettingsFpsDisabled(RS_IDS, liveState.mode === "retail_only");
  });
  document.getElementById("rediff-base")?.addEventListener("change", (e) => {
    liveState.rediffBaseId = e.target.value;
    const matched = vibRunsForBase(liveState.rediffBaseId);
    liveState.rediffCandId = matched[0] ? String(matched[0].id) : "";
    const candSel = document.getElementById("rediff-cand");
    if (candSel) {
      candSel.innerHTML = runOpts(matched, liveState.rediffCandId) || `<option value="">No matching viblivion runs</option>`;
    }
    const subBtn = document.getElementById("rediff-submit");
    if (subBtn) subBtn.disabled = !(liveState.rediffBaseId && liveState.rediffCandId);
  });
  document.getElementById("rediff-cand")?.addEventListener("change", (e) => {
    liveState.rediffCandId = e.target.value;
  });
  document.querySelectorAll("#hist-filter [data-h]").forEach((b) =>
    b.addEventListener("click", () => {
      liveState.historyFilter = b.dataset.h;
      renderLive(root);
    })
  );

  document.getElementById("live-start-btn")?.addEventListener("click", async (e) => {
    const isRetailOnly = liveState.mode === "retail_only";
    const patch = runSettingsPatch({ includeFps: !isRetailOnly, includeBuild: !isRetailOnly });
    if (patch === null) return;
    const btn = e.currentTarget;
    btn.disabled = true;
    const sc = liveState.scenario;
    let kind = "scenario_ab_test";
    let payload = { scenario: sc, refresh_retail: liveState.mode === "ab_fresh", ...patch };
    if (liveState.mode === "vib_only") {
      kind = "viblivion_run";
      payload = { scenario: sc, auto_compare: true, ...patch };
    } else if (isRetailOnly) {
      kind = "retail_capture";
      payload = { scenario: sc, ...patch };
    }
    const res = await enqueueJob(kind, payload, { priority: 75, label: `${jobKindLabel(kind)} ${sc}` });
    btn.disabled = false;
    if (res) renderLive(root);
  });

  document.getElementById("rediff-submit")?.addEventListener("click", async () => {
    const res = await enqueueJob(
      "compare_runs",
      { baseline_run_id: Number(liveState.rediffBaseId), candidate_run_id: Number(liveState.rediffCandId) },
      { priority: 50, label: `re-diff #${liveState.rediffBaseId} vs #${liveState.rediffCandId}` }
    );
    if (res) renderLive(root);
  });

  root.querySelectorAll(".btn-cancel").forEach((b) =>
    b.addEventListener("click", async () => {
      try {
        await apiPost(`/api/jobs/${b.dataset.id}/cancel`);
        showToast(`Cancelled job #${b.dataset.id}`, "warn");
      } catch (err) {
        showToast(err.message || "Cancel failed", "fail");
      }
      renderLive(root);
    })
  );
}
