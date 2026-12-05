import {
  apiGet,
  apiPost,
  badge,
  closeModal,
  esc,
  fmtPct,
  fmtRelative,
  fmtTime,
  openModal,
  parseHash,
  pctColorVar,
  replaceHashQuiet,
  showToast,
  thumbUrl,
} from "../api.js";

const cmpReportCache = new Map(); // "base_cand" -> report JSON
const inflightReports = new Map(); // "base_cand" -> Promise
const preloadedImages = new Map(); // sha -> HTMLImageElement

const viewState = {
  mode: 1, // 1: Side-by-Side, 2: Retail, 3: viblivion, 4: Diff x4, 5: Blink, 6: Split Wipe, 7: Overlay
  subTab: "visual", // "visual" | "state" | "subsys" | "checks"
  shotIndex: 0,
  boxIndex: -1,
  showExempt: true,
  spacePeekRetail: false,
  zoom: 1.0,
  panX: 0,
  panY: 0,
  blinkOnA: true,
  blinkMs: 450,
  wipePct: 50,
  overlayAlpha: 0.5,
  blinkTimer: null,
  liveRefreshTimer: null,
  hoverPrefetchTimer: null,
  imgA: null,
  imgB: null,
  imgDiff: null,
  readCtxA: null,
  readCtxB: null,
  cmpData: null,
  comparisons: [],
  running: [],
  scenarios: [],
  scenarioGroups: [],
  activeScenario: "",
  activeItem: null,
  sidebarCollapsed: false,
  sidebarFilter: "compared", // "compared" | "review" | "all"
  sidebarQuery: "",
  rerunLock60: false,
  rerunShim: false,
  baseId: 0,
  candId: 0,
  loadSeq: 0,
  keyHandler: null,
  keyUpHandler: null,
  mouseUpHandler: null,
};

function clearListeners() {
  if (viewState.blinkTimer) {
    clearInterval(viewState.blinkTimer);
    viewState.blinkTimer = null;
  }
  if (viewState.liveRefreshTimer) {
    clearTimeout(viewState.liveRefreshTimer);
    viewState.liveRefreshTimer = null;
  }
  if (viewState.hoverPrefetchTimer) {
    clearTimeout(viewState.hoverPrefetchTimer);
    viewState.hoverPrefetchTimer = null;
  }
  if (viewState.keyHandler) {
    window.removeEventListener("keydown", viewState.keyHandler);
    viewState.keyHandler = null;
  }
  if (viewState.keyUpHandler) {
    window.removeEventListener("keyup", viewState.keyUpHandler);
    viewState.keyUpHandler = null;
  }
  if (viewState.mouseUpHandler) {
    window.removeEventListener("mouseup", viewState.mouseUpHandler);
    viewState.mouseUpHandler = null;
  }
  viewState.spacePeekRetail = false;
}

function cacheKey(baseId, candId) {
  return `${baseId}_${candId}`;
}

function storeReportCache(key, data) {
  if (cmpReportCache.has(key)) cmpReportCache.delete(key);
  cmpReportCache.set(key, data);
  while (cmpReportCache.size > 32) {
    const oldest = cmpReportCache.keys().next().value;
    cmpReportCache.delete(oldest);
  }
}

async function fetchComparisonReport(baseId, candId, { force = false } = {}) {
  const key = cacheKey(baseId, candId);
  if (!force && cmpReportCache.has(key)) {
    return cmpReportCache.get(key);
  }
  if (!force && inflightReports.has(key)) {
    return inflightReports.get(key);
  }
  const p = apiGet(`/api/compare?baseline_run_id=${baseId}&candidate_run_id=${candId}`)
    .then((data) => {
      storeReportCache(key, data);
      return data;
    })
    .finally(() => {
      inflightReports.delete(key);
    });
  inflightReports.set(key, p);
  return p;
}

function prefetchReport(baseId, candId) {
  if (!baseId || !candId) return;
  const key = cacheKey(baseId, candId);
  if (cmpReportCache.has(key) || inflightReports.has(key)) return;
  fetchComparisonReport(baseId, candId).catch(() => {});
}

async function loadImageObj(sha) {
  if (!sha) return null;
  if (preloadedImages.has(sha)) {
    const cached = preloadedImages.get(sha);
    if (cached && cached.complete && cached.naturalWidth > 0) return cached;
  }
  return new Promise((resolve) => {
    const im = new Image();
    im.onload = () => {
      if (preloadedImages.size > 48) {
        const first = preloadedImages.keys().next().value;
        preloadedImages.delete(first);
      }
      preloadedImages.set(sha, im);
      resolve(im);
    };
    im.onerror = () => resolve(null);
    im.src = `/api/artifacts/${sha}`;
  });
}

function preloadNeighborShots(shots, idx) {
  for (const delta of [1, -1]) {
    const s = shots[idx + delta];
    if (!s) continue;
    if (s.ref_sha256) loadImageObj(s.ref_sha256);
    if (s.cand_sha256) loadImageObj(s.cand_sha256);
  }
}

function buildSampler(img) {
  if (!img || !img.naturalWidth || !img.naturalHeight) return null;
  const off = document.createElement("canvas");
  off.width = img.naturalWidth;
  off.height = img.naturalHeight;
  const ctx = off.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0);
  return { w: img.naturalWidth, h: img.naturalHeight, ctx };
}

function readPixel(sampler, x, y) {
  if (!sampler || x < 0 || y < 0 || x >= sampler.w || y >= sampler.h) return null;
  const d = sampler.ctx.getImageData(x, y, 1, 1).data;
  return [d[0], d[1], d[2]];
}

function buildScenarioGroups(scenarios, comparisons, running) {
  const runsBySc = new Map();
  for (const c of comparisons) {
    const list = runsBySc.get(c.scenario_name) || [];
    list.push(c);
    runsBySc.set(c.scenario_name, list);
  }
  const liveBySc = new Map();
  for (const r of running) {
    if (!liveBySc.has(r.scenario_name)) liveBySc.set(r.scenario_name, r);
  }

  const scMap = new Map();
  for (const s of scenarios) {
    scMap.set(s.name, s);
  }
  for (const c of comparisons) {
    if (!scMap.has(c.scenario_name)) {
      scMap.set(c.scenario_name, {
        name: c.scenario_name,
        subsystem: c.subsystem || "misc",
        intent: c.scenario_intent || "",
        status: c.scenario_status || "confirmed",
        exit_frame: c.viblivion_run?.frames_run || 0,
        shot_frames: [],
      });
    }
  }
  for (const r of running) {
    if (!scMap.has(r.scenario_name)) {
      scMap.set(r.scenario_name, {
        name: r.scenario_name,
        subsystem: r.subsystem || "misc",
        intent: "",
        status: "confirmed",
        exit_frame: r.target_exit_frame || 0,
        shot_frames: [],
      });
    }
  }

  const groups = [];
  for (const [name, sc] of scMap.entries()) {
    const runs = runsBySc.get(name) || [];
    const latest = runs[0] || null;
    const live = liveBySc.get(name) || null;
    const needsReview = Boolean(
      latest &&
        (latest.needs_triage_count > 0 ||
          latest.hard_gate_failed ||
          latest.undiffed ||
          (latest.headline_pct !== null &&
            latest.headline_pct !== undefined &&
            Number(latest.headline_pct) < 95.0))
    );
    groups.push({
      name,
      subsystem: sc.subsystem || latest?.subsystem || "",
      intent: sc.intent || latest?.scenario_intent || "",
      status: sc.status || "confirmed",
      exit_frame: sc.exit_frame || 0,
      shot_frames: sc.shot_frames || [],
      runs,
      latest,
      live,
      hasComparison: runs.length > 0,
      needsReview,
      comparedAt: latest?.compared_at || "",
    });
  }

  groups.sort((a, b) => {
    if (Boolean(a.live) !== Boolean(b.live)) return a.live ? -1 : 1;
    if (a.hasComparison !== b.hasComparison) return a.hasComparison ? -1 : 1;
    if (a.hasComparison && b.hasComparison) {
      return String(b.comparedAt).localeCompare(String(a.comparedAt)) || a.name.localeCompare(b.name);
    }
    return a.name.localeCompare(b.name);
  });
  return groups;
}

function getFilteredScenarioGroups() {
  const q = viewState.sidebarQuery.trim().toLowerCase();
  let mode = viewState.sidebarFilter;
  const comparedCount = viewState.scenarioGroups.filter((g) => g.hasComparison || g.live).length;
  if (mode === "compared" && comparedCount === 0) {
    mode = "all";
  }

  return viewState.scenarioGroups.filter((g) => {
    if (mode === "compared" && !g.hasComparison && !g.live) return false;
    if (mode === "review" && !g.needsReview && !g.live) return false;
    if (!q) return true;
    const buildStr = g.runs.map((r) => `${r.retail_run_id} ${r.viblivion_run_id} ${r.viblivion_run?.build_label || ""}`).join(" ");
    const hay = `${g.name} ${g.subsystem} ${g.intent} ${buildStr}`.toLowerCase();
    return hay.includes(q);
  });
}

function resolveInitialSelection(comparisons, scenarioGroups, params) {
  const qBase = Number(params.get("baseline")) || 0;
  const qCand = Number(params.get("candidate")) || 0;
  const qScenario = (params.get("scenario") || "").trim();

  if (qBase && qCand) {
    const hit = comparisons.find(
      (c) => c.retail_run_id === qBase && c.viblivion_run_id === qCand
    );
    if (hit) return { scenario: hit.scenario_name, item: hit, fellBack: false };
  }
  if (!qBase && qCand) {
    const hit = comparisons.find((c) => c.viblivion_run_id === qCand);
    if (hit) return { scenario: hit.scenario_name, item: hit, fellBack: false };
  }
  if (qScenario) {
    const grp = scenarioGroups.find((g) => g.name === qScenario);
    if (grp) return { scenario: grp.name, item: grp.latest, fellBack: false };
  }
  if (comparisons.length) {
    return {
      scenario: comparisons[0].scenario_name,
      item: comparisons[0],
      fellBack: Boolean(qBase || qCand || qScenario),
    };
  }
  if (scenarioGroups.length) {
    return { scenario: scenarioGroups[0].name, item: null, fellBack: false };
  }
  return { scenario: "", item: null, fellBack: false };
}

function renderLiveBannerHtml(running) {
  if (!running || !running.length) return "";
  return running
    .map((item) => {
      const isQueued = item.status === "queued";
      const target = Number(item.target_exit_frame || 0);
      const pct = target > 0 ? Math.min(100, Math.round((item.frames_run * 100) / target)) : 0;
      const engineTxt = item.active_engine ? ` · ${item.active_engine}` : "";
      const progTxt =
        item.active_run_id !== null && item.active_run_id !== undefined
          ? `${item.frames_run} / ${target || "?"}f · ${item.shots_captured}/${item.expected_shots || "?"} shots (${pct}%)`
          : "Waiting for worker slot";
      return `
        <div class="cmp-live-row ${isQueued ? "is-queued" : ""}">
          <div class="toolbar" style="gap:8px;">
            <span class="cmp-pulse-dot" aria-hidden="true"></span>
            ${badge(isQueued ? "queued" : "running", isQueued ? "Queued" : "Running")}
            <strong class="mono">${esc(item.scenario_name)}</strong>
            <span class="badge cmp-badge-live">${esc(item.phase)}${esc(engineTxt)}</span>
          </div>
          <div class="toolbar" style="gap:10px;margin-left:auto;">
            <span class="mono muted" style="font-size:12px;">${esc(progTxt)}</span>
            <a class="btn btn-sm btn-ghost" href="#live">Queue &rarr;</a>
          </div>
        </div>`;
    })
    .join("");
}

function renderSidebarListHtml() {
  const listEl = document.getElementById("cmp-sc-list");
  const countsEl = document.getElementById("cmp-sc-filter-bar");
  if (!listEl) return;

  const comparedCount = viewState.scenarioGroups.filter((g) => g.hasComparison || g.live).length;
  const reviewCount = viewState.scenarioGroups.filter((g) => g.needsReview || g.live).length;
  const allCount = viewState.scenarioGroups.length;
  const effFilter =
    viewState.sidebarFilter === "compared" && comparedCount === 0 ? "all" : viewState.sidebarFilter;

  if (countsEl) {
    countsEl.innerHTML = `
      <button type="button" class="cmp-filter-pill ${effFilter === "compared" ? "active" : ""}" data-sfilt="compared">
        Compared <span>${comparedCount}</span>
      </button>
      <button type="button" class="cmp-filter-pill ${effFilter === "review" ? "active" : ""}" data-sfilt="review">
        Review <span>${reviewCount}</span>
      </button>
      <button type="button" class="cmp-filter-pill ${effFilter === "all" ? "active" : ""}" data-sfilt="all">
        All <span>${allCount}</span>
      </button>
    `;
    countsEl.querySelectorAll("[data-sfilt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        viewState.sidebarFilter = btn.dataset.sfilt || "compared";
        renderSidebarListHtml();
      });
    });
  }

  const visible = getFilteredScenarioGroups();
  if (!visible.length) {
    listEl.innerHTML = `
      <div class="empty-state" style="padding:18px 12px;font-size:12.5px;">
        No scenarios match this filter.
        ${
          viewState.sidebarFilter !== "all"
            ? `<div style="margin-top:8px;"><button type="button" class="btn btn-sm" id="cmp-show-all-sc">Show All ${allCount} Scenarios</button></div>`
            : ""
        }
      </div>`;
    document.getElementById("cmp-show-all-sc")?.addEventListener("click", () => {
      viewState.sidebarFilter = "all";
      renderSidebarListHtml();
    });
    return;
  }

  listEl.innerHTML = visible
    .map((g) => {
      const isSelected = g.name === viewState.activeScenario;
      const latest = g.latest;
      const thumbSha = g.live?.latest_shot_sha || latest?.thumb_sha;
      const thumbHtml = thumbSha
        ? `<img class="cmp-sc-thumb" src="${esc(thumbUrl(thumbSha))}" alt="" loading="lazy" decoding="async">`
        : `<div class="cmp-sc-thumb is-empty mono">${g.live ? "LIVE" : "—"}</div>`;

      let rightHtml = `<span class="cmp-sc-unrun">Not run</span>`;
      let statusDotCls = "is-none";
      if (g.live) {
        statusDotCls = "is-live";
        rightHtml = `<span class="badge cmp-badge-live" style="font-size:10px;padding:1px 6px;">${
          g.live.status === "queued" ? "Queued" : "Live"
        }</span>`;
      } else if (latest) {
        const pct = latest.headline_pct;
        if (latest.hard_gate_failed || (pct !== null && pct < 80)) statusDotCls = "is-fail";
        else if (latest.needs_triage_count > 0 || (pct !== null && pct < 95)) statusDotCls = "is-warn";
        else statusDotCls = "is-ok";

        const pctStr =
          pct !== null && pct !== undefined
            ? `${Number(pct).toFixed(1)}%`
            : latest.mean_ssim !== null && latest.mean_ssim !== undefined
              ? `${(Number(latest.mean_ssim) * 100).toFixed(1)}%`
              : "Diff";
        const runsNote =
          g.runs.length > 1
            ? `<span class="cmp-sc-subnote">${g.runs.length} runs</span>`
            : `<span class="cmp-sc-subnote" title="${esc(fmtTime(latest.compared_at))}">${esc(
                fmtRelative(latest.compared_at)
              )}</span>`;
        rightHtml = `
          <span class="cmp-sc-pct mono" style="color:${pctColorVar(pct)};">${esc(pctStr)}</span>
          ${runsNote}
        `;
      }

      return `
        <button
          type="button"
          class="cmp-sc-item ${isSelected ? "active" : ""} ${!g.hasComparison && !g.live ? "is-unrun" : ""}"
          data-sc-name="${esc(g.name)}"
          data-pref-base="${latest?.retail_run_id || ""}"
          data-pref-cand="${latest?.viblivion_run_id || ""}"
          title="${esc(g.intent || g.name)}"
        >
          ${thumbHtml}
          <div class="cmp-sc-main">
            <div class="cmp-sc-title-row">
              <span class="cmp-sc-dot ${statusDotCls}"></span>
              <span class="cmp-sc-name mono">${esc(g.name)}</span>
            </div>
            <div class="cmp-sc-intent">${esc(g.subsystem ? `${g.subsystem} · ` : "")}${esc(
              g.intent || "Scenario test"
            )}</div>
          </div>
          <div class="cmp-sc-right">
            ${rightHtml}
          </div>
        </button>`;
    })
    .join("");

  listEl.querySelectorAll(".cmp-sc-item").forEach((btn) => {
    btn.addEventListener("mouseenter", () => {
      const b = Number(btn.dataset.prefBase) || 0;
      const c = Number(btn.dataset.prefCand) || 0;
      if (!b || !c) return;
      if (viewState.hoverPrefetchTimer) clearTimeout(viewState.hoverPrefetchTimer);
      viewState.hoverPrefetchTimer = setTimeout(() => prefetchReport(b, c), 45);
    });
    btn.addEventListener("click", () => {
      const scName = btn.dataset.scName || "";
      if (!scName) return;
      selectScenario(scName);
    });
  });
}

function updateSidebarActiveHighlight(scrollIntoView = false) {
  const listEl = document.getElementById("cmp-sc-list");
  if (!listEl) return;
  listEl.querySelectorAll(".cmp-sc-item").forEach((btn) => {
    const active = btn.dataset.scName === viewState.activeScenario;
    btn.classList.toggle("active", active);
    if (active && scrollIntoView) {
      btn.scrollIntoView({ block: "nearest" });
    }
  });
}

function stepScenario(delta) {
  const visible = getFilteredScenarioGroups();
  if (!visible.length) return;
  const curIdx = visible.findIndex((g) => g.name === viewState.activeScenario);
  const nextIdx = curIdx < 0 ? 0 : Math.max(0, Math.min(visible.length - 1, curIdx + delta));
  if (visible[nextIdx] && visible[nextIdx].name !== viewState.activeScenario) {
    selectScenario(visible[nextIdx].name, null, true);
  }
}

async function selectScenario(scenarioName, specificPair = null, scrollSidebar = false) {
  const grp = viewState.scenarioGroups.find((g) => g.name === scenarioName);
  if (!grp) return;

  const changedScenario = viewState.activeScenario !== scenarioName;
  viewState.activeScenario = scenarioName;
  if (changedScenario) {
    viewState.shotIndex = 0;
    viewState.boxIndex = -1;
  }

  let nextItem = specificPair;
  if (!nextItem) {
    if (
      !changedScenario &&
      viewState.activeItem &&
      viewState.activeItem.scenario_name === scenarioName
    ) {
      nextItem = viewState.activeItem;
    } else {
      nextItem = grp.latest || null;
    }
  }

  viewState.activeItem = nextItem;
  viewState.baseId = nextItem ? nextItem.retail_run_id : 0;
  viewState.candId = nextItem ? nextItem.viblivion_run_id : 0;

  updateSidebarActiveHighlight(scrollSidebar);

  if (nextItem) {
    replaceHashQuiet("compare", {
      baseline: nextItem.retail_run_id,
      candidate: nextItem.viblivion_run_id,
    });
  } else {
    replaceHashQuiet("compare", { scenario: scenarioName });
  }

  await renderWorkspaceForCurrentSelection();
}

function formatCoreCheckValue(val) {
  if (Array.isArray(val)) return val.join(", ");
  if (val && typeof val === "object") return JSON.stringify(val);
  return String(val);
}

function renderPluginsCoreRows(c) {
  const refList = Array.isArray(c.ref) ? c.ref : [];
  const candList = Array.isArray(c.cand) ? c.cand : [];
  const refSet = new Set(refList);
  const candSet = new Set(candList);
  const missing = refList.filter((p) => !candSet.has(p));
  const extra = candList.filter((p) => !refSet.has(p));
  const maxLen = Math.max(refList.length, candList.length);
  let slotDiffs = 0;
  for (let i = 0; i < maxLen; i += 1) {
    if (refList[i] !== candList[i]) slotDiffs += 1;
  }

  let deltaText;
  if (c.passed) {
    deltaText = "Count & order match";
  } else if (missing.length === 0 && extra.length === 0 && refList.length === candList.length) {
    deltaText = `Order differs (${slotDiffs} slot${slotDiffs === 1 ? "" : "s"})`;
  } else {
    const parts = [];
    if (missing.length) parts.push(`-${missing.length} missing`);
    if (extra.length) parts.push(`+${extra.length} extra`);
    if (slotDiffs) parts.push(`${slotDiffs} slot(s) differ`);
    deltaText = parts.join(", ") || "Differs";
  }

  let detailBodyHtml;
  if (c.passed) {
    const chips = refList
      .map((p, idx) => {
        const slotHex = idx.toString(16).toUpperCase().padStart(2, "0");
        return `<span class="plugin-chip"><span class="muted">${slotHex}</span> ${esc(p)}</span>`;
      })
      .join("");
    detailBodyHtml = chips
      ? `<div class="plugins-grid">${chips}</div>`
      : `<div class="muted" style="margin-top:6px;font-size:11.5px;">No active plugins recorded.</div>`;
  } else {
    const pills = [
      ...missing.map((p) => `<span class="badge badge-fail">- ${esc(p)}</span>`),
      ...extra.map((p) => `<span class="badge badge-warn">+ ${esc(p)}</span>`),
    ].join("");
    const pillsHtml = pills ? `<div class="plugins-diff-pills">${pills}</div>` : "";
    const diffRows = [];
    for (let i = 0; i < maxLen; i += 1) {
      const rName = refList[i];
      const cName = candList[i];
      const slotHex = i.toString(16).toUpperCase().padStart(2, "0");
      const same = rName === cName && rName !== undefined;
      let stBadge;
      if (same) stBadge = badge("pass", "MATCH");
      else if (rName === undefined) stBadge = badge("warn", "EXTRA");
      else if (cName === undefined) stBadge = badge("fail", "MISSING");
      else if (candSet.has(rName) || refSet.has(cName)) stBadge = badge("warn", "MOVED");
      else stBadge = badge("fail", "DIFF");
      diffRows.push(`
        <tr class="${same ? "" : "is-diff"}">
          <td class="mono muted">${slotHex}</td>
          <td class="mono">${rName !== undefined ? esc(rName) : `<span class="muted">—</span>`}</td>
          <td class="mono">${cName !== undefined ? esc(cName) : `<span class="muted">—</span>`}</td>
          <td>${stBadge}</td>
        </tr>`);
    }
    detailBodyHtml = `
      ${pillsHtml}
      <table class="plugins-diff-table">
        <thead><tr><th>#</th><th>Retail</th><th>viblivion</th><th>Status</th></tr></thead>
        <tbody>${diffRows.join("")}</tbody>
      </table>`;
  }

  const summaryText = c.passed
    ? `Show load order (${refList.length} plugins — count & order match)`
    : `Inspect plugin differences (${deltaText})`;

  return `
    <tr>
      <td class="mono">${esc(c.name)}</td>
      <td class="mono muted">${refList.length} plugins</td>
      <td class="mono">${candList.length} plugins</td>
      <td class="mono">${esc(deltaText)}</td>
      <td>${badge(c.passed ? "pass" : "fail", c.passed ? "MATCH" : "DIFF")}</td>
    </tr>
    <tr class="plugins-detail-row">
      <td colspan="5">
        <details class="plugins-disclosure"${c.passed ? "" : " open"}>
          <summary>${esc(summaryText)}</summary>
          ${detailBodyHtml}
        </details>
      </td>
    </tr>`;
}

function renderSemanticState(stateCmp) {
  if (!stateCmp?.comparable) {
    const refN = stateCmp?.ref_count ?? 0;
    const candN = stateCmp?.cand_count ?? 0;
    return `
      <div class="empty-state" style="padding:20px;">
        Semantic state alignment unavailable for this pair
        <span class="mono">(Retail samples: ${refN}, viblivion samples: ${candN})</span>.
      </div>`;
  }

  const m = stateCmp.metrics || {};
  const maxYawDeg = ((Number(m.max_yaw_drift || 0) * 180) / Math.PI).toFixed(1);
  const maxPitchDeg = ((Number(m.max_pitch_drift || 0) * 180) / Math.PI).toFixed(1);
  const rows = stateCmp.matched_samples || [];
  const hasFindings = (stateCmp.findings || []).length > 0;

  const tableInner = rows.length
    ? `<div class="table-wrap" style="margin-top:8px;max-height:360px;overflow:auto;">
         <table class="state-table">
           <thead>
             <tr>
               <th>World Frame</th>
               <th>Retail / viblivion Frame</th>
               <th>Cells (Retail / viblivion)</th>
               <th>Retail Pos (X, Y, Z)</th>
               <th>viblivion Pos (X, Y, Z)</th>
               <th>Pos Δ</th>
               <th>Yaw Retail / viblivion</th>
               <th>Yaw Δ</th>
             </tr>
           </thead>
           <tbody>
             ${rows
               .map((row) => {
                 const rp = row.ref_pos.map((v) => v.toFixed(1)).join(", ");
                 const cp = row.cand_pos.map((v) => v.toFixed(1)).join(", ");
                 const gapStr =
                   row.frame_gap === 0 ? "0" : `${row.frame_gap > 0 ? "+" : ""}${row.frame_gap}`;
                 const posCls =
                   row.pos_drift > 1.0
                     ? "style='color:var(--amber)'"
                     : "style='color:var(--emerald)'";
                 return `
                   <tr>
                     <td class="mono">wf=${row.key} <span class="muted">(Δ${gapStr})</span></td>
                     <td class="mono">${row.ref_frame} / ${row.cand_frame}</td>
                     <td class="mono">${esc(row.ref_cell)} / ${esc(row.cand_cell)}</td>
                     <td class="mono muted">${rp}</td>
                     <td class="mono">${cp}</td>
                     <td class="mono" ${posCls}>${row.pos_drift.toFixed(3)}</td>
                     <td class="mono">${row.ref_yaw_deg.toFixed(1)}° / ${row.cand_yaw_deg.toFixed(1)}°</td>
                     <td class="mono">${row.yaw_drift_deg.toFixed(1)}°</td>
                   </tr>`;
               })
               .join("")}
           </tbody>
         </table>
       </div>`
    : "";

  const tableHtml =
    rows.length > 14 && !hasFindings
      ? `<details class="plugins-disclosure" style="margin-top:10px;">
           <summary>Inspect all ${rows.length} aligned telemetry frame samples (0 threshold violations)</summary>
           ${tableInner}
         </details>`
      : tableInner;

  const findingsHtml = hasFindings
    ? `<div class="toolbar" style="margin-top:8px;">
         <span class="field-label">Findings:</span>
         ${(stateCmp.findings || [])
           .map(
             (f) =>
               `<span class="badge badge-known_bug">${esc(f.metric)}=${esc(f.value)} (thresh ${esc(f.threshold)})</span>`
           )
           .join("")}
       </div>`
    : `<div style="margin-top:8px;">${badge(
        "match",
        `State Track Clean (${stateCmp.track_match_pct !== undefined ? `${stateCmp.track_match_pct}%` : "100%"})`
      )}</div>`;

  return `
    <div class="state-grid">
      <div class="state-stat">
        <div class="state-stat-k">Aligned By</div>
        <div class="state-stat-v">${esc(stateCmp.aligned_by)} (${stateCmp.shared_samples})</div>
        <div class="muted" style="font-size:11px;">src: ${esc(stateCmp.cand_source || "state")} · gap≤${m.max_frame_gap_used ?? 0}</div>
      </div>
      <div class="state-stat">
        <div class="state-stat-k">Start / Max Pos Drift</div>
        <div class="state-stat-v">${m.start_pos_drift ?? "—"} / ${m.max_pos_drift} u</div>
        <div class="muted" style="font-size:11px;">world entry Retail f${stateCmp.ref_world_entry ?? "?"} · viblivion f${stateCmp.cand_world_entry ?? "?"}</div>
      </div>
      <div class="state-stat">
        <div class="state-stat-k">Cell / Mode Mismatches</div>
        <div class="state-stat-v">${m.cell_mismatches} / ${m.mode_mismatches}</div>
        <div class="muted" style="font-size:11px;">across ${stateCmp.shared_samples} paired samples</div>
      </div>
      <div class="state-stat">
        <div class="state-stat-k">Max Yaw / Pitch Drift</div>
        <div class="state-stat-v">${maxYawDeg}° / ${maxPitchDeg}°</div>
        <div class="muted" style="font-size:11px;">${m.max_yaw_drift} / ${m.max_pitch_drift} rad</div>
      </div>
    </div>
    ${findingsHtml}
    ${tableHtml}`;
}

function renderSaveComparisonsHtml(saveCmps) {
  if (!saveCmps || !saveCmps.length) {
    return `
      <div class="empty-state" style="padding:20px;">
        No <code>.ess</code> save checkpoints captured in one or both runs yet (re-run the scenario to capture <code>qa_start.ess</code> / <code>qa_end.ess</code> and diff invisible memory state).
      </div>`;
  }

  return saveCmps
    .map((sc) => {
      if (!sc.comparable) {
        return `
          <div class="save-cp-card">
            <div class="toolbar" style="justify-content:space-between;">
              <strong class="mono">Checkpoint: ${esc(sc.checkpoint)}</strong>
              ${badge("fail", sc.reason || "UNCOMPARABLE")}
            </div>
          </div>`;
      }
      const gl = sc.globals_summary || {};
      const rc = sc.records_summary || {};
      const dyn = rc.dynamic_ref_count || {};
      const catEntries = Object.entries(rc.by_category || {})
        .map(([k, v]) => `${k}: ${v.matched}/${v.total}`)
        .join(" · ");

      const coreRows = (sc.core_checks || [])
        .map((c) => {
          if (c.name === "plugins") return renderPluginsCoreRows(c);
          return `
          <tr>
            <td class="mono">${esc(c.name)}</td>
            <td class="mono muted wrap-cell">${esc(formatCoreCheckValue(c.ref))}</td>
            <td class="mono wrap-cell">${esc(formatCoreCheckValue(c.cand))}</td>
            <td class="mono">${c.delta !== undefined ? esc(c.delta) : "—"}</td>
            <td>${badge(c.passed ? "pass" : "fail", c.passed ? "MATCH" : "DIFF")}</td>
          </tr>`;
        })
        .join("");

      const globalDiffRows = (gl.diffs || [])
        .map(
          (g) => `
          <tr>
            <td class="mono">${esc(g.form_id)} (${esc(g.name)})</td>
            <td class="mono muted">${esc(g.ref)}</td>
            <td class="mono">${esc(g.cand)}</td>
            <td class="mono">${esc(g.delta ?? "—")}</td>
            <td>${badge(g.reason === "time_phase" ? "warn" : "new_diff", g.reason)}</td>
          </tr>`
        )
        .join("");

      const playerRows = (rc.player_checks || [])
        .map(
          (p) => `
          <tr>
            <td class="mono">${esc(p.form_id)} (${esc(p.type)})</td>
            <td class="mono">${esc(p.ref_flags)} / ${esc(p.cand_flags)}</td>
            <td class="mono">${esc(p.ref_size)}B / ${esc(p.cand_size)}B</td>
            <td>${badge(p.matched ? "pass" : "fail", p.matched ? "MATCH" : "DIFF")}</td>
          </tr>`
        )
        .join("");

      const ds = sc.delta_summary || null;
      const dg = ds ? ds.delta_globals || {} : {};
      const dr = ds ? ds.delta_records || {} : {};
      const ddyn = ds ? ds.dynamic_ref_delta || {} : {};
      const deltaBadgeHtml = ds
        ? `<span class="badge ${
            ds.delta_match_pct >= 98 ? "badge-pass" : ds.delta_match_pct >= 80 ? "badge-warn" : "badge-fail"
          }" title="Mutated state vs ${esc(ds.seed_name || "weye.ess")}">Delta ${Number(
            ds.delta_match_pct
          ).toFixed(2)}% (${ds.total_mutated} mut)</span>`
        : "";
      const deltaRows = ds
        ? (dr.mutated_records_sample || [])
            .map(
              (r) => `
              <tr>
                <td class="mono">${esc(r.form_id)} (${esc(r.type)})</td>
                <td>${esc(r.category)}</td>
                <td class="mono muted">${esc(r.ref_flags || "—")} / ${esc(r.cand_flags || "—")}</td>
                <td class="mono">${r.ref_size ?? "—"}B / ${r.cand_size ?? "—"}B${r.bytes_identical ? " · exact" : ""}</td>
                <td>${badge(r.matched ? "pass" : "fail", r.reason || (r.matched ? "matched" : "diff"))}</td>
              </tr>`
            )
            .join("")
        : "";
      const deltaBlockHtml = ds
        ? `<div class="scope-box" style="margin:6px 0;">
             <div class="scope-box-title">
               <span>Scenario Delta vs ${esc(ds.seed_name || "weye.ess")}</span>
               <span class="mono" style="color:${pctColorVar(ds.delta_match_pct)};font-weight:700;">
                 ${Number(ds.delta_match_pct).toFixed(2)}% · Globals ${dg.matched ?? 0}/${dg.total ?? 0} · Records ${dr.matched ?? 0}/${dr.total ?? 0} · Dyn ${ddyn.ref_added >= 0 ? "+" : ""}${ddyn.ref_added ?? 0} vs ${ddyn.cand_added >= 0 ? "+" : ""}${ddyn.cand_added ?? 0}${
                   (dr.mutated_quests || []).length ? ` · Quests ${dr.mutated_quests.length}` : ""
                 }
               </span>
             </div>
             ${
               deltaRows
                 ? `<div class="table-wrap" style="max-height:220px;overflow:auto;">
                      <table class="state-table">
                        <thead><tr><th>Mutated Record</th><th>Cat</th><th>Flags (Retail / vib)</th><th>Size</th><th>Status</th></tr></thead>
                        <tbody>${deltaRows}</tbody>
                      </table>
                    </div>`
                 : `<div class="muted" style="font-size:11.5px;">No static record mutations vs seed save.</div>`
             }
           </div>`
        : "";

      return `
        <div class="save-cp-card">
          <div class="toolbar" style="justify-content:space-between;">
            <div class="toolbar" style="gap:8px;flex-wrap:wrap;">
              <strong class="mono" style="font-size:14px;">Save Checkpoint: ${esc(sc.checkpoint)}.ess</strong>
              <span class="mono" style="font-size:15px;font-weight:700;color:${pctColorVar(sc.save_match_pct)};">${Number(sc.save_match_pct).toFixed(2)}%</span>
              ${deltaBadgeHtml}
              ${badge(
                sc.discrete_failures === 0 ? "pass" : "fail",
                sc.discrete_failures === 0 ? "0 Discrete Failures" : `${sc.discrete_failures} Discrete Fail(s)`
              )}
            </div>
            <span class="mono muted" style="font-size:11.5px;">Retail ${(sc.ref_size_bytes / 1024).toFixed(1)} KB · viblivion ${(sc.cand_size_bytes / 1024).toFixed(1)} KB</span>
          </div>

          ${deltaBlockHtml}

          <div class="state-grid" style="margin-bottom:4px;">
            <div class="state-stat">
              <div class="state-stat-k">Canonical Globals</div>
              <div class="state-stat-v">${gl.matched}/${gl.total} (${gl.score_pct}%)</div>
              <div class="muted" style="font-size:11px;">FormID-resolved (iref order excluded)</div>
            </div>
            <div class="state-stat">
              <div class="state-stat-k">Static Change Records</div>
              <div class="state-stat-v">${rc.matched}/${rc.total} (${rc.score_pct}%)</div>
              <div class="muted" style="font-size:11px;">missing ${rc.missing_in_cand || 0} · extra ${rc.extra_in_cand || 0} · flag diffs ${rc.flag_diffs || 0}</div>
            </div>
            <div class="state-stat">
              <div class="state-stat-k">Dynamic Refs (0xFF…)</div>
              <div class="state-stat-v">${dyn.ref ?? 0} vs ${dyn.cand ?? 0}</div>
              <div class="muted" style="font-size:11px;">${dyn.matched ? "Exact count match" : "Count mismatch"}</div>
            </div>
            <div class="state-stat">
              <div class="state-stat-k">Categories</div>
              <div class="state-stat-v" style="font-size:12px;">${esc(catEntries || "—")}</div>
            </div>
          </div>

          <div class="table-wrap">
            <table class="state-table">
              <thead><tr><th>Core Save Invariant</th><th>Retail</th><th>viblivion</th><th>Delta</th><th>Status</th></tr></thead>
              <tbody>${coreRows}</tbody>
            </table>
          </div>

          ${
            playerRows
              ? `<div class="table-wrap">
                   <table class="state-table">
                     <thead><tr><th>Player Record</th><th>Change Flags (Retail / viblivion)</th><th>Payload Size</th><th>Status</th></tr></thead>
                     <tbody>${playerRows}</tbody>
                   </table>
                 </div>`
              : ""
          }

          ${
            globalDiffRows
              ? `<div class="table-wrap">
                   <table class="state-table">
                     <thead><tr><th>Global Diffs</th><th>Retail</th><th>viblivion</th><th>Delta</th><th>Class</th></tr></thead>
                     <tbody>${globalDiffRows}</tbody>
                   </table>
                 </div>`
              : ""
          }
        </div>`;
    })
    .join("<div style='height:10px;'></div>");
}

function renderSubsystemSectionHtml(subsys) {
  if (!subsys) {
    return `<div class="empty-state">Subsystem telemetry not available for this comparison.</div>`;
  }
  const ri = subsys.renderer_info || {};
  const au = subsys.audio_and_stats || {};
  const sr = subsys.stability_rhi || {};

  const srRows = (sr.checks || [])
    .map(
      (c) => `
      <tr>
        <td class="mono">${esc(c.name)}</td>
        <td class="mono muted">${esc(c.detail)}</td>
        <td>${badge(c.passed ? "pass" : "fail", c.passed ? "PASS" : "FAIL")}</td>
      </tr>`
    )
    .join("");

  const auCnt = au.counters || {};
  const auText = au.available
    ? `created ${auCnt.created} · loadfail ${auCnt.loadfail} · played ${auCnt.played} · playfail ${auCnt.playfail} · voices ${auCnt.voices} · music ${auCnt.music} · musicfail ${auCnt.musicfail} · backenderr ${auCnt.backenderr}`
    : "No audio summary line in Harness.log";

  const statsText = (au.player_stats || []).length
    ? (au.player_stats || [])
        .map((ps) => `run=${ps.run_speed}, walk=${ps.walk_speed}, magicEff=${ps.magic_effectiveness}`)
        .join(" | ")
    : "None recorded";

  const conLines = au.console_output || [];
  const conHtml = conLines.length
    ? `<details style="margin-top:6px;">
         <summary class="mono muted" style="font-size:11.5px;cursor:pointer;">Console Output (${conLines.length} lines)</summary>
         <pre class="mono" style="font-size:11px;max-height:160px;overflow:auto;margin:6px 0 0;white-space:pre-wrap;">${esc(conLines.join("\n"))}</pre>
       </details>`
    : "";

  return `
    <div class="grid-2">
      <div class="scope-box">
        <div class="scope-box-title">
          <span>Stability &amp; Vulkan RHI Health</span>
          <span class="mono" style="color:${pctColorVar(sr.match_pct)};font-weight:700;">${fmtPct(sr.match_pct)}</span>
        </div>
        <div class="table-wrap">
          <table class="state-table">
            <thead><tr><th>Check</th><th>Detail</th><th>Status</th></tr></thead>
            <tbody>${srRows}</tbody>
          </table>
        </div>
        ${
          sr.rhi_summary?.gpu
            ? `<div class="mono muted" style="font-size:11px;">${esc(sr.rhi_summary.gpu)} · ${esc(sr.rhi_summary.swapchain || "")}</div>`
            : ""
        }
      </div>

      <div class="scope-box">
        <div class="scope-box-title">
          <span>RendererInfo &amp; Audio Subsystems</span>
          <span class="mono">${ri.comparable ? `Caps ${ri.matched_keys}/${ri.total_keys}` : "No RendererInfo"}</span>
        </div>
        <div class="mono" style="font-size:12px;"><strong>Audio:</strong> ${esc(auText)}</div>
        <div class="mono muted" style="font-size:12px;"><strong>LogPlayerStats:</strong> ${esc(statsText)}</div>
        ${
          (ri.diffs || []).length
            ? `<div class="mono" style="color:var(--coral);font-size:12px;">RendererInfo diffs: ${esc(JSON.stringify(ri.diffs))}</div>`
            : `<div class="mono" style="color:var(--emerald);font-size:12px;">All ${ri.total_keys || 0} comparable shader/render capabilities match Retail (${esc((ri.excluded_keys || []).join(", "))} excluded).</div>`
        }
        ${conHtml}
      </div>
    </div>`;
}

function renderChecksAndScopeHtml(cmp) {
  const obs = cmp?.observations || [];
  const unmatched = obs.filter((o) => (o.effective_status || o.status) !== "MATCH");
  const matched = obs.filter((o) => (o.effective_status || o.status) === "MATCH");
  const sortedObs = [...unmatched, ...matched];

  const obsRowsHtml = sortedObs
    .map((o) => {
      const st = o.effective_status || o.status || "MATCH";
      const det = o.detail || {};
      const pctVal = det.match_pct ?? det.comparable_visual_match_pct;
      const pctStr =
        pctVal !== null && pctVal !== undefined ? `${Number(pctVal).toFixed(1)}%` : "—";
      const summary = det.summary_text || `${o.metric} = ${o.observed_value ?? "—"}`;
      const frameNum =
        det.frame !== undefined && det.frame !== null
          ? Number(det.frame)
          : o.region_key?.startsWith("f") && /^\d+$/.test(o.region_key.slice(1))
            ? Number(o.region_key.slice(1))
            : null;
      const jumpBtn =
        frameNum !== null
          ? `<button type="button" class="btn btn-sm btn-ghost cmp-jump-frame" data-frame="${frameNum}">View f${frameNum}</button>`
          : "";
      return `
        <tr>
          <td class="mono"><strong>${esc(o.metric)}</strong></td>
          <td>${badge(st)}</td>
          <td class="mono" style="color:${pctColorVar(pctVal)};font-weight:700;">${esc(pctStr)}</td>
          <td class="mono muted">${esc(summary)}</td>
          <td class="muted">${esc(o.note || "")}</td>
          <td style="white-space:nowrap;">
            <div class="toolbar" style="gap:6px;flex-wrap:nowrap;">
              ${jumpBtn}
              <button
                type="button"
                class="btn btn-sm cmp-classify-sig"
                data-sig="${o.signature_id}"
                data-label="${esc(o.metric)}"
                data-status="${esc(o.classification_status || st)}"
                data-delta="${o.max_delta ?? ""}"
                data-note="${esc(o.note || "")}"
                data-pr="${esc(o.pr_url || "")}"
              >Classify</button>
            </div>
          </td>
        </tr>`;
    })
    .join("");

  const whatItems = (cmp?.what_was_compared || [])
    .map(
      (item) => `
      <div class="scope-row">
        <div>
          <strong>${esc(item.label)}</strong>
          <div class="muted" style="font-size:11px;">${esc(item.detail)}</div>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
          ${
            item.pct !== null && item.pct !== undefined
              ? `<span class="mono" style="color:${pctColorVar(item.pct)};font-weight:700;">${Number(item.pct).toFixed(1)}%</span>`
              : ""
          }
          ${badge(item.status)}
        </div>
      </div>`
    )
    .join("");

  const excl = cmp?.excluded_non_comparable || {};
  const visExItems = (excl.visual_exemptions || [])
    .map(
      (x) => `
      <div class="scope-row">
        <div>
          <strong class="mono">f${x.frame}: ${esc(x.label)}</strong>
          <div class="muted" style="font-size:11px;">Rect (${x.x},${x.y} ${x.w}x${x.h}) &middot; ${esc(x.reason)}</div>
        </div>
        ${badge("intentional", x.category || "STOCHASTIC_VFX")}
      </div>`
    )
    .join("");

  const structItems = (excl.structural || [])
    .map(
      (x) => `
      <div class="scope-row">
        <div>
          <strong>${esc(x.label)}</strong>
          <div class="muted" style="font-size:11px;">${esc(x.reason)}</div>
        </div>
        ${badge("muted", x.category || "EXCLUDED")}
      </div>`
    )
    .join("");

  return `
    <div style="display:flex;flex-direction:column;gap:12px;">
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">All Parity Checks (${obs.length} total &middot; ${unmatched.length} non-matching)</div>
            <div class="muted" style="font-size:12px;">Classify expected engine differences as Intentional or Known Bug right here without leaving Compare</div>
          </div>
          <a class="btn btn-sm btn-ghost" href="#ledger?baseline=${viewState.baseId}&candidate=${viewState.candId}">Open in Findings &rarr;</a>
        </div>
        ${
          obsRowsHtml
            ? `<div class="table-wrap"><table class="led-table"><thead><tr><th>Check</th><th>Status</th><th>Parity</th><th>Summary</th><th>Note</th><th></th></tr></thead><tbody>${obsRowsHtml}</tbody></table></div>`
            : `<div class="empty-state" style="padding:18px;">No check observations recorded for this run pair.</div>`
        }
      </div>

      <div class="scope-grid" style="margin-top:0;">
        <div class="scope-box">
          <div class="scope-box-title">
            <span>What Was Compared</span>
            <span class="mono">${(cmp?.what_was_compared || []).length} dimensions</span>
          </div>
          <div class="scope-list">${whatItems}</div>
        </div>
        <div class="scope-box">
          <div class="scope-box-title">
            <span>Audited Exclusions &amp; Masked ROIs</span>
            <span class="mono">${(excl.visual_exemptions || []).length} ROI(s)</span>
          </div>
          <div class="scope-list">
            ${visExItems}
            ${structItems}
          </div>
        </div>
      </div>
    </div>`;
}

function renderUnrunScenarioWorkspaceHtml(grp) {
  const shotsTxt = (grp.shot_frames || []).length
    ? `${grp.shot_frames.length} screenshots (${grp.shot_frames.map((f) => `f${f}`).join(", ")})`
    : "No screenshot frames configured";
  return `
    <div id="cmp-live-banner" class="cmp-live-banner">${renderLiveBannerHtml(viewState.running)}</div>
    <section class="card" style="padding:28px 24px;">
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:14px;flex-wrap:wrap;">
        <div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            ${
              viewState.sidebarCollapsed
                ? `<button type="button" id="cmp-expand-sidebar" class="btn btn-sm">&#9776; Scenarios</button>`
                : ""
            }
            <h2 class="mono" style="margin:0;font-size:20px;">${esc(grp.name)}</h2>
            <span class="badge badge-muted">${esc(grp.subsystem || "scenario")}</span>
            ${badge(grp.status)}
          </div>
          <p style="margin:8px 0 0;font-size:14px;color:var(--text);max-width:740px;">
            ${esc(grp.intent || "No scenario intent description recorded.")}
          </p>
          <div class="mono muted" style="margin-top:8px;font-size:12px;">
            Target length: ${grp.exit_frame} frames &middot; ${esc(shotsTxt)}
          </div>
        </div>
      </div>

      <div class="empty-state" style="margin-top:20px;padding:32px 20px;">
        <div style="font-size:15px;font-weight:600;color:var(--text);margin-bottom:6px;">
          ${grp.live ? "This scenario is currently running in the worker queue." : "No Retail vs viblivion comparison captured yet for this scenario."}
        </div>
        <div class="muted" style="max-width:540px;margin:0 auto 16px;font-size:13px;">
          Launching an A/B test runs 32-bit Retail Oblivion (if no Golden baseline exists yet) and 64-bit viblivion on the exact same save &amp; input script, then diffs screenshots, game state, and <code>.ess</code> saves automatically.
        </div>
        ${
          grp.live
            ? `<a class="btn btn-primary" href="#live">Watch Live Progress &rarr;</a>`
            : `<div style="display:flex;align-items:center;justify-content:center;gap:10px;flex-wrap:wrap;">
                 <label class="toggle-pill" title="Cap viblivion Display:iMaxFPS to 60 (unchecked = default unlocked FPS)">
                   <input type="checkbox" id="cmp-unrun-lock60" ${viewState.rerunLock60 ? "checked" : ""} ${viewState.rerunShim ? "disabled" : ""}>
                   <span>Lock 60 FPS</span>
                 </label>
                 <label class="toggle-pill" title="Tier-2 SDL2 proxy shim: virtual fixed 60 Hz clock + raw input replay">
                   <input type="checkbox" id="cmp-unrun-shim" ${viewState.rerunShim ? "checked" : ""}>
                   <span>Shim 60Hz</span>
                 </label>
                 <button type="button" id="cmp-run-unrun-btn" class="btn btn-primary" data-sc="${esc(grp.name)}">&#9654; Run Retail vs viblivion A/B Test</button>
               </div>`
        }
      </div>
    </section>`;
}

function renderWorkspaceHeaderHtml(grp, activeItem, cmp) {
  const sc = cmp?.scorecard;
  const topHeadline = sc?.headline_pct ?? activeItem.headline_pct;
  const topVerdict = sc?.verdict_label || activeItem.verdict_label || activeItem.overall_status;
  const buildLbl = activeItem.viblivion_run?.build_label || "viblivion";
  const runs = grp?.runs || [activeItem];
  const isLatest = Boolean(activeItem.is_latest_for_scenario);

  let runSelectorHtml;
  if (runs.length > 1) {
    const opts = runs
      .map((r, idx) => {
        const sel =
          r.retail_run_id === activeItem.retail_run_id &&
          r.viblivion_run_id === activeItem.viblivion_run_id
            ? "selected"
            : "";
        const tag = idx === 0 ? "Latest" : `Run #${idx + 1}/${runs.length}`;
        const p =
          r.headline_pct !== null && r.headline_pct !== undefined
            ? ` · ${Number(r.headline_pct).toFixed(1)}%`
            : "";
        const bLbl = r.viblivion_run?.build_label || "viblivion";
        return `<option value="${r.retail_run_id}_${r.viblivion_run_id}" ${sel}>${tag}: Retail #${r.retail_run_id} vs vib #${r.viblivion_run_id} (${esc(bLbl)})${p} · ${esc(fmtRelative(r.compared_at))}</option>`;
      })
      .join("");
    runSelectorHtml = `
      <label class="cmp-run-picker-wrap" title="Switch between latest and historical runs for this scenario">
        <span class="cmp-side-tag">RUN</span>
        <select id="cmp-run-select" class="cmp-run-select mono">${opts}</select>
      </label>
      ${
        !isLatest && runs[0]
          ? `<button type="button" id="cmp-jump-latest" class="btn btn-sm btn-primary" data-base="${runs[0].retail_run_id}" data-cand="${runs[0].viblivion_run_id}">Latest &rarr;</button>`
          : ""
      }`;
  } else {
    runSelectorHtml = `
      <div class="cmp-engine-pair" title="Retail 32-bit is always Left; viblivion 64-bit is always Right">
        <span class="cmp-engine-chip cmp-engine-left"><span class="cmp-side-tag">LEFT</span>Retail #${activeItem.retail_run_id}</span>
        <span class="cmp-vs">vs</span>
        <span class="cmp-engine-chip cmp-engine-right"><span class="cmp-side-tag">RIGHT</span>viblivion #${activeItem.viblivion_run_id} (${esc(buildLbl)})</span>
      </div>`;
  }

  const candSummary = cmp?.candidate_run?.summary || {};
  const profile =
    candSummary.parity_profile || activeItem.parity_profile || "";
  const isShim = profile === "shim_60hz" || candSummary.harness_mode === "shim" || activeItem.viblivion_run?.harness_mode === "shim";
  const is60Fps = !isShim && (profile === "60hz_parity" || candSummary.parity_fps === 60 || activeItem.viblivion_run?.parity_fps === 60);
  const customIniObj = candSummary.ini_overrides || activeItem.viblivion_run?.ini_overrides || {};
  const customIniCount = Object.keys(customIniObj).length;

  return `
    <div class="cmp-top-card card">
      <div class="cmp-top-row">
        <div class="cmp-top-title-block">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            ${
              viewState.sidebarCollapsed
                ? `<button type="button" id="cmp-expand-sidebar" class="btn btn-sm" title="Show Scenario Picker">&#9776; Scenarios</button>`
                : ""
            }
            <div class="segmented" style="padding:2px;" title="Previous / next scenario ([ / ])">
              <button type="button" id="cmp-prev-sc" style="padding:3px 7px;">&lsaquo;</button>
              <button type="button" id="cmp-next-sc" style="padding:3px 7px;">&rsaquo;</button>
            </div>
            <h2 class="cmp-sc-heading mono">${esc(activeItem.scenario_name)}</h2>
            ${activeItem.subsystem ? `<span class="badge badge-muted">${esc(activeItem.subsystem)}</span>` : ""}
            ${isShim ? `<span class="badge badge-match" title="Tier-2 SDL2 proxy shim (virtual 60 Hz clock + raw input replay)">Shim 60Hz</span>` : ""}
            ${is60Fps ? `<span class="badge badge-intentional" title="viblivion Display:iMaxFPS=60">60 FPS</span>` : ""}
            ${customIniCount > 0 ? `<span class="badge badge-muted" title="${esc(JSON.stringify(customIniObj))}">Custom INI (${customIniCount})</span>` : ""}
            ${
              activeItem.retail_oracle_stale
                ? `<span class="badge badge-warn" title="Retail baseline predates latest oracle settings">Stale Retail</span>`
                : ""
            }
          </div>
          ${
            grp?.intent
              ? `<div class="cmp-intent-line">${esc(grp.intent)}</div>`
              : ""
          }
        </div>

        <div class="cmp-top-actions">
          ${runSelectorHtml}
          <div class="cmp-headline-box">
            ${
              topHeadline !== null && topHeadline !== undefined
                ? `<span class="cmp-headline-num mono" style="color:${pctColorVar(topHeadline)};">${Number(topHeadline).toFixed(1)}%</span>`
                : ""
            }
            ${badge(activeItem.undiffed ? "queued" : topVerdict)}
          </div>
          <label class="toggle-pill" title="Cap viblivion Display:iMaxFPS to 60 on Re-run (unchecked = default unlocked FPS)">
            <input type="checkbox" id="cmp-lock60" ${viewState.rerunLock60 ? "checked" : ""} ${viewState.rerunShim ? "disabled" : ""}>
            <span>60 FPS</span>
          </label>
          <label class="toggle-pill" title="Tier-2 SDL2 proxy shim: virtual fixed 60 Hz clock + raw input replay">
            <input type="checkbox" id="cmp-shim" ${viewState.rerunShim ? "checked" : ""}>
            <span>Shim</span>
          </label>
          <button type="button" id="cmp-recompute-btn" class="btn btn-sm btn-ghost" title="Re-evaluate scorecard &amp; save diffs from disk">&#8635; Recompute</button>
          <button type="button" id="cmp-rerun-live" class="btn btn-sm btn-primary" title="Queue a new live Retail vs viblivion run for this scenario">&#9654; Re-run</button>
        </div>
      </div>

      ${
        sc?.hard_gate_failed
          ? `<div class="hard-gate-banner">
               <strong>HARD GATE TRIGGERED:</strong> ${esc((sc.hard_gate_reasons || []).join(" · "))}.
               Overall verdict capped at <strong>System / State Fail</strong> even if visuals look close.
             </div>`
          : ""
      }

      ${renderSubTabsBarHtml(cmp, activeItem)}
    </div>`;
}

function renderSubTabsBarHtml(cmp, activeItem) {
  const sc = cmp?.scorecard;
  const tracks = sc?.tracks || {};
  const vis = tracks.visual || {};
  const sm = tracks.state_memory || {};
  const ac = tracks.audio_config || {};
  const sr = tracks.stability_rhi || {};
  const shotsCount = (cmp?.shots || []).length;
  const obs = cmp?.observations || [];
  const nonMatchCount = obs.filter((o) => (o.effective_status || o.status) !== "MATCH").length;

  const mkTab = (id, title, pctVal, subText, alertCount = 0) => {
    const isAct = viewState.subTab === id;
    const pctStr = pctVal !== null && pctVal !== undefined ? `${Number(pctVal).toFixed(1)}%` : "—";
    const w = pctVal !== null && pctVal !== undefined ? Math.max(0, Math.min(100, Number(pctVal))) : 0;
    const col = pctColorVar(pctVal);
    return `
      <button type="button" class="cmp-subtab ${isAct ? "active" : ""}" data-subtab="${id}">
        <div class="cmp-subtab-top">
          <span class="cmp-subtab-label">${esc(title)}</span>
          <span class="cmp-subtab-pct mono" style="color:${col};">${esc(pctStr)}</span>
        </div>
        <div class="cmp-subtab-bar"><span style="width:${w}%;background:${col};"></span></div>
        <div class="cmp-subtab-sub">
          <span>${esc(subText)}</span>
          ${alertCount > 0 ? `<span class="cmp-subtab-alert">${alertCount} diff</span>` : ""}
        </div>
      </button>`;
  };

  const visPct = vis.pct ?? activeItem.visual_pct;
  const smPct = sm.pct ?? activeItem.state_memory_pct;
  const acPct = ac.pct ?? activeItem.audio_config_pct;
  const srPct = sr.pct ?? activeItem.stability_rhi_pct;
  const combinedSysPct =
    acPct !== null && acPct !== undefined && srPct !== null && srPct !== undefined
      ? (Number(acPct) + Number(srPct)) / 2
      : srPct ?? acPct;

  const visSub = shotsCount
    ? `${shotsCount} frames${vis.worst_pct != null ? ` · worst ${Number(vis.worst_pct).toFixed(1)}%` : ""}`
    : "No screenshots";
  const smSub = `${sm.shared_samples || 0} state pts · ${sm.save_checkpoints || (cmp?.save_comparisons || []).length} .ess`;
  const sysSub = `${sr.rhi_errors || 0} RHI · ${ac.audio_errors || 0} audio err`;
  const chkPct = obs.length
    ? ((obs.length - nonMatchCount) * 100) / obs.length
    : activeItem.headline_pct;
  const chkSub = `${obs.length - nonMatchCount}/${obs.length} matched · exclusions`;

  return `
    <div class="cmp-subtabs" role="tablist" aria-label="Inspection tracks">
      ${mkTab("visual", "1. Visual Frames", visPct, visSub)}
      ${mkTab("state", "2. State & .ess Saves", smPct, smSub, sm.discrete_failures || 0)}
      ${mkTab("subsys", "3. Audio, Config & RHI", combinedSysPct, sysSub, (sr.rhi_errors || 0) + (ac.audio_errors || 0))}
      ${mkTab("checks", "4. Checks & Exclusions", chkPct, chkSub, nonMatchCount)}
    </div>`;
}

function renderVisualPanelHtml(cmp) {
  const shots = cmp?.shots || [];
  const modes = [
    [1, "Side-by-Side", "1"],
    [2, "Retail", "2"],
    [3, "viblivion", "3"],
    [4, "Diff ×4", "4"],
    [5, "Blink", "5"],
    [6, "Split Wipe", "6"],
    [7, "Overlay", "7"],
  ];

  const shotSelectOptions = shots
    .map((s, idx) => {
      const m = s.metrics;
      const summary = m
        ? `${Number(m.comparable_visual_match_pct ?? m.ssim * 100).toFixed(1)}% · ${m.frame_verdict || s.effective_status}`
        : s.effective_status;
      return `<option value="${idx}" ${idx === viewState.shotIndex ? "selected" : ""}>Frame f${s.frame} — ${summary}</option>`;
    })
    .join("");

  const railHtml = shots
    .map((s, idx) => {
      const m = s.metrics;
      const tSha = s.cand_sha256 || s.ref_sha256;
      const fv = m?.frame_verdict || s.effective_status || "muted";
      const normStatus = String(fv).toLowerCase();
      const pctVal = m ? m.comparable_visual_match_pct ?? m.ssim * 100 : null;
      const pctStr = pctVal !== null ? `${Number(pctVal).toFixed(1)}%` : "—";
      return `
        <button type="button" class="shot-card ${idx === viewState.shotIndex ? "active" : ""}" data-sidx="${idx}" title="Frame ${s.frame} · ${pctStr} (${fv})">
          ${
            tSha
              ? `<img class="shot-card-thumb" src="${esc(thumbUrl(tSha))}" alt="f${s.frame}" loading="lazy" decoding="async">`
              : `<div class="shot-card-thumb"></div>`
          }
          <div class="shot-card-meta">
            <span class="shot-card-frame">f${s.frame}</span>
            <span class="shot-card-ssim" style="color:${pctColorVar(pctVal)};font-weight:700;">${pctStr}</span>
          </div>
          <div class="shot-card-bar status-${esc(normStatus)}"></div>
        </button>`;
    })
    .join("");

  return `
    <section class="card compare-controls" style="gap:10px;">
      <div class="cmp-stage-toolbar">
        <div class="segmented" role="tablist" aria-label="Comparison view mode">
          ${modes
            .map(
              ([id, lbl, key]) =>
                `<button type="button" class="cmp-mode ${viewState.mode === id ? "active" : ""}" data-mode="${id}" title="Shortcut: ${key}"><span class="cmp-keycap">${key}</span>${lbl}</button>`
            )
            .join("")}
        </div>

        <div class="toolbar" style="gap:8px;margin-left:auto;">
          <label class="cmp-slider-ctl ${viewState.mode === 5 ? "" : "hidden"}" id="blink-ctl">
            <span>Speed</span>
            <input id="blink-ms" type="range" min="120" max="1200" step="40" value="${viewState.blinkMs}">
            <span id="blink-ms-val" class="mono">${viewState.blinkMs}ms</span>
          </label>
          <label class="cmp-slider-ctl ${viewState.mode === 6 ? "" : "hidden"}" id="wipe-ctl" title="Or drag directly across the image!">
            <span>Split</span>
            <input id="wipe-pct" type="range" min="0" max="100" value="${viewState.wipePct}">
            <span id="wipe-pct-val" class="mono">${viewState.wipePct}%</span>
          </label>
          <label class="cmp-slider-ctl ${viewState.mode === 7 ? "" : "hidden"}" id="overlay-ctl">
            <span>Blend</span>
            <input id="overlay-alpha" type="range" min="0" max="100" value="${Math.round(viewState.overlayAlpha * 100)}">
            <span id="overlay-alpha-val" class="mono">${Math.round(viewState.overlayAlpha * 100)}%</span>
          </label>

          <label class="exempt-toggle" title="Show dashed cyan boxes for audited non-comparable regions">
            <input type="checkbox" id="cmp-show-exempt" ${viewState.showExempt ? "checked" : ""}>
            Exempt ROIs
          </label>
          <button type="button" id="cmp-next-box" class="btn btn-sm" title="Highlight next differing bounding box (N)">Diff Box (N)</button>
          <div class="segmented" aria-label="Zoom controls">
            <button type="button" id="zoom-out" title="Zoom out (-)">&minus;</button>
            <button type="button" id="zoom-fit" title="Reset zoom &amp; pan (0)"><span id="zoom-readout" class="mono">Fit</span></button>
            <button type="button" id="zoom-in" title="Zoom in (+)">+</button>
          </div>
        </div>
      </div>

      <div class="shot-nav-bar">
        <div class="shot-nav-group">
          <button type="button" id="shot-prev" class="btn btn-sm" ${shots.length <= 1 ? "disabled" : ""} title="Previous frame (Left Arrow)">&#9664;</button>
          <select id="shot-select" class="select mono" aria-label="Select capture frame">
            ${shotSelectOptions || `<option>No shots</option>`}
          </select>
          <button type="button" id="shot-next" class="btn btn-sm" ${shots.length <= 1 ? "disabled" : ""} title="Next frame (Right Arrow)">&#9654;</button>
          <span id="shot-pos" class="mono muted" style="font-size:12px;">${
            shots.length ? `${viewState.shotIndex + 1} / ${shots.length}` : "0 / 0"
          }</span>
        </div>

        <div class="shot-nav-group">
          <div id="cmp-metrics-strip" class="compare-metrics-strip"></div>
          <button type="button" id="cmp-classify-btn" class="btn btn-sm btn-primary" ${
            shots[viewState.shotIndex]?.signature_id ? "" : "disabled"
          }>Classify Frame</button>
        </div>
      </div>

      ${
        shots.length > 1
          ? `<div class="shot-rail" id="shot-rail">${railHtml}</div>`
          : ""
      }

      <div class="compare-stage-wrap" id="cmp-stage-wrap">
        <div class="compare-stage ${viewState.mode === 1 ? "side-by-side" : "single-pane"}" id="cmp-stage">
          <div class="pane" id="pane-primary">
            <div class="pane-label">
              <span id="label-primary">LEFT &middot; RETAIL 32-BIT</span>
              <span id="res-primary"></span>
            </div>
            <div class="pane-canvas-box">
              <canvas id="canvas-primary" class="shot-canvas"></canvas>
            </div>
          </div>
          <div class="pane ${viewState.mode === 1 ? "" : "hidden"}" id="pane-secondary">
            <div class="pane-label">
              <span id="label-secondary">RIGHT &middot; VIBLIVION 64-BIT</span>
              <span id="res-secondary"></span>
            </div>
            <div class="pane-canvas-box">
              <canvas id="canvas-secondary" class="shot-canvas"></canvas>
            </div>
          </div>
        </div>
      </div>

      <div class="pixel-hud" id="pixel-hud">
        <span>Hover image to inspect Retail vs viblivion RGB values</span>
        <span class="muted" style="margin-left:auto;">Hold <code>Space</code> to peek Retail &middot; Drag image in Wipe mode &middot; Ctrl+Wheel zoom</span>
      </div>
    </section>`;
}

function renderActiveSubPanelHtml(cmp) {
  if (viewState.subTab === "state") {
    return `
      <section class="card">
        <div class="card-header">
          <div class="card-title">Moment-by-Moment Semantic Game State</div>
          <span class="mono muted" style="font-size:12px;">
            ${cmp?.state_comparison?.comparable ? `Aligned on ${esc(cmp.state_comparison.aligned_by)}` : ""}
          </span>
        </div>
        ${renderSemanticState(cmp?.state_comparison)}
      </section>
      <section class="card">
        <div class="card-header">
          <div class="card-title">Save-State (.ess) Memory Checkpoints</div>
          <span class="mono muted" style="font-size:12px;">${(cmp?.save_comparisons || []).length} checkpoint(s)</span>
        </div>
        ${renderSaveComparisonsHtml(cmp?.save_comparisons)}
      </section>`;
  }
  if (viewState.subTab === "subsys") {
    return `
      <section class="card">
        <div class="card-header">
          <div class="card-title">Process Stability, Vulkan RHI, RendererInfo &amp; Audio</div>
        </div>
        ${renderSubsystemSectionHtml(cmp?.subsystem_checks)}
      </section>`;
  }
  if (viewState.subTab === "checks") {
    return renderChecksAndScopeHtml(cmp);
  }
  return renderVisualPanelHtml(cmp);
}

async function renderWorkspaceForCurrentSelection({ forceFetch = false } = {}) {
  const ws = document.getElementById("cmp-workspace");
  if (!ws) return;

  const grp = viewState.scenarioGroups.find((g) => g.name === viewState.activeScenario);
  const activeItem = viewState.activeItem;

  if (!activeItem) {
    viewState.cmpData = null;
    if (grp) {
      ws.innerHTML = renderUnrunScenarioWorkspaceHtml(grp);
      bindUnrunWorkspaceEvents();
    } else {
      ws.innerHTML = `
        <div id="cmp-live-banner" class="cmp-live-banner">${renderLiveBannerHtml(viewState.running)}</div>
        <div class="card">
          <div class="empty-state">
            <p><strong>No completed Retail vs viblivion scenario comparisons yet.</strong></p>
            <p>Pick any scenario on the left or open <a href="#scenarios">Scenarios</a> to launch your first test.</p>
          </div>
        </div>`;
    }
    return;
  }

  const seq = ++viewState.loadSeq;
  const key = cacheKey(activeItem.retail_run_id, activeItem.viblivion_run_id);
  let cmp = !forceFetch ? cmpReportCache.get(key) : null;

  if (!cmp) {
    ws.innerHTML = `
      <div id="cmp-live-banner" class="cmp-live-banner">${renderLiveBannerHtml(viewState.running)}</div>
      ${renderWorkspaceHeaderHtml(grp, activeItem, null)}
      <div class="card" style="padding:36px 20px;text-align:center;">
        <div class="cmp-spinner" aria-hidden="true"></div>
        <div style="margin-top:10px;font-weight:600;">Loading ${esc(activeItem.scenario_name)} comparison&hellip;</div>
        <div class="muted" style="font-size:12px;margin-top:4px;">Retail #${activeItem.retail_run_id} vs viblivion #${activeItem.viblivion_run_id}</div>
      </div>`;
    wireHeaderEvents();
    try {
      cmp = await fetchComparisonReport(activeItem.retail_run_id, activeItem.viblivion_run_id, {
        force: forceFetch,
      });
    } catch (err) {
      if (seq !== viewState.loadSeq) return;
      showToast(err.message || "Failed to load comparison details", "fail");
      ws.innerHTML = `
        <div class="card"><div class="empty-state">Failed to load comparison: ${esc(err.message)}</div></div>`;
      return;
    }
    if (seq !== viewState.loadSeq) return;
  }

  viewState.cmpData = cmp;
  const shots = cmp?.shots || [];
  if (viewState.shotIndex >= shots.length) viewState.shotIndex = 0;

  ws.innerHTML = `
    <div id="cmp-live-banner" class="cmp-live-banner">${renderLiveBannerHtml(viewState.running)}</div>
    ${renderWorkspaceHeaderHtml(grp, activeItem, cmp)}
    <div id="cmp-subpanel-host" style="display:flex;flex-direction:column;gap:12px;">
      ${renderActiveSubPanelHtml(cmp)}
    </div>`;

  wireHeaderEvents();
  await wireActiveSubPanelEvents();
}

function bindUnrunWorkspaceEvents() {
  document.getElementById("cmp-expand-sidebar")?.addEventListener("click", () => toggleSidebar(false));
  document.getElementById("cmp-unrun-lock60")?.addEventListener("change", (e) => {
    viewState.rerunLock60 = Boolean(e.target.checked);
  });
  document.getElementById("cmp-unrun-shim")?.addEventListener("change", (e) => {
    viewState.rerunShim = Boolean(e.target.checked);
    const cb = document.getElementById("cmp-unrun-lock60");
    if (cb) {
      if (viewState.rerunShim) {
        viewState.rerunLock60 = false;
        cb.checked = false;
      }
      cb.disabled = viewState.rerunShim;
    }
  });
  document.getElementById("cmp-run-unrun-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const scName = btn.dataset.sc;
    if (!scName) return;
    btn.disabled = true;
    btn.textContent = "Queuing A/B Test...";
    try {
      const payload = { scenario: scName, refresh_retail: false };
      if (viewState.rerunShim) payload.harness_mode = "shim";
      else if (viewState.rerunLock60) payload.parity_fps = 60;
      const res = await apiPost("/api/jobs", {
        kind: "scenario_ab_test",
        payload,
        priority: 75,
      });
      showToast(`Queued live A/B test #${res.job_id} for ${scName}${viewState.rerunShim ? " (Shim 60Hz)" : viewState.rerunLock60 ? " (60 FPS)" : ""}`, "ok", {
        label: "Run & Queue \u2192",
        href: "#live",
      });
      patchCompareLive("job_queued", { job_id: res.job_id, scenario: scName });
    } catch (err) {
      showToast(err.message || "Failed to enqueue test", "fail");
      btn.disabled = false;
      btn.textContent = "\u25B6 Run Retail vs viblivion A/B Test";
    }
  });
}

function toggleSidebar(collapse) {
  viewState.sidebarCollapsed =
    collapse !== undefined ? Boolean(collapse) : !viewState.sidebarCollapsed;
  document
    .getElementById("cmp-layout")
    ?.classList.toggle("sidebar-collapsed", viewState.sidebarCollapsed);
  renderWorkspaceForCurrentSelection();
}

function wireHeaderEvents() {
  document.getElementById("cmp-expand-sidebar")?.addEventListener("click", () => toggleSidebar(false));
  document.getElementById("cmp-prev-sc")?.addEventListener("click", () => stepScenario(-1));
  document.getElementById("cmp-next-sc")?.addEventListener("click", () => stepScenario(1));

  document.getElementById("cmp-run-select")?.addEventListener("change", (e) => {
    const [bStr, cStr] = String(e.target.value || "").split("_");
    const b = Number(bStr) || 0;
    const c = Number(cStr) || 0;
    const hit = viewState.comparisons.find(
      (item) => item.retail_run_id === b && item.viblivion_run_id === c
    );
    if (hit) {
      selectScenario(hit.scenario_name, hit);
    }
  });

  document.getElementById("cmp-jump-latest")?.addEventListener("click", (e) => {
    const b = Number(e.currentTarget.dataset.base) || 0;
    const c = Number(e.currentTarget.dataset.cand) || 0;
    const hit = viewState.comparisons.find(
      (item) => item.retail_run_id === b && item.viblivion_run_id === c
    );
    if (hit) selectScenario(hit.scenario_name, hit);
  });

  document.getElementById("cmp-recompute-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    btn.textContent = "Recomputing...";
    try {
      const fresh = await apiPost(
        `/api/comparisons/${viewState.baseId}/${viewState.candId}/recompute`,
        {}
      );
      storeReportCache(cacheKey(viewState.baseId, viewState.candId), fresh);
      showToast("Scorecard recomputed and saved", "ok");
      await refreshComparisonsIndexQuiet();
      await renderWorkspaceForCurrentSelection();
    } catch (err) {
      showToast(err.message || "Recompute failed", "fail");
      btn.disabled = false;
      btn.textContent = "\u21BB Recompute";
    }
  });

  document.getElementById("cmp-lock60")?.addEventListener("change", (e) => {
    viewState.rerunLock60 = Boolean(e.target.checked);
  });
  document.getElementById("cmp-shim")?.addEventListener("change", (e) => {
    viewState.rerunShim = Boolean(e.target.checked);
    const cb = document.getElementById("cmp-lock60");
    if (cb) {
      if (viewState.rerunShim) {
        viewState.rerunLock60 = false;
        cb.checked = false;
      }
      cb.disabled = viewState.rerunShim;
    }
  });

  document.getElementById("cmp-rerun-live")?.addEventListener("click", async (e) => {
    const scenarioName = viewState.activeItem?.scenario_name;
    if (!scenarioName) return;
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const payload = { scenario: scenarioName, refresh_retail: false };
      if (viewState.rerunShim) payload.harness_mode = "shim";
      else if (viewState.rerunLock60) payload.parity_fps = 60;
      const res = await apiPost("/api/jobs", {
        kind: "scenario_ab_test",
        payload,
        priority: 75,
      });
      showToast(`Started live A/B test #${res.job_id} for ${scenarioName}${viewState.rerunShim ? " (Shim 60Hz)" : viewState.rerunLock60 ? " (60 FPS)" : ""}`, "ok", {
        label: "Run & Queue \u2192",
        href: "#live",
      });
      patchCompareLive("job_queued", { job_id: res.job_id, scenario: scenarioName });
    } finally {
      setTimeout(() => {
        btn.disabled = false;
      }, 1500);
    }
  });

  document.querySelectorAll(".cmp-subtab").forEach((tabBtn) => {
    tabBtn.addEventListener("click", async () => {
      const nextTab = tabBtn.dataset.subtab || "visual";
      if (viewState.subTab === nextTab) return;
      viewState.subTab = nextTab;
      document.querySelectorAll(".cmp-subtab").forEach((b) => {
        b.classList.toggle("active", b.dataset.subtab === nextTab);
      });
      const host = document.getElementById("cmp-subpanel-host");
      if (host && viewState.cmpData) {
        host.innerHTML = renderActiveSubPanelHtml(viewState.cmpData);
        await wireActiveSubPanelEvents();
      }
    });
  });
}

async function wireActiveSubPanelEvents() {
  const cmp = viewState.cmpData;
  if (!cmp) return;

  if (viewState.subTab === "checks") {
    document.querySelectorAll(".cmp-jump-frame").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const frameNum = Number(btn.dataset.frame);
        const fIdx = (cmp.shots || []).findIndex((s) => Number(s.frame) === frameNum);
        viewState.subTab = "visual";
        if (fIdx >= 0) viewState.shotIndex = fIdx;
        await renderWorkspaceForCurrentSelection();
      });
    });
    document.querySelectorAll(".cmp-classify-sig").forEach((btn) => {
      btn.addEventListener("click", () => {
        openClassifyModal({
          signatureId: Number(btn.dataset.sig),
          label: btn.dataset.label || "Check",
          initialStatus: btn.dataset.status || "INTENTIONAL",
          initialDelta: btn.dataset.delta || "",
          initialNote: btn.dataset.note || "",
          initialPr: btn.dataset.pr || "",
        });
      });
    });
    return;
  }

  if (viewState.subTab !== "visual") return;

  const shots = cmp.shots || [];
  document.getElementById("cmp-show-exempt")?.addEventListener("change", (e) => {
    viewState.showExempt = Boolean(e.target.checked);
    drawActiveShot();
  });

  document.querySelectorAll(".cmp-mode").forEach((b) =>
    b.addEventListener("click", () => setMode(Number(b.dataset.mode)))
  );

  document.getElementById("shot-select")?.addEventListener("change", (e) =>
    switchShot(Number(e.target.value))
  );
  document.getElementById("shot-prev")?.addEventListener("click", () => {
    if (viewState.shotIndex > 0) switchShot(viewState.shotIndex - 1);
  });
  document.getElementById("shot-next")?.addEventListener("click", () => {
    if (viewState.shotIndex < shots.length - 1) switchShot(viewState.shotIndex + 1);
  });
  document.querySelectorAll(".shot-card").forEach((b) =>
    b.addEventListener("click", () => switchShot(Number(b.dataset.sidx)))
  );

  document.getElementById("zoom-out")?.addEventListener("click", () => applyZoom(viewState.zoom / 1.25));
  document.getElementById("zoom-in")?.addEventListener("click", () => applyZoom(viewState.zoom * 1.25));
  document.getElementById("zoom-fit")?.addEventListener("click", () => resetZoom());
  document.getElementById("cmp-next-box")?.addEventListener("click", () => jumpNextBox());
  document.getElementById("blink-ms")?.addEventListener("input", (e) => {
    viewState.blinkMs = Number(e.target.value);
    const v = document.getElementById("blink-ms-val");
    if (v) v.textContent = `${viewState.blinkMs}ms`;
    restartBlink();
  });
  document.getElementById("wipe-pct")?.addEventListener("input", (e) => {
    viewState.wipePct = Number(e.target.value);
    const v = document.getElementById("wipe-pct-val");
    if (v) v.textContent = `${viewState.wipePct}%`;
    drawActiveShot();
  });
  document.getElementById("overlay-alpha")?.addEventListener("input", (e) => {
    viewState.overlayAlpha = Number(e.target.value) / 100.0;
    const v = document.getElementById("overlay-alpha-val");
    if (v) v.textContent = `${Math.round(viewState.overlayAlpha * 100)}%`;
    drawActiveShot();
  });
  document.getElementById("cmp-classify-btn")?.addEventListener("click", () => {
    const shot = shots[viewState.shotIndex];
    if (!shot?.signature_id) return;
    openClassifyModal({
      signatureId: shot.signature_id,
      label: `Frame f${shot.frame}`,
      initialStatus: shot.classification_status || "INTENTIONAL",
      initialDelta: shot.classification_max_delta ?? "",
      initialNote: shot.classification_note || "",
      initialPr: shot.classification_pr_url || "",
    });
  });

  updateShotChrome();
  bindCanvasEvents();
  await loadActiveShotImages(shots[viewState.shotIndex]);
  preloadNeighborShots(shots, viewState.shotIndex);
}

async function refreshComparisonsIndexQuiet() {
  const cmpQs = new URLSearchParams({ limit: "200", include_scenarios: "true" });
  if (viewState.baseId && viewState.candId) {
    cmpQs.set("include_baseline", String(viewState.baseId));
    cmpQs.set("include_candidate", String(viewState.candId));
  }
  const payload = await apiGet(`/api/comparisons?${cmpQs.toString()}`);
  viewState.running = payload.running || [];
  viewState.comparisons = payload.comparisons || [];
  if (payload.scenarios) viewState.scenarios = payload.scenarios;
  viewState.scenarioGroups = buildScenarioGroups(
    viewState.scenarios,
    viewState.comparisons,
    viewState.running
  );
  if (viewState.activeItem) {
    const refreshed = viewState.comparisons.find(
      (c) =>
        c.retail_run_id === viewState.activeItem.retail_run_id &&
        c.viblivion_run_id === viewState.activeItem.viblivion_run_id
    );
    if (refreshed) viewState.activeItem = refreshed;
  }
  renderSidebarListHtml();
}

export function patchCompareLive(topic, payload = {}) {
  if (topic === "compare_finished" && payload.baseline_run_id && payload.candidate_run_id) {
    cmpReportCache.delete(cacheKey(payload.baseline_run_id, payload.candidate_run_id));
    showToast(
      `New comparison ready (#${payload.baseline_run_id} Retail vs #${payload.candidate_run_id} viblivion)`,
      "ok",
      {
        label: "View Latest \u2192",
        href: `#compare?baseline=${payload.baseline_run_id}&candidate=${payload.candidate_run_id}`,
      }
    );
  }

  if (viewState.liveRefreshTimer) return;
  viewState.liveRefreshTimer = setTimeout(async () => {
    viewState.liveRefreshTimer = null;
    if (!document.getElementById("cmp-layout")) return;
    try {
      await refreshComparisonsIndexQuiet();
      const bannerEl = document.getElementById("cmp-live-banner");
      if (bannerEl) bannerEl.innerHTML = renderLiveBannerHtml(viewState.running);
    } catch {
      // Transient SSE refresh error; next event retries cleanly.
    }
  }, 300);
}

export async function renderCompare(root) {
  clearListeners();
  const { params } = parseHash();
  const qBase = Number(params.get("baseline")) || 0;
  const qCand = Number(params.get("candidate")) || 0;
  const qFrame = Number(params.get("frame")) || 0;
  const qScenario = (params.get("scenario") || "").trim();

  // Render instant shell immediately so switching to Compare never freezes on old content
  if (!document.getElementById("cmp-layout")) {
    root.innerHTML = `
      <div class="cmp-layout ${viewState.sidebarCollapsed ? "sidebar-collapsed" : ""}" id="cmp-layout">
        <aside class="cmp-sidebar card" id="cmp-sidebar" aria-label="Scenario picker">
          <div class="cmp-sidebar-head">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <span class="cmp-sidebar-title">Scenarios</span>
              <button type="button" id="cmp-collapse-sidebar" class="btn btn-sm btn-ghost" title="Collapse sidebar for wider canvas">&laquo;</button>
            </div>
            <div class="cmp-search-wrap">
              <input
                id="cmp-sc-search"
                class="input cmp-sc-search"
                type="search"
                placeholder="Search scenarios (/)"
                value="${esc(viewState.sidebarQuery)}"
                autocomplete="off"
              >
            </div>
            <div class="cmp-filter-bar" id="cmp-sc-filter-bar"></div>
          </div>
          <div class="cmp-sc-list" id="cmp-sc-list">
            <div class="muted" style="padding:16px;font-size:12.5px;">Loading scenarios&hellip;</div>
          </div>
        </aside>
        <div class="cmp-workspace" id="cmp-workspace">
          <div class="card" style="padding:36px 20px;text-align:center;">
            <div class="cmp-spinner" aria-hidden="true"></div>
            <div style="margin-top:10px;font-weight:600;">Loading scenario comparisons&hellip;</div>
          </div>
        </div>
      </div>`;

    document.getElementById("cmp-collapse-sidebar")?.addEventListener("click", () => toggleSidebar(true));
    document.getElementById("cmp-sc-search")?.addEventListener("input", (e) => {
      viewState.sidebarQuery = e.target.value;
      renderSidebarListHtml();
    });
  }

  const cmpQs = new URLSearchParams({ limit: "200", include_scenarios: "true" });
  if (qBase && qCand) {
    cmpQs.set("include_baseline", String(qBase));
    cmpQs.set("include_candidate", String(qCand));
  }

  // Fire initial pair report fetch in parallel if baseline & candidate are already in URL!
  const parallelReportPromise =
    qBase && qCand ? fetchComparisonReport(qBase, qCand).catch(() => null) : null;

  const payload = await apiGet(`/api/comparisons?${cmpQs.toString()}`);
  if (parallelReportPromise) await parallelReportPromise;

  viewState.running = payload.running || [];
  viewState.comparisons = payload.comparisons || [];
  viewState.scenarios = payload.scenarios || [];
  viewState.scenarioGroups = buildScenarioGroups(
    viewState.scenarios,
    viewState.comparisons,
    viewState.running
  );

  const sel = resolveInitialSelection(viewState.comparisons, viewState.scenarioGroups, params);
  viewState.activeScenario = sel.scenario;
  viewState.activeItem = sel.item;
  viewState.baseId = sel.item ? sel.item.retail_run_id : 0;
  viewState.candId = sel.item ? sel.item.viblivion_run_id : 0;
  if (sel.fellBack) {
    showToast("Requested comparison unavailable; showing latest comparison.", "info");
  }
  if (qScenario && !sel.item) {
    viewState.sidebarFilter = "all";
  }

  renderSidebarListHtml();
  await renderWorkspaceForCurrentSelection();

  if (qFrame && viewState.cmpData?.shots) {
    const fIdx = viewState.cmpData.shots.findIndex((s) => Number(s.frame) === qFrame);
    if (fIdx >= 0) {
      viewState.subTab = "visual";
      await switchShot(fIdx);
    }
  }

  // Pre-warm the top 3 latest scenario reports silently in idle background so clicking them is 0ms
  setTimeout(() => {
    for (const g of viewState.scenarioGroups.filter((x) => x.latest).slice(0, 4)) {
      if (g.latest) prefetchReport(g.latest.retail_run_id, g.latest.viblivion_run_id);
    }
  }, 120);

  bindGlobalCompareKeys();
}

function bindGlobalCompareKeys() {
  viewState.keyHandler = (ev) => {
    if (!document.getElementById("cmp-layout")) {
      clearListeners();
      return;
    }
    const tag = document.activeElement?.tagName;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(tag)) {
      if (ev.key === "Escape") document.activeElement.blur();
      return;
    }
    if (ev.key === "/") {
      ev.preventDefault();
      if (viewState.sidebarCollapsed) toggleSidebar(false);
      document.getElementById("cmp-sc-search")?.focus();
      return;
    }
    if (ev.key === "[") {
      ev.preventDefault();
      stepScenario(-1);
      return;
    }
    if (ev.key === "]") {
      ev.preventDefault();
      stepScenario(1);
      return;
    }
    if (viewState.subTab !== "visual") return;

    const shots = viewState.cmpData?.shots || [];
    if (ev.key === " " && !ev.repeat) {
      ev.preventDefault();
      viewState.spacePeekRetail = true;
      drawActiveShot();
    } else if (ev.key >= "1" && ev.key <= "7") {
      setMode(Number(ev.key));
    } else if (ev.key.toLowerCase() === "n") {
      jumpNextBox();
    } else if (ev.key === "ArrowRight" && viewState.shotIndex < shots.length - 1) {
      ev.preventDefault();
      switchShot(viewState.shotIndex + 1);
    } else if (ev.key === "ArrowLeft" && viewState.shotIndex > 0) {
      ev.preventDefault();
      switchShot(viewState.shotIndex - 1);
    } else if (ev.key === "0") {
      resetZoom();
    } else if (ev.key === "+" || ev.key === "=") {
      applyZoom(viewState.zoom * 1.25);
    } else if (ev.key === "-") {
      applyZoom(viewState.zoom / 1.25);
    }
  };

  viewState.keyUpHandler = (ev) => {
    if (ev.key === " " && viewState.spacePeekRetail) {
      viewState.spacePeekRetail = false;
      drawActiveShot();
    }
  };

  window.addEventListener("keydown", viewState.keyHandler);
  window.addEventListener("keyup", viewState.keyUpHandler);
}

function setMode(nextMode) {
  viewState.mode = nextMode;
  document.querySelectorAll(".cmp-mode").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.mode) === nextMode);
  });
  document.getElementById("blink-ctl")?.classList.toggle("hidden", nextMode !== 5);
  document.getElementById("wipe-ctl")?.classList.toggle("hidden", nextMode !== 6);
  document.getElementById("overlay-ctl")?.classList.toggle("hidden", nextMode !== 7);

  const stage = document.getElementById("cmp-stage");
  const p2 = document.getElementById("pane-secondary");
  if (stage) {
    stage.classList.toggle("side-by-side", nextMode === 1);
    stage.classList.toggle("single-pane", nextMode !== 1);
  }
  if (p2) p2.classList.toggle("hidden", nextMode !== 1);

  restartBlink();
  drawActiveShot();
}

async function switchShot(nextIdx) {
  const shots = viewState.cmpData?.shots || [];
  if (!shots.length || nextIdx < 0 || nextIdx >= shots.length) return;
  viewState.shotIndex = nextIdx;
  viewState.boxIndex = -1;
  updateShotChrome();
  const activeCard = document.querySelector(`.shot-card[data-sidx="${nextIdx}"]`);
  activeCard?.scrollIntoView({ inline: "nearest", block: "nearest" });
  await loadActiveShotImages(shots[nextIdx]);
  preloadNeighborShots(shots, nextIdx);
}

function updateShotChrome() {
  const shots = viewState.cmpData?.shots || [];
  const shot = shots[viewState.shotIndex];

  document.querySelectorAll(".shot-card").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.sidx) === viewState.shotIndex);
  });
  const sel = document.getElementById("shot-select");
  if (sel) sel.value = String(viewState.shotIndex);
  const posEl = document.getElementById("shot-pos");
  if (posEl) posEl.textContent = shots.length ? `${viewState.shotIndex + 1} / ${shots.length}` : "0 / 0";
  const prevBtn = document.getElementById("shot-prev");
  const nextBtn = document.getElementById("shot-next");
  if (prevBtn) prevBtn.disabled = viewState.shotIndex <= 0;
  if (nextBtn) nextBtn.disabled = viewState.shotIndex >= shots.length - 1;

  const boxBtn = document.getElementById("cmp-next-box");
  const boxCount = shot?.metrics?.diff_boxes?.length || 0;
  if (boxBtn) {
    boxBtn.textContent = boxCount > 0 ? `Diff Boxes (${boxCount})` : "0 Diff Boxes";
    boxBtn.disabled = boxCount === 0;
  }

  const strip = document.getElementById("cmp-metrics-strip");
  if (strip) {
    if (!shot) {
      strip.innerHTML = "";
    } else if (!shot.metrics) {
      strip.innerHTML = `${badge(shot.effective_status)} <span class="metric-pill"><span class="metric-pill-k">Frame</span>f${shot.frame} (single side)</span>`;
    } else {
      const m = shot.metrics;
      const verdict = m.frame_verdict || shot.effective_status;
      const compPct = m.comparable_visual_match_pct ?? m.ssim * 100;
      const shiftHtml =
        m.shift_compensated_match_pct !== null && m.shift_compensated_match_pct !== undefined
          ? `<span class="metric-pill" title="Best match after camera/timing offset dx=${m.shift_best_dx} dy=${m.shift_best_dy}"><span class="metric-pill-k">Shift (${m.shift_best_dx >= 0 ? "+" : ""}${m.shift_best_dx}px)</span>${Number(m.shift_compensated_match_pct).toFixed(1)}%</span>`
          : "";
      const exHtml =
        Number(m.exempt_area_pct || 0) > 0
          ? `<span class="metric-pill" style="border-color:rgba(56,189,248,0.4);"><span class="metric-pill-k">Exempt</span>${Number(m.exempt_area_pct).toFixed(2)}%</span>`
          : "";
      strip.innerHTML = `
        ${badge(verdict)}
        <span class="metric-pill"><span class="metric-pill-k">Match</span><strong style="color:${pctColorVar(compPct)};">${Number(compPct).toFixed(1)}%</strong></span>
        <span class="metric-pill"><span class="metric-pill-k">Scene</span>${Number(m.scene_match_pct ?? 0).toFixed(1)}%</span>
        <span class="metric-pill"><span class="metric-pill-k">HUD</span><span style="color:${pctColorVar(m.hud_match_pct)};">${Number(m.hud_match_pct ?? 100).toFixed(1)}%</span></span>
        ${shiftHtml}
        ${exHtml}
        ${badge(shot.effective_status)}
      `;
    }
  }

  const clsBtn = document.getElementById("cmp-classify-btn");
  if (clsBtn) clsBtn.disabled = !shot?.signature_id;
}

async function loadActiveShotImages(shot) {
  if (!shot) {
    viewState.imgA = null;
    viewState.imgB = null;
    viewState.imgDiff = null;
    viewState.readCtxA = null;
    viewState.readCtxB = null;
    drawActiveShot();
    return;
  }
  const [imA, imB, imDiff] = await Promise.all([
    loadImageObj(shot.ref_sha256),
    loadImageObj(shot.cand_sha256),
    loadImageObj(shot.diff_sha256),
  ]);
  viewState.imgA = imA;
  viewState.imgB = imB;
  viewState.imgDiff = imDiff;
  viewState.readCtxA = buildSampler(imA);
  viewState.readCtxB = buildSampler(imB);
  restartBlink();
  drawActiveShot();
}

function clampPan(w, h) {
  if (viewState.zoom <= 1.0) {
    viewState.panX = 0;
    viewState.panY = 0;
    return;
  }
  const minPanX = w * (1.0 - viewState.zoom);
  const minPanY = h * (1.0 - viewState.zoom);
  viewState.panX = Math.min(0, Math.max(minPanX, viewState.panX));
  viewState.panY = Math.min(0, Math.max(minPanY, viewState.panY));
}

function applyZoom(nextZoom, pivotX = null, pivotY = null) {
  const base = viewState.imgA || viewState.imgB;
  const w = base?.naturalWidth || 640;
  const h = base?.naturalHeight || 480;
  const oldZoom = viewState.zoom;
  const clamped = Math.max(1.0, Math.min(8.0, nextZoom));
  if (clamped <= 1.01) {
    resetZoom();
    return;
  }
  if (pivotX !== null && pivotY !== null) {
    const imgX = (pivotX - viewState.panX) / oldZoom;
    const imgY = (pivotY - viewState.panY) / oldZoom;
    viewState.panX = pivotX - imgX * clamped;
    viewState.panY = pivotY - imgY * clamped;
  } else {
    const cx = w / 2;
    const cy = h / 2;
    const imgX = (cx - viewState.panX) / oldZoom;
    const imgY = (cy - viewState.panY) / oldZoom;
    viewState.panX = cx - imgX * clamped;
    viewState.panY = cy - imgY * clamped;
  }
  viewState.zoom = clamped;
  clampPan(w, h);
  drawActiveShot();
}

function resetZoom() {
  viewState.zoom = 1.0;
  viewState.panX = 0;
  viewState.panY = 0;
  drawActiveShot();
}

function restartBlink() {
  if (viewState.blinkTimer) {
    clearInterval(viewState.blinkTimer);
    viewState.blinkTimer = null;
  }
  if (viewState.mode === 5) {
    viewState.blinkTimer = setInterval(() => {
      if (!document.getElementById("cmp-stage")) {
        clearListeners();
        return;
      }
      viewState.blinkOnA = !viewState.blinkOnA;
      drawActiveShot();
    }, viewState.blinkMs);
  }
}

function jumpNextBox() {
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  const boxes = shot?.metrics?.diff_boxes || [];
  if (!boxes.length) {
    showToast("No differing bounding boxes in this shot.", "info");
    return;
  }
  viewState.boxIndex = (viewState.boxIndex + 1) % boxes.length;
  drawActiveShot();
}

function updatePaneLabels(w, h) {
  const base = viewState.cmpData?.baseline_run;
  const cand = viewState.cmpData?.candidate_run;
  const baseId = base?.id ?? viewState.baseId;
  const candId = cand?.id ?? viewState.candId;
  const buildLbl = viewState.activeItem?.viblivion_run?.build_label || "viblivion";
  const lbl1 = document.getElementById("label-primary");
  const lbl2 = document.getElementById("label-secondary");
  const res1 = document.getElementById("res-primary");
  const res2 = document.getElementById("res-secondary");

  const retailHeader = `LEFT \u00b7 RETAIL 32-BIT (#${baseId})`;
  const vibHeader = `RIGHT \u00b7 VIBLIVION 64-BIT (#${candId} \u00b7 ${buildLbl})`;
  const modeNames = {
    1: retailHeader,
    2: retailHeader,
    3: vibHeader,
    4: `DIFF \u00d74 AMPLIFIED (Retail #${baseId} vs viblivion #${candId})`,
    5: viewState.blinkOnA ? `BLINK \u00b7 RETAIL (#${baseId})` : `BLINK \u00b7 VIBLIVION (#${candId})`,
    6: `SPLIT WIPE \u00b7 ${viewState.wipePct}% (Drag across image to move split: Retail left | viblivion right)`,
    7: `OVERLAY \u00b7 ${Math.round(viewState.overlayAlpha * 100)}%`,
  };
  if (lbl1) {
    lbl1.textContent =
      viewState.spacePeekRetail && viewState.mode !== 1
        ? `PEEKING RETAIL 32-BIT (#${baseId}) — release Space to return`
        : modeNames[viewState.mode] || "VIEW";
  }
  if (lbl2) lbl2.textContent = vibHeader;
  const resText = `${w}\u00d7${h}`;
  if (res1) res1.textContent = resText;
  if (res2) res2.textContent = resText;

  const zReadout = document.getElementById("zoom-readout");
  if (zReadout) {
    const pct = Math.round(viewState.zoom * 100);
    zReadout.textContent = viewState.zoom <= 1.01 ? "Fit" : `${pct}%`;
  }
}

function drawActiveShot() {
  const c1 = document.getElementById("canvas-primary");
  const c2 = document.getElementById("canvas-secondary");
  if (!c1 || !c2) return;
  const ref = viewState.imgA;
  const cand = viewState.imgB;
  const diff = viewState.imgDiff;
  const base = ref || cand;
  if (!base) {
    c1.width = 640;
    c1.height = 360;
    const ctx = c1.getContext("2d");
    ctx.fillStyle = "#050912";
    ctx.fillRect(0, 0, c1.width, c1.height);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "13px sans-serif";
    ctx.fillText("No captured image for this frame", 20, 32);
    return;
  }

  const w = base.naturalWidth || 640;
  const h = base.naturalHeight || 480;
  clampPan(w, h);
  updatePaneLabels(w, h);

  const isZoomed = viewState.zoom > 1.01;
  const isWipeDrag = viewState.mode === 6 && !isZoomed;
  c1.classList.toggle("zoomed", isZoomed);
  c1.classList.toggle("wipe-interactive", isWipeDrag);
  c2.classList.toggle("zoomed", isZoomed);

  c1.width = w;
  c1.height = h;
  const ctx1 = c1.getContext("2d");
  ctx1.save();
  ctx1.clearRect(0, 0, w, h);
  ctx1.translate(viewState.panX, viewState.panY);
  ctx1.scale(viewState.zoom, viewState.zoom);

  if (viewState.mode === 1) {
    if (ref) ctx1.drawImage(ref, 0, 0);
    c2.width = w;
    c2.height = h;
    const ctx2 = c2.getContext("2d");
    ctx2.save();
    ctx2.clearRect(0, 0, w, h);
    ctx2.translate(viewState.panX, viewState.panY);
    ctx2.scale(viewState.zoom, viewState.zoom);
    if (cand) ctx2.drawImage(cand, 0, 0);
    drawHighlightBox(ctx2);
    ctx2.restore();
  } else if (viewState.spacePeekRetail && ref) {
    ctx1.drawImage(ref, 0, 0);
  } else {
    if (viewState.mode === 2 && ref) ctx1.drawImage(ref, 0, 0);
    else if (viewState.mode === 3 && cand) ctx1.drawImage(cand, 0, 0);
    else if (viewState.mode === 4 && diff) ctx1.drawImage(diff, 0, 0);
    else if (viewState.mode === 5) {
      const pic = viewState.blinkOnA ? ref || cand : cand || ref;
      if (pic) ctx1.drawImage(pic, 0, 0);
    } else if (viewState.mode === 6) {
      if (cand) ctx1.drawImage(cand, 0, 0);
      if (ref) {
        const splitX = Math.round((w * viewState.wipePct) / 100);
        ctx1.save();
        ctx1.beginPath();
        ctx1.rect(0, 0, splitX, h);
        ctx1.clip();
        ctx1.drawImage(ref, 0, 0);
        ctx1.restore();
        ctx1.strokeStyle = "#38bdf8";
        ctx1.lineWidth = Math.max(1.5, 2 / viewState.zoom);
        ctx1.beginPath();
        ctx1.moveTo(splitX, 0);
        ctx1.lineTo(splitX, h);
        ctx1.stroke();
      }
    } else if (viewState.mode === 7) {
      if (ref) ctx1.drawImage(ref, 0, 0);
      if (cand) {
        ctx1.globalAlpha = viewState.overlayAlpha;
        ctx1.drawImage(cand, 0, 0);
        ctx1.globalAlpha = 1.0;
      }
    }
  }
  drawHighlightBox(ctx1);
  ctx1.restore();
}

function drawExemptBoxes(ctx) {
  if (!viewState.showExempt) return;
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  const exList = shot?.metrics?.applied_exemptions || [];
  if (!exList.length) return;
  ctx.save();
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = Math.max(1.25, 1.5 / viewState.zoom);
  ctx.setLineDash([4, 3]);
  ctx.font = "10px monospace";
  ctx.fillStyle = "rgba(56, 189, 248, 0.9)";
  for (const ex of exList) {
    ctx.strokeRect(ex.x, ex.y, ex.w, ex.h);
    ctx.fillText("EXEMPT", ex.x + 2, Math.max(10, ex.y - 3));
  }
  ctx.restore();
}

function drawHighlightBox(ctx) {
  drawExemptBoxes(ctx);
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  const boxes = shot?.metrics?.diff_boxes || [];
  if (viewState.boxIndex < 0 || viewState.boxIndex >= boxes.length) return;
  const b = boxes[viewState.boxIndex];
  ctx.save();
  ctx.strokeStyle = "#f59e0b";
  ctx.lineWidth = Math.max(1.5, 2 / viewState.zoom);
  ctx.setLineDash([5, 3]);
  ctx.strokeRect(b.x, b.y, b.w, b.h);
  ctx.restore();
}

function bindCanvasEvents() {
  const c1 = document.getElementById("canvas-primary");
  const c2 = document.getElementById("canvas-secondary");
  const hud = document.getElementById("pixel-hud");
  if (!c1 || !c2 || !hud) return;

  let draggingPan = false;
  let draggingWipe = false;
  let lastX = 0;
  let lastY = 0;

  if (viewState.mouseUpHandler) {
    window.removeEventListener("mouseup", viewState.mouseUpHandler);
  }
  viewState.mouseUpHandler = () => {
    draggingPan = false;
    draggingWipe = false;
    c1.classList.remove("dragging");
    c2.classList.remove("dragging");
  };
  window.addEventListener("mouseup", viewState.mouseUpHandler);

  const updateWipeFromPointer = (e, canvas) => {
    const rect = canvas.getBoundingClientRect();
    if (!rect.width) return;
    const pct = Math.max(0, Math.min(100, Math.round(((e.clientX - rect.left) / rect.width) * 100)));
    viewState.wipePct = pct;
    const slider = document.getElementById("wipe-pct");
    if (slider) slider.value = String(pct);
    const val = document.getElementById("wipe-pct-val");
    if (val) val.textContent = `${pct}%`;
    drawActiveShot();
  };

  const wireCanvas = (canvas, isPrimary) => {
    canvas.onmousedown = (e) => {
      if (isPrimary && viewState.mode === 6 && viewState.zoom <= 1.01) {
        draggingWipe = true;
        updateWipeFromPointer(e, canvas);
        return;
      }
      if (viewState.zoom <= 1.01) return;
      draggingPan = true;
      lastX = e.clientX;
      lastY = e.clientY;
      canvas.classList.add("dragging");
    };

    canvas.onmousemove = (e) => {
      const rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;

      if (draggingWipe && isPrimary) {
        updateWipeFromPointer(e, canvas);
      } else if (draggingPan && viewState.zoom > 1.01) {
        const dx = ((e.clientX - lastX) * canvas.width) / rect.width;
        const dy = ((e.clientY - lastY) * canvas.height) / rect.height;
        viewState.panX += dx;
        viewState.panY += dy;
        lastX = e.clientX;
        lastY = e.clientY;
        drawActiveShot();
      }

      const canvasX = ((e.clientX - rect.left) * canvas.width) / rect.width;
      const canvasY = ((e.clientY - rect.top) * canvas.height) / rect.height;
      const imgX = Math.max(
        0,
        Math.min(canvas.width - 1, Math.floor((canvasX - viewState.panX) / viewState.zoom))
      );
      const imgY = Math.max(
        0,
        Math.min(canvas.height - 1, Math.floor((canvasY - viewState.panY) / viewState.zoom))
      );

      const rgbA = readPixel(viewState.readCtxA, imgX, imgY);
      const rgbB = readPixel(viewState.readCtxB, imgX, imgY);
      const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
      const m = shot?.metrics;

      const swatchA = rgbA
        ? `<span class="rgb-swatch" style="background:rgb(${rgbA.join(",")});"></span>Retail=(${rgbA.join(",")})`
        : "Retail=\u2014";
      const swatchB = rgbB
        ? `<span class="rgb-swatch" style="background:rgb(${rgbB.join(",")});"></span>viblivion=(${rgbB.join(",")})`
        : "viblivion=\u2014";
      const deltaStr =
        rgbA && rgbB
          ? `\u0394RGB=(${Math.abs(rgbA[0] - rgbB[0])},${Math.abs(rgbA[1] - rgbB[1])},${Math.abs(rgbA[2] - rgbB[2])})`
          : "";

      hud.innerHTML = `
        <span>xy=(${imgX}, ${imgY})</span>
        <span>${swatchA}</span>
        <span>${swatchB}</span>
        ${deltaStr ? `<span>${deltaStr}</span>` : ""}
        <span>Zoom=${Math.round(viewState.zoom * 100)}%</span>
        ${m ? `<span>SSIM=${m.ssim.toFixed(4)}</span>` : ""}
        <span class="muted" style="margin-left:auto;">Hold Space to peek Retail \u00b7 Ctrl+Wheel zoom</span>
      `;
    };

    // Plain wheel scrolls the page normally; zoom only with Ctrl or Alt modifier
    canvas.addEventListener(
      "wheel",
      (e) => {
        if (!(e.ctrlKey || e.altKey)) return;
        e.preventDefault();
        const rect = canvas.getBoundingClientRect();
        const cx = ((e.clientX - rect.left) * canvas.width) / Math.max(1, rect.width);
        const cy = ((e.clientY - rect.top) * canvas.height) / Math.max(1, rect.height);
        const factor = e.deltaY < 0 ? 1.2 : 1 / 1.2;
        applyZoom(viewState.zoom * factor, cx, cy);
      },
      { passive: false }
    );
  };

  wireCanvas(c1, true);
  wireCanvas(c2, false);
}

function openClassifyModal({
  signatureId,
  label,
  initialStatus = "INTENTIONAL",
  initialDelta = "",
  initialNote = "",
  initialPr = "",
}) {
  if (!signatureId) return;
  const statuses = [
    ["INTENTIONAL", "INTENTIONAL — Expected engine difference (waived)"],
    ["KNOWN_BUG", "KNOWN_BUG — Tracked viblivion bug"],
    ["MATCH", "MATCH — Within acceptable parity"],
    ["NEW_DIFF", "NEW_DIFF — Unreviewed difference"],
    ["REGRESSION", "REGRESSION — Confirmed regression"],
  ];
  openModal(`
    <div class="card-header">
      <div class="card-title">Classify Finding &mdash; ${esc(label)}</div>
      <button type="button" class="btn btn-sm btn-ghost" id="mdl-cancel-top">Close</button>
    </div>
    <div style="display:flex;flex-direction:column;gap:10px;">
      <div class="field-col">
        <label class="field-label" for="mdl-status">Classification</label>
        <select id="mdl-status" class="select">
          ${statuses
            .map(
              ([val, desc]) =>
                `<option value="${val}" ${val === initialStatus ? "selected" : ""}>${esc(desc)}</option>`
            )
            .join("")}
        </select>
      </div>
      <div class="field-col">
        <label class="field-label" for="mdl-delta">Scoped Waiver Threshold (max_delta, optional)</label>
        <input id="mdl-delta" class="input mono" type="number" step="0.1" value="${esc(initialDelta)}" placeholder="Leave blank for none">
      </div>
      <div class="field-col">
        <label class="field-label" for="mdl-note">Note (cause / PR details)</label>
        <textarea id="mdl-note" class="textarea" rows="3" placeholder="e.g., 1-px HUD bar top-edge clip">${esc(initialNote)}</textarea>
      </div>
      <div class="field-col">
        <label class="field-label" for="mdl-pr">PR / Issue URL (optional)</label>
        <input id="mdl-pr" class="input mono" type="url" value="${esc(initialPr)}" placeholder="https://github.com/...">
      </div>
      <div class="toolbar" style="justify-content:flex-end;margin-top:6px;">
        <button type="button" class="btn btn-ghost" id="mdl-cancel">Cancel</button>
        <button type="button" class="btn btn-primary" id="mdl-save">Save Classification</button>
      </div>
    </div>
  `);

  document.getElementById("mdl-cancel-top")?.addEventListener("click", closeModal);
  document.getElementById("mdl-cancel")?.addEventListener("click", closeModal);
  document.getElementById("mdl-save")?.addEventListener("click", async () => {
    const status = document.getElementById("mdl-status")?.value || "INTENTIONAL";
    const maxDeltaStr = document.getElementById("mdl-delta")?.value?.trim() || "";
    const note = document.getElementById("mdl-note")?.value?.trim() || "";
    const prUrl = document.getElementById("mdl-pr")?.value?.trim() || "";
    try {
      await apiPost(`/api/ledger/${signatureId}/classify`, {
        status,
        max_delta: maxDeltaStr ? Number(maxDeltaStr) : null,
        note,
        pr_url: prUrl,
      });
      closeModal();
      showToast("Finding classification saved", "ok");
      await refreshComparisonsIndexQuiet();
      await renderWorkspaceForCurrentSelection({ forceFetch: true });
    } catch (err) {
      showToast(err.message || "Failed to save classification", "fail");
    }
  });
}
