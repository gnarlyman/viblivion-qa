import { apiGet, badge, esc, fmtTime, setHash, workerBadge } from "../api.js";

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
  const led = data.ledger_counts || {};
  const jobs = data.job_counts || {};
  const confirmed = data.confirmed_total || 0;
  const golden = data.retail_golden_covered || 0;
  const vib = data.viblivion_covered || 0;
  const activeRuns = data.active_runs || [];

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

  const inboxRows = (data.triage_inbox || [])
    .map(
      (item) => `
      <tr>
        <td class="mono">${esc(item.scenario_name)}</td>
        <td class="mono">${esc(item.layer)}.${esc(item.metric)}</td>
        <td class="mono">${esc(item.region_key)}</td>
        <td class="mono">${
          typeof item.latest_value === "number"
            ? item.latest_value.toFixed(2)
            : esc(item.latest_value ?? "—")
        }</td>
        <td>${badge(item.status)}</td>
        <td><a class="btn btn-sm btn-ghost" href="#ledger?scenario=${encodeURIComponent(item.scenario_name)}">Triage</a></td>
      </tr>`
    )
    .join("");

  const recentRuns = data.recent_runs || [];
  const bestPartner = (run) => {
    const wantEngine = run.engine_kind === "retail" ? "viblivion" : "retail";
    return (
      recentRuns.find(
        (x) =>
          x.id !== run.id &&
          x.scenario_name === run.scenario_name &&
          x.engine_kind === wantEngine &&
          x.status === "ok"
      ) ||
      recentRuns.find(
        (x) =>
          x.id !== run.id && x.scenario_name === run.scenario_name && x.engine_kind === wantEngine
      )
    );
  };

  const recentRows = recentRuns
    .map((r) => {
      const shots = r.summary?.shots_captured ?? 0;
      const diag = r.summary?.diagnostic ? ` title="${esc(r.summary.diagnostic)}"` : "";
      const partner = bestPartner(r);
      let inspectHref = `#compare?candidate=${r.id}`;
      if (r.engine_kind === "retail") {
        inspectHref = partner
          ? `#compare?baseline=${r.id}&candidate=${partner.id}`
          : `#compare?baseline=${r.id}&candidate=${r.id}`;
      } else if (partner) {
        inspectHref = `#compare?baseline=${partner.id}&candidate=${r.id}`;
      }
      return `
      <tr${diag}>
        <td class="mono">#${r.id}</td>
        <td>${badge(r.engine_kind === "retail" ? "intentional" : "ok", r.engine_kind)}</td>
        <td class="mono">${esc(r.scenario_name)}</td>
        <td>${badge(r.status)}</td>
        <td class="mono">${r.frames_run} (${shots} shots)</td>
        <td>${r.host_clean ? badge("ok", "clean") : badge("fail", "dirty")}</td>
        <td class="muted">${fmtTime(r.started_at)}</td>
        <td><a class="btn btn-sm btn-ghost" href="${inspectHref}">Inspect</a></td>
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
        <div class="kpi-label">Triage Inbox</div>
        <div class="kpi-value">${(led.NEW_DIFF || 0) + (led.REGRESSION || 0)}</div>
        <div class="kpi-sub">REGRESSION: ${led.REGRESSION || 0} · NEW_DIFF: ${led.NEW_DIFF || 0}</div>
      </div>
    </section>

    ${activeSection}

    <section class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Retail vs. viblivion Difference Ledger</div>
          <div class="muted" style="font-size:12px;">
            MATCH ${led.MATCH || 0} · INTENTIONAL ${led.INTENTIONAL || 0} · KNOWN_BUG ${led.KNOWN_BUG || 0} · NEW_DIFF ${led.NEW_DIFF || 0} · REGRESSION ${led.REGRESSION || 0}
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
          <div class="card-title">Triage Inbox (Unclassified &amp; Regressions)</div>
          <a class="btn btn-sm btn-ghost" href="#ledger">Full Ledger</a>
        </div>
        ${
          inboxRows
            ? `<div class="table-wrap"><table><thead><tr><th>Scenario</th><th>Metric</th><th>Region</th><th>Observed</th><th>Status</th><th></th></tr></thead><tbody>${inboxRows}</tbody></table></div>`
            : `<div class="empty-state">Inbox clear — no unclassified discrepancies or regressions.</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Recent Runs</div>
          <button class="btn btn-sm btn-ghost" id="ov-goto-scenarios">Browse 50 Scenarios</button>
        </div>
        ${
          recentRows
            ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Engine</th><th>Scenario</th><th>Status</th><th>Frames</th><th>Host</th><th>Started</th><th></th></tr></thead><tbody>${recentRows}</tbody></table></div>`
            : `<div class="empty-state">No test runs yet. Go to <strong>Scenarios</strong> or <strong>Live Queue</strong> to run your first scenario.</div>`
        }
      </div>
    </section>
  `;

  document.getElementById("ov-goto-scenarios")?.addEventListener("click", () => setHash("scenarios"));
}
