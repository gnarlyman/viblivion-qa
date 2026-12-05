import {
  apiGet,
  badge,
  esc,
  fmtPct,
  fmtRelative,
  fmtTime,
  pctColorVar,
  setHash,
  thumbUrl,
  workerBadge,
} from "../api.js";

function renderActiveCard(r) {
  const target = r.target_exit_frame || 1;
  const pct = Math.min(99.0, Math.round((1000 * (r.frames_run || 0)) / Math.max(1, target)) / 10);
  const shotsExp = r.summary?.shots_expected ?? "?";
  const shotsCap = r.shots_captured ?? r.summary?.shots_captured ?? 0;
  const elapsed = r.summary?.elapsed_s ?? "—";
  const thumbHtml = r.latest_shot_sha
    ? `<img id="ov-run-img-${r.id}" class="live-thumb" src="${esc(thumbUrl(r.latest_shot_sha))}" alt="Latest captured shot">`
    : `<div id="ov-run-img-wrap-${r.id}" class="empty-state" style="padding:16px;">Waiting for first screenshot...</div>`;

  return `
    <div class="live-run-card" id="ov-run-card-${r.id}">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
        <div style="display:flex;align-items:center;gap:8px;">
          ${badge(r.engine_kind === "retail" ? "intentional" : "ok", r.engine_kind)}
          <strong class="mono">${esc(r.scenario_name)}</strong>
        </div>
        <span class="mono muted" id="ov-run-meta-${r.id}">run #${r.id} · ${elapsed}s</span>
      </div>
      <div class="progress-track"><div class="progress-fill" id="ov-run-bar-${r.id}" style="width:${pct}%;"></div></div>
      <div class="mono muted" style="font-size:12px;" id="ov-run-stats-${r.id}">
        frame ${r.frames_run || 0} / ${target} (${pct}%) · shots ${shotsCap}/${shotsExp}
      </div>
      <div id="ov-run-media-${r.id}">${thumbHtml}</div>
    </div>`;
}

export function patchOverviewProgress(p) {
  if (!p?.run_id) return false;
  const card = document.getElementById(`ov-run-card-${p.run_id}`);
  if (!card) return false;
  const bar = document.getElementById(`ov-run-bar-${p.run_id}`);
  const meta = document.getElementById(`ov-run-meta-${p.run_id}`);
  const stats = document.getElementById(`ov-run-stats-${p.run_id}`);
  const media = document.getElementById(`ov-run-media-${p.run_id}`);
  if (bar) bar.style.width = `${p.pct ?? 0}%`;
  if (meta) meta.textContent = `run #${p.run_id} · ${p.elapsed_s ?? 0}s`;
  if (stats) {
    stats.textContent = `frame ${p.frame ?? 0} / ${p.exit_frame ?? "?"} (${p.pct ?? 0}%) · shots ${p.shots_captured ?? 0}/${p.shots_expected ?? "?"}`;
  }
  if (media && p.latest_shot_sha) {
    const img = document.getElementById(`ov-run-img-${p.run_id}`);
    const nextSrc = `/api/artifacts/${p.latest_shot_sha}`;
    if (!img) {
      media.innerHTML = `<img id="ov-run-img-${p.run_id}" class="live-thumb" src="${esc(nextSrc)}" alt="Latest captured shot">`;
    } else if (!img.src.endsWith(nextSrc)) {
      img.src = nextSrc;
    }
  }
  return true;
}

function renderComparisonOverviewRow(c, { showAge = true } = {}) {
  const rank = Number(c.age_rank || 0) + 1;
  const totalSc = Number(c.scenario_total_comparisons || 1);
  const vLbl = c.undiffed ? "UNDIFFED" : c.verdict_label || c.overall_status;
  const href = `#compare?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}`;
  const thumbHtml = c.thumb_sha
    ? `<img class="ov-cmp-thumb" src="${esc(thumbUrl(c.thumb_sha))}" alt="" loading="lazy" decoding="async">`
    : `<div class="ov-cmp-thumb is-empty mono">—</div>`;

  return `
    <a class="ov-cmp-row" href="${href}">
      ${thumbHtml}
      <div class="ov-cmp-main">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <strong class="mono" style="font-size:13.5px;color:var(--text);">${esc(c.scenario_name)}</strong>
          ${c.subsystem ? `<span class="badge badge-muted">${esc(c.subsystem)}</span>` : ""}
          ${
            showAge
              ? c.is_latest_for_scenario
                ? `<span class="badge cmp-badge-latest">Latest</span>`
                : `<span class="badge cmp-badge-older">Run #${rank}/${totalSc}</span>`
              : ""
          }
          ${c.retail_oracle_stale ? `<span class="badge badge-warn">Stale Retail</span>` : ""}
        </div>
        <div class="ov-cmp-sub">
          ${esc(c.scenario_intent || `Retail #${c.retail_run_id} vs viblivion #${c.viblivion_run_id}`)}
        </div>
        <div class="ov-cmp-tracks mono">
          <span>Visual <strong style="color:${pctColorVar(c.visual_pct)};">${fmtPct(c.visual_pct)}</strong></span>
          <span>&middot;</span>
          <span>State/Save <strong style="color:${pctColorVar(c.state_memory_pct)};">${fmtPct(c.state_memory_pct)}</strong></span>
          <span>&middot;</span>
          <span class="muted">#${c.retail_run_id} vs #${c.viblivion_run_id} (${esc(c.viblivion_run?.build_label || "viblivion")})</span>
        </div>
      </div>
      <div class="ov-cmp-right">
        ${
          c.headline_pct !== null && c.headline_pct !== undefined
            ? `<div class="ov-cmp-pct mono" style="color:${pctColorVar(c.headline_pct)};">${Number(c.headline_pct).toFixed(1)}%</div>`
            : ""
        }
        ${badge(c.undiffed ? "queued" : vLbl)}
        <span class="muted mono" style="font-size:11px;" title="${esc(fmtTime(c.compared_at))}">${esc(
          fmtRelative(c.compared_at)
        )}</span>
      </div>
    </a>`;
}

export async function renderOverview(root) {
  const data = await apiGet("/api/overview");
  const sc = data.scenario_counts || {};
  const led = data.latest_ledger_counts || data.ledger_counts || {};
  const jobs = data.job_counts || {};
  const confirmed = data.confirmed_total || 0;
  const activeRuns = data.active_runs || [];
  const triageCmps = data.triage_comparisons || [];
  const runningCmps = data.running_comparisons || [];
  const recentCmps = data.recent_comparisons || [];
  const latestCount = led.total_latest_comparisons ?? 0;
  const meanHeadline = led.mean_headline_pct;

  const totalLed =
    (led.MATCH || 0) +
    (led.INTENTIONAL || 0) +
    (led.KNOWN_BUG || 0) +
    (led.NEW_DIFF || 0) +
    (led.REGRESSION || 0);
  const pct = (n) => (totalLed ? `${((100 * n) / totalLed).toFixed(1)}%` : "0%");
  const unresolvedCount = (led.NEW_DIFF || 0) + (led.REGRESSION || 0);

  const doctor = data.latest_doctor;
  const docBadge = doctor
    ? badge(doctor.ok ? "ok" : "warn", doctor.ok ? "System Healthy" : "System Check Warn")
    : badge("muted", "Doctor Not Run");

  const activeSection = activeRuns.length
    ? `<section class="card">
         <div class="card-header">
           <div class="card-title">Live Active Runs (${activeRuns.length})</div>
           <a class="btn btn-sm btn-ghost" href="#live">Open Run &amp; Queue &rarr;</a>
         </div>
         <div class="live-grid">${activeRuns.map(renderActiveCard).join("")}</div>
       </section>`
    : "";

  const latestScenariosShown = recentCmps.filter((c) => c.is_latest_for_scenario);
  const recentToShow = latestScenariosShown.length >= 3 ? latestScenariosShown : recentCmps.slice(0, 8);

  const runningBannerRows = runningCmps
    .map(
      (r) => `
      <a class="ov-cmp-row" href="#live">
        <div class="ov-cmp-thumb is-empty mono">LIVE</div>
        <div class="ov-cmp-main">
          <div style="display:flex;align-items:center;gap:6px;">
            <strong class="mono" style="color:var(--text);">${esc(r.scenario_name)}</strong>
            ${badge(r.status === "running" ? "running" : "queued", r.status.toUpperCase())}
          </div>
          <div class="ov-cmp-sub">Phase: ${esc(r.phase)} &middot; ${r.frames_run || 0}/${r.target_exit_frame || "?"} frames</div>
        </div>
        <div class="ov-cmp-right">
          <span class="badge cmp-badge-live">Watch &rarr;</span>
        </div>
      </a>`
    )
    .join("");

  root.innerHTML = `
    <section class="card ov-workflow-banner">
      <div class="ov-workflow-left">
        <div class="ov-workflow-title">Retail 32-bit vs viblivion 64-bit Differential QA</div>
        <div class="muted" style="font-size:13px;">
          Run deterministic scenario scripts on both engines, inspect visual/state/save parity in <strong>Compare</strong>, and classify expected differences in <strong>Findings</strong>.
        </div>
      </div>
      <div class="toolbar">
        ${workerBadge(data.worker)}
        ${docBadge}
        <a class="btn btn-sm btn-primary" href="#compare">Inspect Comparisons &rarr;</a>
        <a class="btn btn-sm" href="#scenarios">&#9654; Run Scenarios</a>
      </div>
    </section>

    <section class="grid-4">
      <div class="card kpi-card-link" data-nav="compare">
        <div class="kpi-label">Mean Scenario Parity</div>
        <div class="kpi-value" style="color:${pctColorVar(meanHeadline)};">${
          meanHeadline !== null && meanHeadline !== undefined ? `${Number(meanHeadline).toFixed(1)}%` : "—"
        }</div>
        <div class="kpi-sub">Across ${latestCount} compared scenario(s)</div>
      </div>
      <div class="card kpi-card-link" data-nav="scenarios">
        <div class="kpi-label">Scenarios Tested</div>
        <div class="kpi-value">${latestCount} <span class="muted" style="font-size:18px;font-weight:500;">/ ${confirmed}</span></div>
        <div class="kpi-sub">${(sc.confirmed || 0) + (sc.unconfirmed || 0) + (sc.needs_work || 0) + (sc.invalid || 0)} total scenarios registered</div>
      </div>
      <div class="card kpi-card-link" data-nav="ledger">
        <div class="kpi-label">Findings Needing Review</div>
        <div class="kpi-value" style="color:${unresolvedCount ? "var(--coral)" : "var(--emerald)"};">${unresolvedCount}</div>
        <div class="kpi-sub">${triageCmps.length} scenario(s) with unreviewed diffs</div>
      </div>
      <div class="card kpi-card-link" data-nav="live">
        <div class="kpi-label">Test Worker Queue</div>
        <div class="kpi-value">${(jobs.running || 0) + (jobs.queued || 0)}</div>
        <div class="kpi-sub">${jobs.running || 0} running &middot; ${jobs.queued || 0} queued &middot; ${jobs.done || 0} completed</div>
      </div>
    </section>

    ${activeSection}

    <section class="card">
      <div class="card-header" style="margin-bottom:8px;">
        <div>
          <div class="card-title">Check Classification Breakdown (Latest Per Scenario)</div>
          <div class="muted" style="font-size:12px;">
            Matched ${led.MATCH || 0} &middot; Intentional ${led.INTENTIONAL || 0} &middot; Known Bug ${led.KNOWN_BUG || 0} &middot; Needs Review ${led.NEW_DIFF || 0} &middot; Regression ${led.REGRESSION || 0}
          </div>
        </div>
        <a class="btn btn-sm btn-ghost" href="#ledger">Open Findings &rarr;</a>
      </div>
      <div class="stacked-bar" title="Check distribution across latest scenario comparisons">
        <span style="width:${pct(led.MATCH || 0)}; background:var(--emerald);"></span>
        <span style="width:${pct(led.INTENTIONAL || 0)}; background:var(--cyan);"></span>
        <span style="width:${pct(led.KNOWN_BUG || 0)}; background:var(--amber);"></span>
        <span style="width:${pct(led.NEW_DIFF || 0)}; background:var(--coral);"></span>
        <span style="width:${pct(led.REGRESSION || 0)}; background:var(--crimson);"></span>
      </div>
    </section>

    <section class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Compared Scenarios</div>
            <div class="muted" style="font-size:12px;">Click any scenario to inspect side-by-side in Compare</div>
          </div>
          <a class="btn btn-sm btn-ghost" href="#compare">Open Compare &rarr;</a>
        </div>
        ${
          runningBannerRows || recentToShow.length
            ? `<div class="ov-cmp-list">${runningBannerRows}${recentToShow.map((c) => renderComparisonOverviewRow(c)).join("")}</div>`
            : `<div class="empty-state">No scenario comparisons yet. Go to <a href="#scenarios">Scenarios</a> to run your first A/B test.</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Needs Review (${triageCmps.length})</div>
            <div class="muted" style="font-size:12px;">Scenarios with unclassified visual, state, or save differences</div>
          </div>
          <button class="btn btn-sm btn-ghost" id="ov-goto-scenarios">All ${confirmed} Scenarios &rarr;</button>
        </div>
        ${
          triageCmps.length
            ? `<div class="ov-cmp-list">${triageCmps.map((c) => renderComparisonOverviewRow(c, { showAge: false })).join("")}</div>`
            : `<div class="empty-state">All compared scenarios are either matching or classified &mdash; zero unreviewed diffs.</div>`
        }
      </div>
    </section>
  `;

  document.getElementById("ov-goto-scenarios")?.addEventListener("click", () => setHash("scenarios"));
  root.querySelectorAll(".kpi-card-link").forEach((card) => {
    card.addEventListener("click", () => {
      if (card.dataset.nav) setHash(card.dataset.nav);
    });
  });
}
