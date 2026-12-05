import { apiGet, apiPost, badge, esc, fmtPct, fmtTime, pctColorVar, showToast } from "../api.js";

const state = {
  subsystem: "",
  status: "",
  q: "",
  buildId: "",
  expanded: null,
};

function briefLock(btn, label) {
  if (!btn) return;
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = label;
  setTimeout(() => {
    btn.disabled = false;
    btn.textContent = orig;
  }, 1500);
}

export async function renderScenarios(root) {
  const qs = new URLSearchParams();
  if (state.status) qs.set("status", state.status);
  if (state.subsystem) qs.set("subsystem", state.subsystem);
  if (state.q) qs.set("q", state.q);

  const [data, buildsResp] = await Promise.all([
    apiGet(`/api/scenarios?${qs.toString()}`),
    apiGet("/api/builds?limit=50"),
  ]);
  const subsystems = data.subsystems || [];
  const list = data.scenarios || [];
  const readyBuilds = (buildsResp.builds || []).filter(
    (b) => b.engine_kind === "viblivion" && b.status === "ready"
  );
  if (state.buildId && !readyBuilds.some((b) => String(b.id) === String(state.buildId))) {
    state.buildId = "";
  }

  const buildOpts = [
    `<option value="">Latest Ready viblivion Build${
      readyBuilds[0] ? ` (#${readyBuilds[0].id} · ${esc(readyBuilds[0].label)})` : ""
    }</option>`,
    ...readyBuilds.map(
      (b) =>
        `<option value="${b.id}" ${String(state.buildId) === String(b.id) ? "selected" : ""}>#${
          b.id
        } · ${esc(b.label || b.branch || "viblivion")}</option>`
    ),
  ].join("");

  const subChips = ["", ...subsystems]
    .map(
      (s) =>
        `<button class="chip ${state.subsystem === s ? "active" : ""}" data-sub="${esc(s)}">${
          s ? esc(s) : "All Subsystems"
        }</button>`
    )
    .join("");

  const cards = list
    .map((sc) => {
      const rRun = sc.latest_retail_run;
      const vRun = sc.latest_viblivion_run;
      const rOk = sc.latest_retail_ok_run;
      const vOk = sc.latest_viblivion_ok_run;
      const rBadge = rRun ? badge(rRun.status, `Retail: ${rRun.status}`) : badge("muted", "Retail: none");
      const vBadge = vRun ? badge(vRun.status, `viblivion: ${vRun.status}`) : badge("muted", "viblivion: none");
      const staleBadge = sc.retail_oracle_stale
        ? `<span class="badge badge-warn" title="Retail Golden capture predates unfiltered FFDUP=0 / per-frame state.log. Run A/B Test will auto-refresh Retail first.">Stale Golden</span>`
        : "";
      const lc = sc.latest_comparison;
      const cmpBadge = lc
        ? lc.undiffed
          ? `<span class="badge badge-queued">Comparison: Undiffed</span>`
          : lc.headline_pct !== null && lc.headline_pct !== undefined
            ? `${badge(lc.verdict_label || lc.overall_status, `${Number(lc.headline_pct).toFixed(1)}% ${lc.verdict_label || lc.overall_status}`)} <span class="badge badge-muted">Vis ${fmtPct(lc.visual_pct)} · State/Save ${fmtPct(lc.state_memory_pct)}</span>`
            : lc.unmatched_count === 0
              ? `<span class="badge badge-match">All ${lc.total_checks} matched · SSIM ${lc.mean_ssim ?? "—"}</span>`
              : `<span class="badge ${lc.needs_triage_count ? "badge-new_diff" : "badge-intentional"}">${lc.matched_count}/${lc.total_checks} matched · ${lc.unmatched_count} diff · SSIM ${lc.mean_ssim ?? "—"}</span>`
        : "";
      const hasFreshRetail = Boolean(rOk && !sc.retail_oracle_stale);
      const isOpen = state.expanded === sc.name;

      return `
        <div class="scenario-card" data-name="${esc(sc.name)}">
          <div class="scenario-head">
            <div>
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <strong class="mono" style="font-size:14px;">${esc(sc.name)}</strong>
                ${badge(sc.status)}
                <span class="badge badge-muted">${esc(sc.subsystem)}</span>
                ${rBadge}
                ${vBadge}
                ${cmpBadge}
                ${staleBadge}
              </div>
              <div class="muted" style="margin-top:4px;font-size:13px;">${esc(sc.intent || "No intent line")}</div>
            </div>
            <div class="toolbar">
              <span class="mono muted" style="font-size:12px;">exit@${sc.exit_frame} · ${(sc.shot_frames || []).length} shots</span>
              <button class="btn btn-sm btn-primary btn-run-ab" data-name="${esc(sc.name)}" title="Runs Retail Golden (if missing or stale) + viblivion 64-bit + updates Visual/State Diff">${
                hasFreshRetail ? "&#9654; Run A/B Test" : "&#9654; Run Full A/B Test"
              }</button>
              ${
                hasFreshRetail
                  ? `<button class="btn btn-sm btn-ghost btn-fresh-both" data-name="${esc(sc.name)}" title="Force fresh Retail 32-bit + viblivion 64-bit runs before diffing">&#8635; Fresh Both</button>`
                  : ""
              }
              ${
                lc
                  ? `<a class="btn btn-sm btn-ghost" href="#compare?baseline=${lc.retail_run_id}&candidate=${lc.viblivion_run_id}" title="Inspect saved captures (#${lc.retail_run_id} vs #${lc.viblivion_run_id})">Inspect Diff</a>
                     <a class="btn btn-sm btn-ghost" href="#ledger?baseline=${lc.retail_run_id}&candidate=${lc.viblivion_run_id}" title="Open matched/unmatched check breakdown in Ledger">Ledger</a>`
                  : rOk && vOk
                    ? `<a class="btn btn-sm btn-ghost" href="#compare?baseline=${rOk.id}&candidate=${vOk.id}" title="Inspect saved captures (#${rOk.id} vs #${vOk.id})">Inspect Diff</a>`
                    : ""
              }
              <button class="btn btn-sm btn-expand" data-name="${esc(sc.name)}">${isOpen ? "Hide" : "Details"}</button>
            </div>
          </div>
          ${isOpen ? `<div class="scenario-detail" id="detail-${esc(sc.name)}">Loading script &amp; runs...</div>` : ""}
        </div>`;
    })
    .join("");

  root.innerHTML = `
    <div class="card">
      <div class="toolbar" style="justify-content:space-between;">
        <div class="toolbar">
          <input id="sc-search" class="input" type="search" placeholder="Search scenarios or intent..." value="${esc(state.q)}" style="min-width:240px;">
          <select id="sc-status" class="select">
            <option value="">All Statuses</option>
            <option value="confirmed" ${state.status === "confirmed" ? "selected" : ""}>Confirmed</option>
            <option value="unconfirmed" ${state.status === "unconfirmed" ? "selected" : ""}>Unconfirmed</option>
            <option value="needs_work" ${state.status === "needs_work" ? "selected" : ""}>Needs Work</option>
            <option value="invalid" ${state.status === "invalid" ? "selected" : ""}>Invalid</option>
          </select>
          <select id="sc-build" class="select mono" title="Target viblivion build for Run A/B Test">${buildOpts}</select>
        </div>
        <span class="mono muted">${list.length} scenarios · <code>Run A/B Test</code> executes real engines</span>
      </div>
      <div class="chip-row" style="margin-top:10px;">${subChips}</div>
    </div>

    <div style="display:flex;flex-direction:column;gap:10px;">
      ${cards || `<div class="empty-state">No scenarios match the current filters.</div>`}
    </div>
  `;

  document.getElementById("sc-search")?.addEventListener("input", (e) => {
    state.q = e.target.value;
    renderScenarios(root);
  });
  document.getElementById("sc-status")?.addEventListener("change", (e) => {
    state.status = e.target.value;
    renderScenarios(root);
  });
  document.getElementById("sc-build")?.addEventListener("change", (e) => {
    state.buildId = e.target.value;
  });
  root.querySelectorAll("[data-sub]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.subsystem = btn.dataset.sub || "";
      renderScenarios(root);
    })
  );
  root.querySelectorAll(".btn-expand").forEach((btn) =>
    btn.addEventListener("click", () => {
      const name = btn.dataset.name;
      state.expanded = state.expanded === name ? null : name;
      renderScenarios(root);
    })
  );

  const selectedBuildId = () => (state.buildId ? Number(state.buildId) : null);

  root.querySelectorAll(".btn-run-ab").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const name = btn.dataset.name;
      briefLock(btn, "Queued...");
      const res = await apiPost("/api/jobs", {
        kind: "scenario_ab_test",
        payload: { scenario: name, build_id: selectedBuildId(), refresh_retail: false },
        priority: 75,
      });
      showToast(`Started live A/B test #${res.job_id} for ${name}`, "ok", {
        label: "Watch Live →",
        href: "#live",
      });
    })
  );

  root.querySelectorAll(".btn-fresh-both").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const name = btn.dataset.name;
      briefLock(btn, "Queued...");
      const res = await apiPost("/api/jobs", {
        kind: "scenario_ab_test",
        payload: { scenario: name, build_id: selectedBuildId(), refresh_retail: true },
        priority: 75,
      });
      showToast(`Started fresh Retail + viblivion A/B test #${res.job_id} for ${name}`, "ok", {
        label: "Watch Live →",
        href: "#live",
      });
    })
  );

  if (state.expanded) {
    loadScenarioDetail(root, state.expanded);
  }
}

async function loadScenarioDetail(root, name) {
  const el = document.getElementById(`detail-${name}`);
  if (!el) return;
  try {
    const det = await apiGet(`/api/scenarios/${encodeURIComponent(name)}`);
    const sc = det.scenario;
    const cmps = det.comparisons || [];
    const shots = (sc.shot_frames || []).map((f) => `@${f}`).join(", ");
    const cmpHistoryHtml = cmps.length
      ? `<div class="table-wrap">
           <table class="led-table">
             <thead><tr><th>Recency</th><th>Left · Retail / Right · viblivion</th><th>Checks / Tracks</th><th>Parity</th><th>Compared</th><th></th></tr></thead>
             <tbody>
               ${cmps
                 .map((c) => {
                   const rank = Number(c.age_rank || 0) + 1;
                   const total = Number(c.scenario_total_comparisons || 1);
                   const parityCell =
                     c.headline_pct !== null && c.headline_pct !== undefined
                       ? `<strong style="color:${pctColorVar(c.headline_pct)};">${Number(c.headline_pct).toFixed(1)}%</strong> ${badge(c.verdict_label || c.overall_status)}`
                       : c.mean_ssim !== null && c.mean_ssim !== undefined
                         ? `SSIM ${c.mean_ssim.toFixed(4)}`
                         : "—";
                   return `
                     <tr>
                       <td>${c.is_latest_for_scenario ? `<span class="badge cmp-badge-latest">LATEST</span>` : `<span class="badge cmp-badge-older">OLDER #${rank}/${total}</span>`}</td>
                       <td class="mono">Retail #${c.retail_run_id} vs viblivion #${c.viblivion_run_id} <span class="muted">(${esc(c.viblivion_run?.build_label || "")})</span></td>
                       <td class="mono">${c.matched_count}/${c.total_checks} ok · Vis ${fmtPct(c.visual_pct)} · Save/St ${fmtPct(c.state_memory_pct)}</td>
                       <td class="mono">${parityCell}</td>
                       <td class="muted">${fmtTime(c.compared_at)}</td>
                       <td>
                         <div class="toolbar" style="gap:6px;flex-wrap:nowrap;">
                           <a class="btn btn-sm btn-ghost" href="#compare?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Inspect</a>
                           <a class="btn btn-sm btn-ghost" href="#ledger?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Ledger</a>
                         </div>
                       </td>
                     </tr>`;
                 })
                 .join("")}
             </tbody>
           </table>
         </div>`
      : "";
    el.innerHTML = `
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;justify-content:space-between;">
        <div style="display:flex;gap:12px;flex-wrap:wrap;">
          <span class="mono muted">Shots: ${esc(shots || "none")}</span>
          <span class="mono muted">World Anchor: frame ${sc.world_anchor_frame}</span>
        </div>
        <div class="toolbar">
          <span class="muted" style="font-size:12px;">Single-engine overrides:</span>
          <button class="btn btn-sm btn-ghost sc-run-vib-only">Run viblivion Only</button>
          <button class="btn btn-sm btn-ghost sc-run-retail-only">Capture Retail Golden Only</button>
        </div>
      </div>
      <div class="toolbar">
        <input id="note-${esc(name)}" class="input" style="flex:1;min-width:240px;" placeholder="Owner review note..." value="${esc(sc.owner_note || "")}">
        <button class="btn btn-sm btn-primary sc-set-status" data-status="confirmed">Confirm</button>
        <button class="btn btn-sm sc-set-status" data-status="needs_work">Needs Work</button>
        <button class="btn btn-sm sc-set-status" data-status="invalid">Invalid</button>
      </div>
      ${cmpHistoryHtml}
      <pre class="code-pre">${esc(det.script_text)}</pre>
    `;
    el.querySelector(".sc-run-vib-only")?.addEventListener("click", async (ev) => {
      briefLock(ev.currentTarget, "Queued...");
      const res = await apiPost("/api/jobs", {
        kind: "viblivion_run",
        payload: {
          scenario: name,
          build_id: state.buildId ? Number(state.buildId) : null,
          auto_compare: true,
        },
        priority: 70,
      });
      showToast(`Queued viblivion-only run #${res.job_id} for ${name}`, "ok", {
        label: "Watch Live →",
        href: "#live",
      });
    });
    el.querySelector(".sc-run-retail-only")?.addEventListener("click", async (ev) => {
      briefLock(ev.currentTarget, "Queued...");
      const res = await apiPost("/api/jobs", {
        kind: "retail_capture",
        payload: { scenario: name },
        priority: 65,
      });
      showToast(`Queued Retail-only capture #${res.job_id} for ${name}`, "ok", {
        label: "Watch Live →",
        href: "#live",
      });
    });
    el.querySelectorAll(".sc-set-status").forEach((b) =>
      b.addEventListener("click", async () => {
        const note = document.getElementById(`note-${name}`)?.value ?? "";
        await apiPost(`/api/scenarios/${encodeURIComponent(name)}/status`, {
          status: b.dataset.status,
          owner_note: note,
        });
        showToast(`${name} marked ${b.dataset.status}`, "ok");
        renderScenarios(root);
      })
    );
  } catch (err) {
    el.innerHTML = `<span class="muted">Failed to load detail: ${esc(err.message)}</span>`;
  }
}
