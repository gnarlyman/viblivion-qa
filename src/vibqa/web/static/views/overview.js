import { apiGet, badge, esc, fmtTime, setHash } from "../api.js";

export async function renderOverview(root) {
  const data = await apiGet("/api/overview");
  const sc = data.scenario_counts || {};
  const led = data.ledger_counts || {};
  const jobs = data.job_counts || {};
  const confirmed = data.confirmed_total || 0;
  const golden = data.retail_golden_covered || 0;
  const vib = data.viblivion_covered || 0;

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

  const inboxRows = (data.triage_inbox || [])
    .map(
      (item) => `
      <tr>
        <td class="mono">${esc(item.scenario_name)}</td>
        <td class="mono">${esc(item.layer)}.${esc(item.metric)}</td>
        <td class="mono">${esc(item.region_key)}</td>
        <td class="mono">${item.latest_value ?? "—"}</td>
        <td>${badge(item.status)}</td>
        <td><a class="btn btn-sm btn-ghost" href="#ledger?scenario=${encodeURIComponent(item.scenario_name)}">Triage</a></td>
      </tr>`
    )
    .join("");

  const recentRows = (data.recent_runs || [])
    .map(
      (r) => `
      <tr>
        <td class="mono">#${r.id}</td>
        <td>${badge(r.engine_kind === "retail" ? "intentional" : "ok", r.engine_kind)}</td>
        <td class="mono">${esc(r.scenario_name)}</td>
        <td>${badge(r.status)}</td>
        <td class="mono">${r.frames_run}</td>
        <td>${r.host_clean ? badge("ok", "clean") : badge("fail", "dirty")}</td>
        <td class="muted">${fmtTime(r.started_at)}</td>
        <td><a class="btn btn-sm btn-ghost" href="#compare?candidate=${r.id}">Inspect</a></td>
      </tr>`
    )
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

    <section class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Retail vs. viblivion Difference Ledger</div>
          <div class="muted" style="font-size:12px;">
            MATCH ${led.MATCH || 0} · INTENTIONAL ${led.INTENTIONAL || 0} · KNOWN_BUG ${led.KNOWN_BUG || 0} · NEW_DIFF ${led.NEW_DIFF || 0} · REGRESSION ${led.REGRESSION || 0}
          </div>
        </div>
        <div class="toolbar">
          ${docBadge}
          <span class="badge badge-muted">Queue: ${jobs.queued || 0} queued / ${jobs.running || 0} running</span>
          <a class="btn btn-sm btn-primary" href="#live">Open Runner</a>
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
            : `<div class="empty-state">No test runs yet. Go to <strong>Scenarios</strong> or <strong>Live Queue</strong> to capture your first Retail Golden baseline.</div>`
        }
      </div>
    </section>
  `;

  document.getElementById("ov-goto-scenarios")?.addEventListener("click", () => setHash("scenarios"));
}
