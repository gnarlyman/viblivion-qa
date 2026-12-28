/** Scenarios: catalog of scripted scenarios with launch controls and per-scenario run history. */
import {
  apiGet,
  apiPost,
  badge,
  bindRunSettings,
  briefLock,
  cmpHref,
  cmpRefErrorBadge,
  emptyState,
  enginePair,
  enqueueJob,
  esc,
  fmtRelative,
  fmtTime,
  isAttention,
  launchAbTest,
  pageHeader,
  pctSpan,
  profileTags,
  reconcileRunBuild,
  runSettingsHtml,
  runSettingsPatch,
  showToast,
  statusDotClass,
  tag,
  thumbUrl,
  trackNumbers,
  verdictBadge,
} from "../api.js";

const RS_IDS = {
  build: "sc-build",
  lock60: "sc-lock60",
  shim: "sc-shim",
  iniToggle: "sc-ini-toggle",
  iniPanel: "sc-ini-panel",
  iniText: "sc-ini-text",
  iniStatus: "sc-ini-status",
  iniReset: "sc-ini-reset",
};

const state = {
  coverage: "all", // all | compared | attention | unrun
  subsystem: "",
  status: "",
  sort: "compared_first", // compared_first | lowest_parity | name_asc
  q: "",
  expanded: null,
  scenariosCache: [],
  subsystemsCache: [],
};

function getFilteredAndSortedScenarios() {
  const needle = state.q.trim().toLowerCase();
  const filtered = state.scenariosCache.filter((sc) => {
    if (state.status && sc.status !== state.status) return false;
    if (state.subsystem && sc.subsystem !== state.subsystem) return false;
    const lc = sc.latest_comparison;
    if (state.coverage === "compared" && !lc) return false;
    if (state.coverage === "unrun" && lc) return false;
    if (state.coverage === "attention" && !isAttention(lc)) return false;
    if (needle) {
      const hay = `${sc.name} ${sc.subsystem} ${sc.intent || ""}`.toLowerCase();
      if (!hay.includes(needle)) return false;
    }
    return true;
  });

  filtered.sort((a, b) => {
    const lcA = a.latest_comparison;
    const lcB = b.latest_comparison;
    if (state.sort === "name_asc") return a.name.localeCompare(b.name);
    if (Boolean(lcA) !== Boolean(lcB)) return lcA ? -1 : 1;
    if (state.sort === "lowest_parity" && lcA && lcB) {
      const d = Number(lcA.headline_pct ?? 999) - Number(lcB.headline_pct ?? 999);
      if (d) return d;
    } else if (lcA && lcB) {
      const d = String(lcB.compared_at || "").localeCompare(String(lcA.compared_at || ""));
      if (d) return d;
    }
    return a.name.localeCompare(b.name);
  });
  return filtered;
}

function scenarioRowHtml(sc) {
  const lc = sc.latest_comparison;
  const rOk = sc.latest_retail_ok_run;
  const vOk = sc.latest_viblivion_ok_run;
  const isOpen = state.expanded === sc.name;
  const inspectHref = lc ? cmpHref(lc.retail_run_id, lc.viblivion_run_id) : rOk && vOk ? cmpHref(rOk.id, vOk.id) : "";

  const subThumb = String(sc.subsystem || "—")
    .split(/[_/]/)[0]
    .slice(0, 10);
  const media = lc?.thumb_sha
    ? `<a href="${inspectHref}" class="sc-thumb" title="Open in Compare"><img src="${esc(thumbUrl(lc.thumb_sha))}" alt="" loading="lazy" decoding="async"></a>`
    : `<div class="sc-thumb is-empty mono">${esc(subThumb)}</div>`;

  const result = lc
    ? `<div class="sc-result">
         <div class="sc-result-top">${pctSpan(lc.headline_pct, { cls: "pct-lg" })} ${verdictBadge(lc)} ${profileTags(lc)} ${cmpRefErrorBadge(lc)}</div>
         ${trackNumbers(lc, { compact: true })}
         <div class="muted small" title="${esc(fmtTime(lc.compared_at))}">${esc(fmtRelative(lc.compared_at))} · ${esc(
           lc.viblivion_run?.build_label || "viblivion"
         )}</div>
       </div>`
    : `<div class="sc-result is-empty">
         <span class="muted">${esc(sc.latest_retail_run ? `Retail ${sc.latest_retail_run.status}` : "Not run yet")}</span>
         <span class="muted small mono">${sc.exit_frame} frames · ${(sc.shot_frames || []).length} shots</span>
       </div>`;

  return `
    <article class="sc-row ${isOpen ? "is-open" : ""}" data-name="${esc(sc.name)}">
      <div class="sc-row-main">
        ${media}
        <div class="sc-info">
          <div class="sc-name">
            <span class="status-dot ${statusDotClass(lc)}"></span>
            <strong class="mono">${esc(sc.name)}</strong>
            ${tag(sc.subsystem)}
            ${sc.status !== "confirmed" ? badge(sc.status) : ""}
            ${sc.retail_oracle_stale ? tag("Stale Retail", { tone: "warning", title: "Retail golden predates current oracle settings" }) : ""}
          </div>
          <div class="sc-intent">${esc(sc.intent || "No description.")}</div>
        </div>
        ${result}
        <div class="sc-actions">
          ${inspectHref ? `<a class="btn btn-sm" href="${inspectHref}">Compare</a>` : ""}
          <button type="button" class="btn btn-sm btn-primary btn-run-ab" data-name="${esc(sc.name)}"
            title="Run Retail (if missing or stale) + viblivion, then diff">▶ Run A/B</button>
          <button type="button" class="icon-btn btn-expand" data-name="${esc(sc.name)}" title="${isOpen ? "Hide details" : "Details, history & script"}"
            aria-expanded="${isOpen}">
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="${isOpen ? "M5 12l5-5 5 5" : "M5 8l5 5 5-5"}"/></svg>
          </button>
        </div>
      </div>
      ${isOpen ? `<div class="sc-detail" id="detail-${esc(sc.name)}"><div class="spinner"></div></div>` : ""}
    </article>`;
}

function renderList(root) {
  const all = state.scenariosCache;
  const counts = {
    all: all.length,
    compared: all.filter((s) => s.latest_comparison).length,
    attention: all.filter((s) => isAttention(s.latest_comparison)).length,
    unrun: all.filter((s) => !s.latest_comparison).length,
  };
  const covHost = document.getElementById("sc-coverage");
  if (covHost) {
    covHost.innerHTML = [
      ["all", "All"],
      ["compared", "Compared"],
      ["attention", "Not clean"],
      ["unrun", "Not run"],
    ]
      .map(
        ([k, l]) =>
          `<button type="button" data-cov="${k}" class="${state.coverage === k ? "active" : ""}">${l} <span class="count">${counts[k]}</span></button>`
      )
      .join("");
    covHost.querySelectorAll("[data-cov]").forEach((btn) =>
      btn.addEventListener("click", () => {
        state.coverage = btn.dataset.cov;
        renderList(root);
      })
    );
  }

  const list = getFilteredAndSortedScenarios();
  const countEl = document.getElementById("sc-shown-count");
  if (countEl) countEl.textContent = `${list.length} of ${all.length}`;

  const host = document.getElementById("sc-list");
  if (!host) return;
  host.innerHTML = list.length ? list.map(scenarioRowHtml).join("") : emptyState("No scenarios match these filters.");

  host.querySelectorAll(".btn-expand").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.expanded = state.expanded === btn.dataset.name ? null : btn.dataset.name;
      renderList(root);
    })
  );
  host.querySelectorAll(".btn-run-ab").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const res = await launchAbTest(btn.dataset.name);
      if (res) briefLock(btn);
    })
  );

  if (state.expanded) loadScenarioDetail(root, state.expanded);
}

export async function renderScenarios(root) {
  const [data, buildsResp] = await Promise.all([apiGet("/api/scenarios?compact=true"), apiGet("/api/builds?compact=true&limit=50")]);
  state.scenariosCache = data.scenarios || [];
  state.subsystemsCache = data.subsystems || [];
  const readyBuilds = (buildsResp.builds || []).filter((b) => b.engine_kind === "viblivion" && b.status === "ready");
  reconcileRunBuild(readyBuilds);

  root.innerHTML = `
    ${pageHeader({
      title: "Scenarios",
      subtitle: "Scripted scenarios run identically on Retail and viblivion. Launch A/B tests here; launches use the run settings below.",
    })}

    <section class="card toolbar-card">
      <div class="toolbar-row">
        <input id="sc-search" class="input grow" type="search" placeholder="Search name, subsystem or description…" value="${esc(
          state.q
        )}" autocomplete="off">
        <div class="segmented" id="sc-coverage"></div>
        <select id="sc-sub" class="select" aria-label="Subsystem">
          <option value="">All subsystems</option>
          ${state.subsystemsCache
            .map((s) => `<option value="${esc(s)}" ${state.subsystem === s ? "selected" : ""}>${esc(s)}</option>`)
            .join("")}
        </select>
        <select id="sc-sort" class="select" aria-label="Sort">
          <option value="compared_first" ${state.sort === "compared_first" ? "selected" : ""}>Recently compared</option>
          <option value="lowest_parity" ${state.sort === "lowest_parity" ? "selected" : ""}>Lowest parity</option>
          <option value="name_asc" ${state.sort === "name_asc" ? "selected" : ""}>Name</option>
        </select>
        <select id="sc-status" class="select" aria-label="Scenario status">
          <option value="">Any status</option>
          ${["confirmed", "unconfirmed", "needs_work", "invalid"]
            .map((s) => `<option value="${s}" ${state.status === s ? "selected" : ""}>${esc(s.replace("_", " "))}</option>`)
            .join("")}
        </select>
      </div>
      <div class="toolbar-row is-sub">
        <span class="field-label">Run settings</span>
        ${runSettingsHtml(RS_IDS, { builds: readyBuilds })}
        <span class="spacer"></span>
        <span id="sc-shown-count" class="muted small mono"></span>
      </div>
    </section>

    <section id="sc-list" class="sc-list"></section>
  `;

  bindRunSettings(RS_IDS);
  document.getElementById("sc-search")?.addEventListener("input", (e) => {
    state.q = e.target.value;
    renderList(root);
  });
  document.getElementById("sc-sort")?.addEventListener("change", (e) => {
    state.sort = e.target.value;
    renderList(root);
  });
  document.getElementById("sc-status")?.addEventListener("change", (e) => {
    state.status = e.target.value;
    renderList(root);
  });
  document.getElementById("sc-sub")?.addEventListener("change", (e) => {
    state.subsystem = e.target.value;
    renderList(root);
  });

  renderList(root);
}

async function loadScenarioDetail(root, name) {
  const el = document.getElementById(`detail-${name}`);
  if (!el) return;
  try {
    const det = await apiGet(`/api/scenarios/${encodeURIComponent(name)}`);
    const sc = det.scenario;
    const cmps = det.comparisons || [];
    const shots = (sc.shot_frames || []).map((f) => `f${f}`).join(", ");

    const historyHtml = cmps.length
      ? `<div class="table-wrap"><table class="data-table">
           <thead><tr><th>Pair</th><th class="num">Parity</th><th class="num">Visual</th><th class="num">State/Save</th><th class="num">Audio/Cfg</th><th class="num">Stability</th><th>Checks</th><th>Profile</th><th>Compared</th></tr></thead>
           <tbody>${cmps
             .map(
               (c) => `
               <tr class="is-clickable" data-href="${cmpHref(c.retail_run_id, c.viblivion_run_id)}">
                 <td>${enginePair(c.retail_run_id, c.viblivion_run_id, c.viblivion_run?.build_label || "")}${
                   c.is_latest_for_scenario ? ` ${tag("latest", { tone: "info" })}` : ""
                 } ${cmpRefErrorBadge(c)}</td>
                 <td class="num">${pctSpan(c.headline_pct)}</td>
                 <td class="num">${pctSpan(c.visual_pct)}</td>
                 <td class="num">${pctSpan(c.state_memory_pct)}</td>
                 <td class="num">${pctSpan(c.audio_config_pct)}</td>
                 <td class="num">${pctSpan(c.stability_rhi_pct)}</td>
                 <td class="mono">${c.matched_count}/${c.total_checks}</td>
                 <td>${profileTags(c)}</td>
                 <td class="muted" title="${esc(fmtTime(c.compared_at))}">${esc(fmtRelative(c.compared_at))}</td>
               </tr>`
             )
             .join("")}</tbody></table></div>`
      : `<div class="muted">No comparisons yet.</div>`;

    el.innerHTML = `
      <div class="sc-detail-grid">
        <div class="sc-detail-main">
          <div class="detail-facts mono">
            <span><span class="muted">exit</span> f${sc.exit_frame}</span>
            <span><span class="muted">world anchor</span> f${sc.world_anchor_frame}</span>
            <span><span class="muted">shots</span> ${esc(shots || "none")}</span>
          </div>
          <h3 class="sub-title">Comparison history</h3>
          ${historyHtml}
          <details class="disclosure">
            <summary>Scenario script</summary>
            <pre class="code-pre">${esc(det.script_text)}</pre>
          </details>
        </div>
        <div class="sc-detail-side">
          <h3 class="sub-title">Other launches</h3>
          <div class="btn-stack">
            <button class="btn btn-sm sc-fresh-both">↻ A/B with fresh Retail golden</button>
            <button class="btn btn-sm sc-run-vib-only">viblivion only (+ diff)</button>
            <button class="btn btn-sm sc-run-retail-only">Retail golden only</button>
          </div>
          <details class="disclosure">
            <summary>Status &amp; note <span class="muted">· ${esc(sc.status)}</span></summary>
            <div class="form-stack" style="margin-top:8px;">
              <input id="note-${esc(name)}" class="input" placeholder="Note…" value="${esc(sc.owner_note || "")}">
              <div class="btn-row">
                ${["confirmed", "needs_work", "invalid"]
                  .map(
                    (s) =>
                      `<button class="btn btn-sm ${sc.status === s ? "is-selected" : "btn-ghost"} sc-set-status" data-status="${s}">${esc(
                        s.replace("_", " ")
                      )}</button>`
                  )
                  .join("")}
              </div>
            </div>
          </details>
        </div>
      </div>`;

    el.querySelectorAll("tr[data-href]").forEach((tr) =>
      tr.addEventListener("click", () => {
        location.hash = tr.dataset.href;
      })
    );
    el.querySelector(".sc-fresh-both")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      if (await launchAbTest(name, { freshRetail: true })) briefLock(btn);
    });
    el.querySelector(".sc-run-vib-only")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      const patch = runSettingsPatch();
      if (patch === null) return;
      if (await enqueueJob("viblivion_run", { scenario: name, auto_compare: true, ...patch }, { priority: 70, label: `viblivion run ${name}` })) {
        briefLock(btn);
      }
    });
    el.querySelector(".sc-run-retail-only")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      const patch = runSettingsPatch({ includeFps: false, includeBuild: false });
      if (patch === null) return;
      if (await enqueueJob("retail_capture", { scenario: name, ...patch }, { priority: 65, label: `Retail capture ${name}` })) {
        briefLock(btn);
      }
    });
    el.querySelectorAll(".sc-set-status").forEach((b) =>
      b.addEventListener("click", async () => {
        const note = document.getElementById(`note-${name}`)?.value ?? "";
        try {
          const resp = await apiPost(`/api/scenarios/${encodeURIComponent(name)}/status`, {
            status: b.dataset.status,
            owner_note: note,
          });
          const idx = state.scenariosCache.findIndex((x) => x.name === name);
          if (idx >= 0 && resp.scenario) state.scenariosCache[idx] = { ...state.scenariosCache[idx], ...resp.scenario };
          showToast(`${name}: ${b.dataset.status.replace("_", " ")}`, "ok");
          renderList(root);
        } catch (err) {
          showToast(err.message || "Failed to update", "fail");
        }
      })
    );
  } catch (err) {
    el.innerHTML = `<div class="text-danger">Failed to load details: ${esc(err.message)}</div>`;
  }
}
