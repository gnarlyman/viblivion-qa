import {
  apiGet,
  apiPost,
  badge,
  buildRunSettingsPayload,
  esc,
  fmtPct,
  fmtRelative,
  fmtTime,
  parseIniOverridesText,
  pctColorVar,
  showToast,
  thumbUrl,
} from "../api.js";

const state = {
  coverage: "all", // "all" | "compared" | "review" | "unrun"
  subsystem: "",
  status: "",
  sort: "compared_first", // "compared_first" | "lowest_parity" | "name_asc"
  q: "",
  buildId: "",
  lock60Fps: false,
  useShim: false,
  iniOverridesText: "",
  settingsOpen: false,
  expanded: null,
  scenariosCache: [],
  subsystemsCache: [],
  readyBuildsCache: [],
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

function isNeedsReview(sc) {
  const lc = sc.latest_comparison;
  if (!lc) return false;
  return Boolean(
    lc.needs_triage_count > 0 ||
      lc.hard_gate_failed ||
      lc.undiffed ||
      (lc.headline_pct !== null && lc.headline_pct !== undefined && Number(lc.headline_pct) < 95.0)
  );
}

function getFilteredAndSortedScenarios() {
  const needle = state.q.trim().toLowerCase();
  const filtered = state.scenariosCache.filter((sc) => {
    if (state.status && sc.status !== state.status) return false;
    if (state.subsystem && sc.subsystem !== state.subsystem) return false;
    const hasCmp = Boolean(sc.latest_comparison);
    if (state.coverage === "compared" && !hasCmp) return false;
    if (state.coverage === "unrun" && hasCmp) return false;
    if (state.coverage === "review" && !isNeedsReview(sc)) return false;
    if (needle) {
      const hay = `${sc.name} ${sc.subsystem} ${sc.intent || ""}`.toLowerCase();
      if (!hay.includes(needle)) return false;
    }
    return true;
  });

  filtered.sort((a, b) => {
    const lcA = a.latest_comparison;
    const lcB = b.latest_comparison;
    if (state.sort === "name_asc") {
      return a.name.localeCompare(b.name);
    }
    if (state.sort === "lowest_parity") {
      if (Boolean(lcA) !== Boolean(lcB)) return lcA ? -1 : 1;
      if (lcA && lcB) {
        const pA = lcA.headline_pct ?? 999;
        const pB = lcB.headline_pct ?? 999;
        if (pA !== pB) return Number(pA) - Number(pB);
      }
      return a.name.localeCompare(b.name);
    }
    // compared_first: compared scenarios ordered by recency, then unrun alphabetically
    if (Boolean(lcA) !== Boolean(lcB)) return lcA ? -1 : 1;
    if (lcA && lcB) {
      return (
        String(lcB.compared_at || "").localeCompare(String(lcA.compared_at || "")) ||
        a.name.localeCompare(b.name)
      );
    }
    return a.name.localeCompare(b.name);
  });

  return filtered;
}

function renderScenarioCard(sc) {
  const rOk = sc.latest_retail_ok_run;
  const vOk = sc.latest_viblivion_ok_run;
  const lc = sc.latest_comparison;
  const hasFreshRetail = Boolean(rOk && !sc.retail_oracle_stale);
  const isOpen = state.expanded === sc.name;

  const thumbSha = lc?.thumb_sha;
  const mediaHtml = thumbSha
    ? `<a href="#compare?baseline=${lc.retail_run_id}&candidate=${lc.viblivion_run_id}" class="sc-card-thumb-link" title="Inspect in Compare">
         <img class="sc-card-thumb" src="${esc(thumbUrl(thumbSha))}" alt="" loading="lazy" decoding="async">
       </a>`
    : `<div class="sc-card-thumb is-empty mono">${esc((sc.subsystem || "sc").slice(0, 4))}</div>`;

  let paritySummaryHtml;
  if (lc) {
    const vLbl = lc.undiffed ? "UNDIFFED" : lc.verdict_label || lc.overall_status;
    const isShim = lc.parity_profile === "shim_60hz" || lc.viblivion_run?.harness_mode === "shim";
    const is60 = !isShim && (lc.parity_profile === "60hz_parity" || lc.viblivion_run?.parity_fps === 60);
    const iniCnt = Object.keys(lc.viblivion_run?.ini_overrides || {}).length;
    paritySummaryHtml = `
      <div class="sc-card-score">
        ${
          lc.headline_pct !== null && lc.headline_pct !== undefined
            ? `<span class="sc-card-pct mono" style="color:${pctColorVar(lc.headline_pct)};">${Number(lc.headline_pct).toFixed(1)}%</span>`
            : ""
        }
        ${badge(lc.undiffed ? "queued" : vLbl)}
        ${isShim ? `<span class="badge badge-match" title="Tier-2 SDL2 proxy shim (virtual 60 Hz clock + raw input replay)">Shim 60Hz</span>` : ""}
        ${is60 ? `<span class="badge badge-intentional" title="viblivion Display:iMaxFPS=60">60 FPS</span>` : ""}
        ${iniCnt > 0 ? `<span class="badge badge-muted" title="Custom INI overrides">${iniCnt} INI</span>` : ""}
        <span class="mono muted" style="font-size:11px;" title="${esc(fmtTime(lc.compared_at))}">
          Vis ${fmtPct(lc.visual_pct)} &middot; State/Save ${fmtPct(lc.state_memory_pct)} &middot; ${esc(fmtRelative(lc.compared_at))}
        </span>
      </div>`;
  } else {
    const rState = sc.latest_retail_run ? `Retail: ${sc.latest_retail_run.status}` : "Not tested yet";
    paritySummaryHtml = `<span class="muted mono" style="font-size:12px;">${esc(rState)} &middot; exit@${sc.exit_frame} (${(sc.shot_frames || []).length} shots)</span>`;
  }

  const inspectHref = lc
    ? `#compare?baseline=${lc.retail_run_id}&candidate=${lc.viblivion_run_id}`
    : rOk && vOk
      ? `#compare?baseline=${rOk.id}&candidate=${vOk.id}`
      : "";

  return `
    <div class="scenario-card ${lc ? "has-comparison" : ""}" data-name="${esc(sc.name)}">
      <div class="sc-card-row">
        ${mediaHtml}
        <div class="sc-card-info">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong class="mono" style="font-size:14.5px;">${esc(sc.name)}</strong>
            <span class="badge badge-muted">${esc(sc.subsystem)}</span>
            ${sc.status !== "confirmed" ? badge(sc.status) : ""}
            ${sc.retail_oracle_stale ? `<span class="badge badge-warn" title="Retail Golden predates latest oracle settings">Stale Retail</span>` : ""}
          </div>
          <div class="sc-card-intent">${esc(sc.intent || "No scenario description.")}</div>
          ${paritySummaryHtml}
        </div>

        <div class="toolbar" style="margin-left:auto;align-self:center;">
          ${
            inspectHref
              ? `<a class="btn btn-sm btn-primary" href="${inspectHref}">Inspect Diff &rarr;</a>`
              : ""
          }
          <button
            type="button"
            class="btn btn-sm ${inspectHref ? "" : "btn-primary"} btn-run-ab"
            data-name="${esc(sc.name)}"
            title="Runs Retail Golden (if missing or stale) + viblivion 64-bit + updates Visual/State/Save Diff"
          >&#9654; ${hasFreshRetail ? "Re-run A/B" : "Run A/B Test"}</button>
          ${
            hasFreshRetail
              ? `<button type="button" class="btn btn-sm btn-ghost btn-fresh-both" data-name="${esc(sc.name)}" title="Force fresh Retail 32-bit + viblivion 64-bit runs before diffing">&#8635; Fresh Both</button>`
              : ""
          }
          <button type="button" class="btn btn-sm btn-ghost btn-expand" data-name="${esc(sc.name)}">${
            isOpen ? "Hide" : "Script & Runs"
          }</button>
        </div>
      </div>
      ${isOpen ? `<div class="scenario-detail" id="detail-${esc(sc.name)}">Loading script &amp; history&hellip;</div>` : ""}
    </div>`;
}

function renderListAndPills(root) {
  const all = state.scenariosCache;
  const comparedCnt = all.filter((s) => Boolean(s.latest_comparison)).length;
  const reviewCnt = all.filter((s) => isNeedsReview(s)).length;
  const unrunCnt = all.length - comparedCnt;

  const covHost = document.getElementById("sc-coverage-pills");
  if (covHost) {
    const items = [
      ["all", `All (${all.length})`],
      ["compared", `Compared (${comparedCnt})`],
      ["review", `Needs Review (${reviewCnt})`],
      ["unrun", `Not Tested Yet (${unrunCnt})`],
    ];
    covHost.innerHTML = items
      .map(
        ([k, lbl]) =>
          `<button type="button" class="chip ${state.coverage === k ? "active" : ""}" data-cov="${k}">${esc(lbl)}</button>`
      )
      .join("");
    covHost.querySelectorAll("[data-cov]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.coverage = btn.dataset.cov || "all";
        renderListAndPills(root);
      });
    });
  }

  const subHost = document.getElementById("sc-sub-chips");
  if (subHost) {
    subHost.innerHTML = ["", ...state.subsystemsCache]
      .map(
        (s) =>
          `<button type="button" class="chip ${state.subsystem === s ? "active" : ""}" data-sub="${esc(s)}">${
            s ? esc(s) : "All Subsystems"
          }</button>`
      )
      .join("");
    subHost.querySelectorAll("[data-sub]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.subsystem = btn.dataset.sub || "";
        renderListAndPills(root);
      });
    });
  }

  const list = getFilteredAndSortedScenarios();
  const countEl = document.getElementById("sc-shown-count");
  if (countEl) {
    countEl.textContent = `Showing ${list.length} of ${all.length} scenarios`;
  }

  const host = document.getElementById("sc-cards-host");
  if (!host) return;
  host.innerHTML = list.length
    ? list.map(renderScenarioCard).join("")
    : `<div class="empty-state">No scenarios match the current search or filter.</div>`;

  const selectedBuildId = () => (state.buildId ? Number(state.buildId) : null);
  const readSettingsPatch = (includeFps = true) => {
    const built = buildRunSettingsPayload({
      lock60: state.lock60Fps,
      useShim: state.useShim,
      iniText: state.iniOverridesText,
      includeFps,
    });
    if (built.error) {
      showToast(`Invalid INI override: ${built.error}`, "fail");
      return null;
    }
    return built.patch;
  };

  host.querySelectorAll(".btn-expand").forEach((btn) =>
    btn.addEventListener("click", () => {
      const name = btn.dataset.name;
      state.expanded = state.expanded === name ? null : name;
      renderListAndPills(root);
    })
  );

  host.querySelectorAll(".btn-run-ab").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const patch = readSettingsPatch(true);
      if (patch === null) return;
      const name = btn.dataset.name;
      briefLock(btn, "Queued...");
      const res = await apiPost("/api/jobs", {
        kind: "scenario_ab_test",
        payload: { scenario: name, build_id: selectedBuildId(), refresh_retail: false, ...patch },
        priority: 75,
      });
      showToast(`Started live A/B test #${res.job_id} for ${name}${patch.harness_mode === "shim" ? " (Shim 60Hz)" : patch.parity_fps === 60 ? " (60 FPS)" : ""}`, "ok", {
        label: "Run & Queue \u2192",
        href: "#live",
      });
    })
  );

  host.querySelectorAll(".btn-fresh-both").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const patch = readSettingsPatch(true);
      if (patch === null) return;
      const name = btn.dataset.name;
      briefLock(btn, "Queued...");
      const res = await apiPost("/api/jobs", {
        kind: "scenario_ab_test",
        payload: { scenario: name, build_id: selectedBuildId(), refresh_retail: true, ...patch },
        priority: 75,
      });
      showToast(`Started fresh Retail + viblivion A/B test #${res.job_id} for ${name}${patch.harness_mode === "shim" ? " (Shim 60Hz)" : patch.parity_fps === 60 ? " (60 FPS)" : ""}`, "ok", {
        label: "Run & Queue \u2192",
        href: "#live",
      });
    })
  );

  if (state.expanded) {
    loadScenarioDetail(root, state.expanded);
  }
}

export async function renderScenarios(root) {
  const [data, buildsResp] = await Promise.all([
    apiGet("/api/scenarios"),
    apiGet("/api/builds?limit=50"),
  ]);
  state.scenariosCache = data.scenarios || [];
  state.subsystemsCache = data.subsystems || [];
  state.readyBuildsCache = (buildsResp.builds || []).filter(
    (b) => b.engine_kind === "viblivion" && b.status === "ready"
  );
  if (state.buildId && !state.readyBuildsCache.some((b) => String(b.id) === String(state.buildId))) {
    state.buildId = "";
  }

  const readyBuilds = state.readyBuildsCache;
  const buildOpts = [
    `<option value="">Target: Latest Ready Build${
      readyBuilds[0] ? ` (#${readyBuilds[0].id} · ${esc(readyBuilds[0].label)})` : ""
    }</option>`,
    ...readyBuilds.map(
      (b) =>
        `<option value="${b.id}" ${String(state.buildId) === String(b.id) ? "selected" : ""}>Target: #${
          b.id
        } · ${esc(b.label || b.branch || "viblivion")}</option>`
    ),
  ].join("");

  const parsedIni = parseIniOverridesText(state.iniOverridesText);
  const iniBtnLabel = parsedIni.error
    ? "INI Overrides: Invalid"
    : parsedIni.count > 0
      ? `INI Overrides: ${parsedIni.count} custom`
      : "INI Overrides: Defaults";
  const iniStatusText = parsedIni.error
    ? parsedIni.error
    : parsedIni.count > 0
      ? `${parsedIni.count} custom override(s) active on next run`
      : "Defaults active (no extra INI overrides)";

  root.innerHTML = `
    <div class="card" style="display:flex;flex-direction:column;gap:10px;">
      <div class="toolbar" style="justify-content:space-between;">
        <div class="toolbar">
          <input
            id="sc-search"
            class="input"
            type="search"
            placeholder="Search scenario name, subsystem, or intent..."
            value="${esc(state.q)}"
            style="min-width:270px;"
            autocomplete="off"
          >
          <select id="sc-sort" class="select" aria-label="Sort scenarios">
            <option value="compared_first" ${state.sort === "compared_first" ? "selected" : ""}>Sort: Compared &amp; Recent First</option>
            <option value="lowest_parity" ${state.sort === "lowest_parity" ? "selected" : ""}>Sort: Lowest Parity First</option>
            <option value="name_asc" ${state.sort === "name_asc" ? "selected" : ""}>Sort: Name (A&ndash;Z)</option>
          </select>
          <select id="sc-status" class="select" aria-label="Review status">
            <option value="">All Review Statuses</option>
            <option value="confirmed" ${state.status === "confirmed" ? "selected" : ""}>Confirmed</option>
            <option value="unconfirmed" ${state.status === "unconfirmed" ? "selected" : ""}>Unconfirmed</option>
            <option value="needs_work" ${state.status === "needs_work" ? "selected" : ""}>Needs Work</option>
            <option value="invalid" ${state.status === "invalid" ? "selected" : ""}>Invalid</option>
          </select>
          <select id="sc-build" class="select mono" title="Target viblivion build for Run A/B Test">${buildOpts}</select>
          <label class="toggle-pill" title="Cap viblivion Display:iMaxFPS to 60 (unchecked = default unlocked FPS)">
            <input id="sc-lock60" type="checkbox" ${state.lock60Fps ? "checked" : ""} ${state.useShim ? "disabled" : ""}>
            <span>Lock 60 FPS</span>
          </label>
          <label class="toggle-pill" title="Tier-2 SDL2 proxy shim: virtual fixed 60 Hz clock + raw input replay">
            <input id="sc-shim" type="checkbox" ${state.useShim ? "checked" : ""}>
            <span>Shim 60Hz</span>
          </label>
          <button id="sc-ini-toggle" type="button" class="btn btn-sm ${parsedIni.count > 0 ? "" : "btn-ghost"}" title="Optional per-run INI overrides (empty = default settings)">${esc(iniBtnLabel)}</button>
        </div>
        <span id="sc-shown-count" class="mono muted" style="font-size:12px;"></span>
      </div>

      <div id="sc-ini-panel" class="ini-override-panel ${state.settingsOpen ? "" : "hidden"}">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <strong style="font-size:12.5px;">Optional Sandbox INI Overrides</strong>
          <div class="toolbar">
            <span id="sc-ini-status" class="mono ${parsedIni.error ? "text-danger" : "muted"}" style="font-size:11.5px;">${esc(iniStatusText)}</span>
            <button id="sc-ini-reset" type="button" class="btn btn-sm btn-ghost">Reset to Defaults</button>
          </div>
        </div>
        <textarea
          id="sc-ini-text"
          class="textarea ini-textarea"
          rows="3"
          placeholder="Optional Section:Key=Value overrides (one per line, e.g. BlurShaderHDR:bDoHighDynamicRange=0). Leave blank for defaults."
        >${esc(state.iniOverridesText)}</textarea>
      </div>

      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div class="chip-row" id="sc-coverage-pills"></div>
        <div class="chip-row" id="sc-sub-chips"></div>
      </div>
    </div>

    <div id="sc-cards-host" style="display:flex;flex-direction:column;gap:10px;"></div>
  `;

  const syncScIniUi = () => {
    const p = parseIniOverridesText(state.iniOverridesText);
    const btn = document.getElementById("sc-ini-toggle");
    const st = document.getElementById("sc-ini-status");
    if (btn) {
      btn.textContent = p.error
        ? "INI Overrides: Invalid"
        : p.count > 0
          ? `INI Overrides: ${p.count} custom`
          : "INI Overrides: Defaults";
      btn.classList.toggle("btn-ghost", p.count === 0 && !p.error);
    }
    if (st) {
      st.textContent = p.error
        ? p.error
        : p.count > 0
          ? `${p.count} custom override(s) active on next run`
          : "Defaults active (no extra INI overrides)";
      st.style.color = p.error ? "var(--coral)" : "";
    }
  };

  document.getElementById("sc-search")?.addEventListener("input", (e) => {
    state.q = e.target.value;
    renderListAndPills(root);
  });
  document.getElementById("sc-sort")?.addEventListener("change", (e) => {
    state.sort = e.target.value;
    renderListAndPills(root);
  });
  document.getElementById("sc-status")?.addEventListener("change", (e) => {
    state.status = e.target.value;
    renderListAndPills(root);
  });
  document.getElementById("sc-build")?.addEventListener("change", (e) => {
    state.buildId = e.target.value;
  });
  document.getElementById("sc-lock60")?.addEventListener("change", (e) => {
    state.lock60Fps = Boolean(e.target.checked);
  });
  document.getElementById("sc-shim")?.addEventListener("change", (e) => {
    state.useShim = Boolean(e.target.checked);
    const cb60 = document.getElementById("sc-lock60");
    if (cb60) {
      if (state.useShim) {
        state.lock60Fps = false;
        cb60.checked = false;
      }
      cb60.disabled = state.useShim;
    }
  });
  document.getElementById("sc-ini-toggle")?.addEventListener("click", () => {
    state.settingsOpen = !state.settingsOpen;
    document.getElementById("sc-ini-panel")?.classList.toggle("hidden", !state.settingsOpen);
  });
  document.getElementById("sc-ini-text")?.addEventListener("input", (e) => {
    state.iniOverridesText = e.target.value;
    syncScIniUi();
  });
  document.getElementById("sc-ini-reset")?.addEventListener("click", () => {
    state.lock60Fps = false;
    state.useShim = false;
    state.iniOverridesText = "";
    const cb = document.getElementById("sc-lock60");
    if (cb) {
      cb.checked = false;
      cb.disabled = false;
    }
    const cbShim = document.getElementById("sc-shim");
    if (cbShim) cbShim.checked = false;
    const ta = document.getElementById("sc-ini-text");
    if (ta) ta.value = "";
    syncScIniUi();
  });

  renderListAndPills(root);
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
             <thead><tr><th>Run</th><th>Retail vs viblivion</th><th>Checks / Tracks</th><th>Parity</th><th>Compared</th><th></th></tr></thead>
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
                   const fpsBadge =
                     c.parity_profile === "shim_60hz" || c.viblivion_run?.harness_mode === "shim"
                       ? ` <span class="badge badge-match">Shim 60Hz</span>`
                       : c.parity_profile === "60hz_parity" || c.viblivion_run?.parity_fps === 60
                         ? ` <span class="badge badge-intentional">60 FPS</span>`
                         : "";
                   return `
                     <tr>
                       <td>${c.is_latest_for_scenario ? `<span class="badge cmp-badge-latest">Latest</span>` : `<span class="badge cmp-badge-older">#${rank}/${total}</span>`}</td>
                       <td class="mono">Retail #${c.retail_run_id} vs viblivion #${c.viblivion_run_id} <span class="muted">(${esc(c.viblivion_run?.build_label || "")})</span>${fpsBadge}</td>
                       <td class="mono">${c.matched_count}/${c.total_checks} ok · Vis ${fmtPct(c.visual_pct)} · Save/St ${fmtPct(c.state_memory_pct)}</td>
                       <td class="mono">${parityCell}</td>
                       <td class="muted">${fmtTime(c.compared_at)}</td>
                       <td>
                         <div class="toolbar" style="gap:6px;flex-wrap:nowrap;">
                           <a class="btn btn-sm btn-ghost" href="#compare?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Inspect</a>
                           <a class="btn btn-sm btn-ghost" href="#ledger?baseline=${c.retail_run_id}&candidate=${c.viblivion_run_id}">Findings</a>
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
          <span class="muted" style="font-size:12px;">Single-engine runs:</span>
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
      const built = buildRunSettingsPayload({
        lock60: state.lock60Fps,
        useShim: state.useShim,
        iniText: state.iniOverridesText,
        includeFps: true,
      });
      if (built.error) {
        showToast(`Invalid INI override: ${built.error}`, "fail");
        return;
      }
      briefLock(ev.currentTarget, "Queued...");
      const res = await apiPost("/api/jobs", {
        kind: "viblivion_run",
        payload: {
          scenario: name,
          build_id: state.buildId ? Number(state.buildId) : null,
          auto_compare: true,
          ...built.patch,
        },
        priority: 70,
      });
      showToast(`Queued viblivion-only run #${res.job_id} for ${name}${built.patch.parity_fps === 60 ? " (60 FPS)" : ""}`, "ok", {
        label: "Run & Queue \u2192",
        href: "#live",
      });
    });
    el.querySelector(".sc-run-retail-only")?.addEventListener("click", async (ev) => {
      const built = buildRunSettingsPayload({
        lock60: false,
        iniText: state.iniOverridesText,
        includeFps: false,
      });
      if (built.error) {
        showToast(`Invalid INI override: ${built.error}`, "fail");
        return;
      }
      briefLock(ev.currentTarget, "Queued...");
      const res = await apiPost("/api/jobs", {
        kind: "retail_capture",
        payload: { scenario: name, ...built.patch },
        priority: 65,
      });
      showToast(`Queued Retail-only capture #${res.job_id} for ${name}`, "ok", {
        label: "Run & Queue \u2192",
        href: "#live",
      });
    });
    el.querySelectorAll(".sc-set-status").forEach((b) =>
      b.addEventListener("click", async () => {
        const note = document.getElementById(`note-${name}`)?.value ?? "";
        const resp = await apiPost(`/api/scenarios/${encodeURIComponent(name)}/status`, {
          status: b.dataset.status,
          owner_note: note,
        });
        const idx = state.scenariosCache.findIndex((x) => x.name === name);
        if (idx >= 0 && resp.scenario) {
          state.scenariosCache[idx] = { ...state.scenariosCache[idx], ...resp.scenario };
        }
        showToast(`${name} marked ${b.dataset.status}`, "ok");
        renderListAndPills(root);
      })
    );
  } catch (err) {
    el.innerHTML = `<span class="muted">Failed to load detail: ${esc(err.message)}</span>`;
  }
}
