import { apiGet, badge, esc, fmtPct, fmtTime, pctColorVar, setHash, workerBadge } from "../api.js";

function renderActiveCard(r) {
  const target = r.target_exit_frame || 1;
  const pct = Math.min(99.0, Math.round((1000 * (r.frames_run || 0)) / Math.max(1, target)) / 10);
  const shotsExp = r.summary?.shots_expected ?? "?";
  const shotsCap = r.shots_captured ?? r.summary?.shots_captured ?? 0;
  const elapsed = r.summary?.elapsed_s ?? "—";
  const thumbHtml = r.latest_shot_sha
    ? `<img id="ov-run-img-${r.id}" class="live-thumb" src="/api/artifacts/${esc(r.latest_shot_sha)}" alt="Latest captured shot">`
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
    let img = document.getElementById(`ov-run-img-${p.run_id}`);
    const nextSrc = `/api/artifacts/${p.latest_shot_sha}`;
    if (!img) {
      media.innerHTML = `<img id="ov-run-img-${p.run_id}" class="live-thumb" src="${esc(nextSrc)}" alt="Latest captured shot">`;
    } else if (!img.src.endsWith(nextSrc)) {
      img.src = nextSrc;
    }
  }
  return true;
}

export async function renderOverview(root) {
  const data = await apiGet("/api/overview");
  const sc = data.scenario_counts || {};
  const led = data.latest_ledger_counts || data.ledger_counts || {};
  const jobs = data.job_counts || {};
  const confirmed = data.confirmed_total || 0;
  const golden = data.retail_golden_covered || 0;
  const vib = data.viblivion_covered || 0;
  const activeRuns = data.active_runs || [];
  const triageCmps = data.triage_comparisons || [];
  const runningCmps = data.running_comparisons || [];
  const recentCmps = data.recent_comparisons || [];

  const totalLed =
    (led.MATCH || 0) +
    (led.INTENTIONAL || 0) +
    (led.KNOWN_BUG || 0) +
    (led.NEW_DIFF || 0) +
    (led.REGRESSION || 0);
  const pct = (n) => (totalLed ? `${((100 * n) / totalLed).toFixed(1)}%` : "0%");

  const doctor = data.latest_doctor;
  const docBadge = doctor
    ? badge(doctor.ok ? "ok" : "warn", doctor.ok ? "DOCTOR PASS" : "DOCTOR WARN/FAIL")
    : badge("muted", "NOT RUN");

  const activeSection = activeRuns.length
    ? `<section class="card">
         <div class="card-header">
           <div class="card-title">Live Active Runs (${activeRuns.length})</div>
           <a class="btn btn-sm btn-ghost" href="#live">Live Queue &amp; Log</a>
         </div>
         <div class="live-grid">${activeRuns.map(renderActiveCard).join("")}</div>
       </section>`
    : "";

  const triageRows = triageCmps
    .map(
      (c) => {
        const vLbl = c.verdict_label || c.overall_status;
        return `
      <tr>
        <td class="mono">
          <strong>${esc(c.scenario_name)}</strong>
          <div><span class="badge cmp-badge-latest">LATEST</span></div>
        </td>
        <td class="mono" style="font-size:12px;">
          Retail #${c.retail_run_id} vs viblivion #${c.viblivion_run_id}
          <div class="muted">${esc(c.viblivion_run?.build_label || "")}</div>
        </td>
        <td class="mono" style="font-size:12px;">
          <strong style="color:${pctColorVar(c.headline_pct)};">${fmtPct(c.headline_pct)} Parity</strong>
          <div class="muted">Vis ${fmtPct(c.visual_pct)} · State/Save ${fmtPct(c.state_memory_pct)}</div>
        </td>
        <td>${badge(vLbl)}</td>
        <td style="white-space:nowrap;">
          <div class="toolbar" style="gap:6px;flex-wrap:nowrap;">
            <a class="btn btn-sm btn-ghost" href="#compare?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Inspect</a>
            <a class="btn btn-sm btn-ghost" href="#ledger?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Ledger</a>
          </div>
        </td>
      </tr>`;
      }
    )
    .join("");

  const liveCmpRows = runningCmps
    .map(
      (r) => `
      <tr>
        <td class="mono">
          <strong>${esc(r.scenario_name)}</strong>
          <div>${badge(r.status === "running" ? "running" : "queued", r.status.toUpperCase())}</div>
        </td>
        <td class="mono" style="font-size:12px;">Retail vs viblivion <div class="muted">${esc(r.phase)}</div></td>
        <td class="mono muted" style="font-size:12px;">${r.frames_run || 0}/${r.target_exit_frame || "?"}f</td>
        <td class="mono muted">—</td>
        <td class="muted">${fmtTime(r.started_at)}</td>
        <td><a class="btn btn-sm btn-ghost" href="#live">Watch</a></td>
      </tr>`
    )
    .join("");

  const recentCmpRows = recentCmps
    .map((c) => {
      const rank = Number(c.age_rank || 0) + 1;
      const totalSc = Number(c.scenario_total_comparisons || 1);
      const ageBadge = c.is_latest_for_scenario
        ? `<span class="badge cmp-badge-latest">LATEST</span>`
        : `<span class="badge cmp-badge-older">OLDER #${rank}/${totalSc}</span>`;
      const staleTag = c.retail_oracle_stale
        ? ` <span class="badge badge-warn">STALE</span>`
        : "";
      const summaryTxt = c.undiffed
        ? `<span class="muted">undiffed</span>`
        : `<span style="color:var(--emerald);">${c.matched_count} ok</span> · <span style="color:${c.unmatched_count ? "var(--coral)" : "var(--muted)"};">${c.unmatched_count} diff</span>
           <div class="muted">Vis ${fmtPct(c.visual_pct)} · State/Save ${fmtPct(c.state_memory_pct)}</div>`;
      const parityCell =
        c.headline_pct !== null && c.headline_pct !== undefined
          ? `<strong style="color:${pctColorVar(c.headline_pct)};">${Number(c.headline_pct).toFixed(1)}%</strong><div>${badge(c.verdict_label || c.overall_status)}</div>`
          : c.mean_ssim !== null && c.mean_ssim !== undefined
            ? `SSIM ${c.mean_ssim.toFixed(4)}`
            : "—";
      return `
      <tr>
        <td class="mono">
          <strong>${esc(c.scenario_name)}</strong>
          <div style="margin-top:2px;">${ageBadge}${staleTag}</div>
        </td>
        <td class="mono" style="font-size:12px;">
          Retail #${c.retail_run_id} vs viblivion #${c.viblivion_run_id}
          <div class="muted">${esc(c.viblivion_run?.build_label || "")}</div>
        </td>
        <td class="mono" style="font-size:12px;">${summaryTxt}</td>
        <td class="mono">${parityCell}</td>
        <td class="muted">${fmtTime(c.compared_at)}</td>
        <td style="white-space:nowrap;">
          <div class="toolbar" style="gap:6px;flex-wrap:nowrap;">
            <a class="btn btn-sm btn-ghost" href="#compare?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Inspect</a>
            <a class="btn btn-sm btn-ghost" href="#ledger?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Ledger</a>
          </div>
        </td>
      </tr>`;
    })
    .join("");

  root.innerHTML = `
    <section class="grid-4">
      <div class="card">
        <div class="kpi-label">Confirmed Scenarios</div>
        <div class="kpi-value">${confirmed}</div>
        <div class="kpi-sub">Total registry: ${(sc.confirmed || 0) + (sc.unconfirmed || 0) + (sc.needs_work || 0) + (sc.invalid || 0)}</div>
      </div>
      <div class="card">
        <div class="kpi-label">Retail 32-bit Golden Pack</div>
        <div class="kpi-value">${golden} / ${confirmed}</div>
        <div class="kpi-sub">Cached reference captures</div>
      </div>
      <div class="card">
        <div class="kpi-label">viblivion 64-bit Runs</div>
        <div class="kpi-value">${vib} / ${confirmed}</div>
        <div class="kpi-sub">Active PR / main coverage</div>
      </div>
      <div class="card">
        <div class="kpi-label">Scenarios Needing Triage</div>
        <div class="kpi-value">${triageCmps.length}</div>
        <div class="kpi-sub">${(led.NEW_DIFF || 0) + (led.REGRESSION || 0)} checks unresolved (${led.REGRESSION || 0} reg · ${led.NEW_DIFF || 0} new diff)</div>
      </div>
    </section>

    ${activeSection}

    <section class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Retail vs. viblivion Difference Ledger (Latest Scenario Comparisons)</div>
          <div class="muted" style="font-size:12px;">
            ${led.total_latest_comparisons ?? 0} latest scenario comparison(s) (${led.matched_comparisons ?? 0} all-matched) · MATCH ${led.MATCH || 0} · INTENTIONAL ${led.INTENTIONAL || 0} · KNOWN_BUG ${led.KNOWN_BUG || 0} · NEW_DIFF ${led.NEW_DIFF || 0} · REGRESSION ${led.REGRESSION || 0}
          </div>
        </div>
        <div class="toolbar">
          ${workerBadge(data.worker)}
          ${docBadge}
          <span class="badge badge-muted">Queue: ${jobs.queued || 0} queued / ${jobs.running || 0} running</span>
          <a class="btn btn-sm btn-primary" href="#live">&#9654; Run Live Tests</a>
        </div>
      </div>
      <div class="stacked-bar" title="Difference Ledger distribution">
        <span style="width:${pct(led.MATCH || 0)}; background:var(--emerald);"></span>
        <span style="width:${pct(led.INTENTIONAL || 0)}; background:var(--cyan);"></span>
        <span style="width:${pct(led.KNOWN_BUG || 0)}; background:var(--amber);"></span>
        <span style="width:${pct(led.NEW_DIFF || 0)}; background:var(--coral);"></span>
        <span style="width:${pct(led.REGRESSION || 0)}; background:var(--crimson);"></span>
      </div>
      ${totalLed === 0 ? `<div class="muted" style="margin-top:10px;font-size:12px;">No cross-engine comparisons recorded yet. Capture a Retail Golden run and a viblivion run to populate the Difference Ledger.</div>` : ""}
    </section>

    <section class="grid-2">
      <div class="card">
        <div class="card-header">
          <div class="card-title">Triage by Scenario Comparison</div>
          <a class="btn btn-sm btn-ghost" href="#ledger">Full Ledger</a>
        </div>
        ${
          triageRows
            ? `<div class="table-wrap"><table><thead><tr><th>Scenario</th><th>Comparison</th><th>Matched / Diff</th><th>Status</th><th></th></tr></thead><tbody>${triageRows}</tbody></table></div>`
            : `<div class="empty-state">Inbox clear — no scenario comparisons have unclassified differences.</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Recent Scenario Comparisons</div>
          <button class="btn btn-sm btn-ghost" id="ov-goto-scenarios">Browse 50 Scenarios</button>
        </div>
        ${
          liveCmpRows || recentCmpRows
            ? `<div class="table-wrap"><table><thead><tr><th>Scenario</th><th>Comparison</th><th>Checks &amp; Tracks</th><th>Parity</th><th>Compared</th><th></th></tr></thead><tbody>${liveCmpRows}${recentCmpRows}</tbody></table></div>`
            : `<div class="empty-state">No scenario comparisons yet. Go to <strong>Scenarios</strong> or <strong>Live Queue</strong> to run your first test.</div>`
        }
      </div>
    </section>
  `;

  document.getElementById("ov-goto-scenarios")?.addEventListener("click", () => setHash("scenarios"));
}
