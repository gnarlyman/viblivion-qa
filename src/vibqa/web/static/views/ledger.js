import {
  apiGet,
  apiPost,
  badge,
  closeModal,
  esc,
  fmtPct,
  fmtTime,
  openModal,
  parseHash,
  pctColorVar,
  showToast,
} from "../api.js";

const ledState = {
  status: "", // "", "NEEDS_TRIAGE", "REGRESSION", "NEW_DIFF", "KNOWN_BUG", "INTENTIONAL", "MATCH"
  scenario: "",
  recency: "latest", // "latest" | "all"
  expandedKeys: new Set(),
  initializedExpand: false,
  lastHashKey: "",
};

function matchesStatusFilter(obs, statusFilter) {
  if (!statusFilter) return true;
  if (statusFilter === "NEEDS_TRIAGE") {
    return obs.effective_status === "NEW_DIFF" || obs.effective_status === "REGRESSION";
  }
  return obs.effective_status === statusFilter;
}

function pct(n, total) {
  return total > 0 ? `${((100 * n) / total).toFixed(1)}%` : "0%";
}

function openClassifySignatureModal(obs, scenarioName, onSaved) {
  openModal(`
    <h3 style="margin-top:0;">Classify Finding #${obs.signature_id}</h3>
    <div class="mono muted" style="margin-bottom:12px;">
      ${esc(scenarioName)} · ${esc(obs.layer)}.${esc(obs.metric)} (${esc(obs.region_key)})
    </div>
    <div style="display:flex;flex-direction:column;gap:10px;">
      <label>Status
        <select id="m-status" class="select" style="width:100%;margin-top:4px;">
          ${["MATCH", "INTENTIONAL", "KNOWN_BUG", "NEW_DIFF", "REGRESSION"]
            .map(
              (s) =>
                `<option value="${s}" ${(obs.classification_status || obs.effective_status) === s ? "selected" : ""}>${s}</option>`
            )
            .join("")}
        </select>
      </label>
      <label>Scoped Max Delta Waiver (optional float ceiling)
        <input id="m-delta" class="input" type="number" step="any" style="width:100%;margin-top:4px;" value="${obs.max_delta ?? ""}">
      </label>
      <label>PR / Issue URL
        <input id="m-url" class="input" style="width:100%;margin-top:4px;" value="${esc(obs.pr_url || "")}">
      </label>
      <label>Note
        <textarea id="m-note" class="textarea" rows="3" style="width:100%;margin-top:4px;">${esc(obs.note || "")}</textarea>
      </label>
      <div class="toolbar" style="justify-content:flex-end;margin-top:6px;">
        <button id="m-cancel" class="btn btn-ghost">Cancel</button>
        <button id="m-save" class="btn btn-primary">Save Classification</button>
      </div>
    </div>
  `);

  document.getElementById("m-cancel")?.addEventListener("click", closeModal);
  document.getElementById("m-save")?.addEventListener("click", async () => {
    const dVal = document.getElementById("m-delta").value;
    try {
      await apiPost(`/api/ledger/${obs.signature_id}/classify`, {
        status: document.getElementById("m-status").value,
        max_delta: dVal === "" ? null : Number(dVal),
        pr_url: document.getElementById("m-url").value,
        note: document.getElementById("m-note").value,
      });
      closeModal();
      showToast(`Signature #${obs.signature_id} updated`, "ok");
      await onSaved();
    } catch (err) {
      showToast(err.message || "Failed to save classification", "fail");
    }
  });
}

function renderObservationRows(rows, cmpItem) {
  const layerNames = {
    visual: "Visual",
    save: "Save .ess",
    state: "State Track",
    config: "Config",
    audio: "Audio",
    stability: "Stability/RHI",
  };
  return rows
    .map((o) => {
      const layerLbl = layerNames[o.layer] || o.layer;
      const checkLabel =
        o.layer === "visual" && o.frame !== null
          ? `Visual · f${String(o.frame).padStart(5, "0")}`
          : `${layerLbl} · ${o.metric} (${o.region_key})`;
      const pctVal = o.match_pct ?? o.comparable_visual_match_pct;
      const pctCell =
        pctVal !== null && pctVal !== undefined
          ? `<span class="mono" style="color:${pctColorVar(pctVal)};font-weight:700;">${Number(pctVal).toFixed(1)}%</span>`
          : o.ssim !== null && o.ssim !== undefined
            ? `${(o.ssim * 100).toFixed(1)}%`
            : "—";
      const detailText =
        o.summary_text ||
        (o.layer === "visual"
          ? `tile RMSE ${o.observed_value}${o.hud_match_pct !== null && o.hud_match_pct !== undefined ? ` · HUD ${Number(o.hud_match_pct).toFixed(1)}%` : ""}`
          : `${o.metric}=${o.observed_value}`);
      const statusBadge =
        o.frame_verdict && o.layer === "visual"
          ? `${badge(o.effective_status)} <div style="margin-top:3px;">${badge(o.frame_verdict)}</div>`
          : badge(o.effective_status);
      const inspectBtn =
        o.frame !== null && o.frame !== undefined
          ? `<a class="btn btn-sm btn-ghost" href="#compare?baseline=${cmpItem.retail_run_id}&candidate=${cmpItem.viblivion_run_id}&frame=${o.frame}" title="Open this exact frame in Compare">Inspect Frame</a>`
          : `<a class="btn btn-sm btn-ghost" href="#compare?baseline=${cmpItem.retail_run_id}&candidate=${cmpItem.viblivion_run_id}">Inspect</a>`;
      const prLink = o.pr_url
        ? `<a href="${esc(o.pr_url)}" target="_blank" rel="noreferrer">PR/Issue</a> `
        : "";
      return `
        <tr>
          <td class="mono"><strong>${esc(checkLabel)}</strong></td>
          <td>${statusBadge}</td>
          <td class="mono">${pctCell}</td>
          <td class="mono">${esc(detailText)}</td>
          <td class="mono">${o.max_delta ?? "—"}</td>
          <td class="muted">${prLink}${esc(o.note)}</td>
          <td style="white-space:nowrap;">
            <div class="toolbar" style="gap:6px;flex-wrap:nowrap;">
              ${inspectBtn}
              <button type="button" class="btn btn-sm btn-edit" data-cid="${esc(cmpItem.id)}" data-sig="${o.signature_id}">Classify</button>
            </div>
          </td>
        </tr>`;
    })
    .join("");
}

function renderComparisonCard(c) {
  const isLatest = Boolean(c.is_latest_for_scenario);
  const rank = Number(c.age_rank || 0) + 1;
  const totalSc = Number(c.scenario_total_comparisons || 1);
  const isExpanded = ledState.expandedKeys.has(c.id);
  const scCounts = c.status_counts || {};
  const totalChecks = c.total_checks || 0;
  const waivedCount = (scCounts.INTENTIONAL || 0) + (scCounts.KNOWN_BUG || 0);
  const vBadge = c.undiffed ? "UNDIFFED" : c.verdict_label || c.overall_status;

  const allObs = c.observations || [];
  const filteredObs = allObs.filter((o) => matchesStatusFilter(o, ledState.status));
  const unmatchedShown = filteredObs.filter((o) => !o.matched);
  const matchedShown = filteredObs.filter((o) => o.matched);

  const buildLbl = c.viblivion_run?.build_label || "viblivion";

  let bodyHtml = "";
  if (isExpanded) {
    if (c.undiffed) {
      bodyHtml = `<div class="led-comp-body"><div class="empty-state" style="padding:16px;">Comparison pending diff calculation. <a href="#compare?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Open in Compare</a> to compute.</div></div>`;
    } else {
      const diffBlock = unmatchedShown.length
        ? `<div class="led-section-block">
             <div class="led-section-head is-diff">
               <span>Did Not Match / Localized Diffs (${unmatchedShown.length})</span>
               <span class="mono">REGRESSION ${scCounts.REGRESSION || 0} · NEW_DIFF ${scCounts.NEW_DIFF || 0} · WAIVED ${waivedCount}</span>
             </div>
             <div class="table-wrap">
               <table class="led-table">
                 <thead><tr><th>Layer / Check</th><th>Status / Verdict</th><th>Match %</th><th>Breakdown</th><th>Max Δ</th><th>Note / PR</th><th>Actions</th></tr></thead>
                 <tbody>${renderObservationRows(unmatchedShown, c)}</tbody>
               </table>
             </div>
           </div>`
        : ledState.status && ledState.status !== "MATCH"
          ? ""
          : `<div class="led-section-block"><div class="muted" style="font-size:12px;">Zero unmatched findings in this comparison.</div></div>`;

      const matchBlock = matchedShown.length
        ? `<div class="led-section-block">
             <div class="led-section-head is-match">
               <span>Matched (${matchedShown.length})</span>
               <span class="mono">All assertions within comparable parity threshold</span>
             </div>
             <div class="table-wrap">
               <table class="led-table">
                 <thead><tr><th>Layer / Check</th><th>Status / Verdict</th><th>Match %</th><th>Breakdown</th><th>Max Δ</th><th>Note / PR</th><th>Actions</th></tr></thead>
                 <tbody>${renderObservationRows(matchedShown, c)}</tbody>
               </table>
             </div>
           </div>`
        : "";

      bodyHtml = `<div class="led-comp-body">${diffBlock}${matchBlock}</div>`;
    }
  }

  return `
    <article class="led-comp-card ${isLatest ? "" : "is-older"}" data-cmp-id="${esc(c.id)}">
      <div class="led-comp-head">
        <div class="toolbar" style="gap:8px;">
          <strong class="mono" style="font-size:14px;">${esc(c.scenario_name)}</strong>
          ${
            isLatest
              ? `<span class="badge cmp-badge-latest">LATEST</span>`
              : `<span class="badge cmp-badge-older">OLDER #${rank}/${totalSc}</span>`
          }
          ${c.retail_oracle_stale ? `<span class="badge badge-warn">STALE RETAIL</span>` : ""}
          <span class="cmp-engine-pair">
            <span class="cmp-engine-chip cmp-engine-left"><span class="cmp-side-tag">LEFT</span>Retail #${c.retail_run_id}</span>
            <span class="cmp-vs">vs</span>
            <span class="cmp-engine-chip cmp-engine-right"><span class="cmp-side-tag">RIGHT</span>viblivion #${c.viblivion_run_id} (${esc(buildLbl)})</span>
          </span>
          <span class="mono muted" style="font-size:12px;">${esc(fmtTime(c.compared_at))}</span>
        </div>

        <div class="toolbar" style="margin-left:auto;gap:8px;">
          ${
            c.headline_pct !== null && c.headline_pct !== undefined
              ? `<span class="mono" style="font-size:15px;font-weight:800;color:${pctColorVar(c.headline_pct)};">${Number(c.headline_pct).toFixed(1)}% Parity</span>`
              : ""
          }
          ${badge(c.undiffed ? "queued" : vBadge, vBadge)}
          <a class="btn btn-sm btn-ghost" href="#compare?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Inspect in Compare &rarr;</a>
          <button type="button" class="btn btn-sm led-toggle-btn" data-cid="${esc(c.id)}">
            ${isExpanded ? "Hide Breakdown" : `Breakdown (${c.matched_count} matched · ${c.unmatched_count} diff)`}
          </button>
        </div>
      </div>

      <div class="led-comp-summary">
        <div class="mini-track-row">
          <span class="mini-track-pill">Visual <strong style="color:${pctColorVar(c.visual_pct)};">${fmtPct(c.visual_pct)}</strong></span>
          <span class="mini-track-pill">State+Save <strong style="color:${pctColorVar(c.state_memory_pct)};">${fmtPct(c.state_memory_pct)}</strong></span>
          <span class="mini-track-pill">Audio+Cfg <strong style="color:${pctColorVar(c.audio_config_pct)};">${fmtPct(c.audio_config_pct)}</strong></span>
          <span class="mini-track-pill">Stability/RHI <strong style="color:${pctColorVar(c.stability_rhi_pct)};">${fmtPct(c.stability_rhi_pct)}</strong></span>
        </div>
        <div class="led-bar-wrap">
          <div class="stacked-bar" title="Matched vs Unmatched breakdown for ${esc(c.scenario_name)}">
            <span style="width:${pct(scCounts.MATCH || 0, totalChecks)}; background:var(--emerald);"></span>
            <span style="width:${pct(scCounts.INTENTIONAL || 0, totalChecks)}; background:var(--cyan);"></span>
            <span style="width:${pct(scCounts.KNOWN_BUG || 0, totalChecks)}; background:var(--amber);"></span>
            <span style="width:${pct(scCounts.NEW_DIFF || 0, totalChecks)}; background:var(--coral);"></span>
            <span style="width:${pct(scCounts.REGRESSION || 0, totalChecks)}; background:var(--crimson);"></span>
          </div>
        </div>
        <span class="badge badge-match">Matched: ${c.matched_count} / ${totalChecks}</span>
        <span class="badge ${c.unmatched_count ? "badge-new_diff" : "badge-muted"}">Diffs: ${c.unmatched_count}</span>
        ${waivedCount ? `<span class="badge badge-intentional">Waived: ${waivedCount}</span>` : ""}
      </div>

      ${bodyHtml}
    </article>`;
}

export async function renderLedger(root) {
  const { params } = parseHash();
  const qSc = (params.get("scenario") || "").trim();
  const qBase = Number(params.get("baseline")) || 0;
  const qCand = Number(params.get("candidate")) || 0;
  const hashKey = `${qSc}|${qBase}|${qCand}`;

  if (hashKey !== ledState.lastHashKey) {
    ledState.lastHashKey = hashKey;
    if (qSc) ledState.scenario = qSc;
    if (qBase && qCand) {
      ledState.recency = "all";
      ledState.expandedKeys.add(`${qBase}_${qCand}`);
    }
  }

  const qs = new URLSearchParams({ include_observations: "true", limit: "100" });
  if (qBase && qCand) {
    qs.set("include_baseline", String(qBase));
    qs.set("include_candidate", String(qCand));
  }

  let data = await apiGet(`/api/comparisons?${qs.toString()}`);

  const refreshData = async () => {
    data = await apiGet(`/api/comparisons?${qs.toString()}`);
    drawCards();
  };

  if (!ledState.initializedExpand) {
    ledState.initializedExpand = true;
    for (const c of (data.comparisons || []).filter((x) => x.is_latest_for_scenario).slice(0, 3)) {
      ledState.expandedKeys.add(c.id);
    }
  }

  root.innerHTML = `
    <div class="compare-shell">
      <section class="card">
        <div class="card-header" style="margin-bottom:8px;flex-wrap:wrap;">
          <div>
            <div class="card-title">Findings &amp; Difference Classifications</div>
            <div class="muted" style="font-size:12px;">
              Review unmatched checks per scenario and classify expected differences as <strong>Intentional</strong> or track defects as <strong>Known Bug</strong>
            </div>
          </div>
          <div class="toolbar">
            <input id="led-scenario" class="input" type="search" placeholder="Filter scenario or build..." value="${esc(ledState.scenario)}">
            <select id="led-status" class="select">
              <option value="" ${ledState.status === "" ? "selected" : ""}>All Check Statuses</option>
              <option value="NEEDS_TRIAGE" ${ledState.status === "NEEDS_TRIAGE" ? "selected" : ""}>Needs Review (Unclassified / Reg)</option>
              <option value="REGRESSION" ${ledState.status === "REGRESSION" ? "selected" : ""}>Regression</option>
              <option value="NEW_DIFF" ${ledState.status === "NEW_DIFF" ? "selected" : ""}>Needs Review (NEW_DIFF)</option>
              <option value="KNOWN_BUG" ${ledState.status === "KNOWN_BUG" ? "selected" : ""}>Known Bug</option>
              <option value="INTENTIONAL" ${ledState.status === "INTENTIONAL" ? "selected" : ""}>Intentional Waiver</option>
              <option value="MATCH" ${ledState.status === "MATCH" ? "selected" : ""}>Matched</option>
            </select>
            <div class="segmented" id="led-recency" role="group" aria-label="Comparison history filter">
              <button type="button" class="${ledState.recency === "latest" ? "active" : ""}" data-recency="latest">Latest per Scenario</button>
              <button type="button" class="${ledState.recency === "all" ? "active" : ""}" data-recency="all">All History</button>
            </div>
          </div>
        </div>
        <div class="chip-row" id="led-quick-pills">
          <button type="button" class="chip ${ledState.status === "" ? "active" : ""}" data-lquick="">All Checks</button>
          <button type="button" class="chip ${ledState.status === "NEEDS_TRIAGE" ? "active" : ""}" data-lquick="NEEDS_TRIAGE">Needs Review</button>
          <button type="button" class="chip ${ledState.status === "KNOWN_BUG" ? "active" : ""}" data-lquick="KNOWN_BUG">Known Bugs</button>
          <button type="button" class="chip ${ledState.status === "INTENTIONAL" ? "active" : ""}" data-lquick="INTENTIONAL">Intentional</button>
          <button type="button" class="chip ${ledState.status === "MATCH" ? "active" : ""}" data-lquick="MATCH">Matched</button>
        </div>
      </section>

      <div id="led-cards-host" style="display:flex;flex-direction:column;gap:12px;"></div>
    </div>`;

  const drawCards = () => {
    const host = document.getElementById("led-cards-host");
    if (!host) return;
    const running = data.running || [];
    const allComparisons = data.comparisons || [];
    const needle = ledState.scenario.trim().toLowerCase();

    const filtered = allComparisons.filter((c) => {
      if (ledState.recency === "latest" && !c.is_latest_for_scenario) return false;
      if (needle) {
        const hay = `${c.scenario_name} ${c.viblivion_run?.build_label || ""} ${c.retail_run_id} ${c.viblivion_run_id}`.toLowerCase();
        if (!hay.includes(needle)) return false;
      }
      if (ledState.status) {
        const obs = c.observations || [];
        return obs.some((o) => matchesStatusFilter(o, ledState.status));
      }
      return true;
    });

    const latestList = filtered.filter((c) => c.is_latest_for_scenario);
    const olderList = filtered.filter((c) => !c.is_latest_for_scenario);

    const runningHtml = running.length
      ? `<div class="cmp-live-banner">${running
          .map(
            (r) => `
          <div class="cmp-live-row ${r.status === "queued" ? "is-queued" : ""}">
            <div class="toolbar" style="gap:8px;">
              <span class="cmp-pulse-dot" aria-hidden="true"></span>
              ${badge(r.status === "running" ? "running" : "queued", r.status.toUpperCase())}
              <strong class="mono">${esc(r.scenario_name)}</strong>
              <span class="badge cmp-badge-live">${esc(r.phase)}</span>
            </div>
            <a class="btn btn-sm btn-ghost" href="#live">Watch Live &rarr;</a>
          </div>`
          )
          .join("")}</div>`
      : "";

    const parts = [];
    if (runningHtml) parts.push(runningHtml);
    if (latestList.length) {
      parts.push(
        `<div class="cmp-picker-group-head"><span>Latest Scenario Comparisons (${latestList.length})</span><span class="muted">Active baseline vs latest viblivion run per scenario</span></div>`
      );
      parts.push(...latestList.map(renderComparisonCard));
    }
    if (olderList.length) {
      parts.push(
        `<div class="cmp-picker-group-head" style="margin-top:4px;"><span>Older Scenario Comparisons (${olderList.length})</span><span class="muted">Historical baselines &amp; prior builds</span></div>`
      );
      parts.push(...olderList.map(renderComparisonCard));
    }

    host.innerHTML =
      parts.join("") ||
      `<div class="empty-state">No scenario comparisons match the current filters. Run an A/B test in <strong>Scenarios</strong> or <strong>Live Queue</strong>.</div>`;

    host.querySelectorAll(".led-toggle-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cid = btn.dataset.cid;
        if (ledState.expandedKeys.has(cid)) ledState.expandedKeys.delete(cid);
        else ledState.expandedKeys.add(cid);
        drawCards();
      });
    });

    host.querySelectorAll(".btn-edit").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cmpItem = (data.comparisons || []).find((c) => c.id === btn.dataset.cid);
        const obs = (cmpItem?.observations || []).find(
          (o) => o.signature_id === Number(btn.dataset.sig)
        );
        if (!cmpItem || !obs) return;
        openClassifySignatureModal(obs, cmpItem.scenario_name, refreshData);
      });
    });
  };

  drawCards();

  document.getElementById("led-scenario")?.addEventListener("input", (e) => {
    ledState.scenario = e.target.value;
    drawCards();
  });
  document.getElementById("led-status")?.addEventListener("change", (e) => {
    ledState.status = e.target.value;
    document.querySelectorAll("#led-quick-pills [data-lquick]").forEach((p) => {
      p.classList.toggle("active", (p.dataset.lquick || "") === ledState.status);
    });
    drawCards();
  });
  document.querySelectorAll("#led-quick-pills [data-lquick]").forEach((pill) => {
    pill.addEventListener("click", () => {
      ledState.status = pill.dataset.lquick || "";
      const sel = document.getElementById("led-status");
      if (sel) sel.value = ledState.status;
      document.querySelectorAll("#led-quick-pills [data-lquick]").forEach((p) => {
        p.classList.toggle("active", (p.dataset.lquick || "") === ledState.status);
      });
      drawCards();
    });
  });
  document.querySelectorAll("#led-recency button").forEach((btn) => {
    btn.addEventListener("click", () => {
      ledState.recency = btn.dataset.recency || "latest";
      document.querySelectorAll("#led-recency button").forEach((b) => {
        b.classList.toggle("active", b.dataset.recency === ledState.recency);
      });
      drawCards();
    });
  });
}
