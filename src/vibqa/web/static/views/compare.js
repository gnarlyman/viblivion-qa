import {
  apiGet,
  apiPost,
  artifactUrl,
  badge,
  bindRunSettings,
  cmpHref,
  enginePair,
  engineTag,
  fpsText,
  esc,
  fmtDuration,
  fmtNum,
  fmtPct,
  fmtRelative,
  fmtSigned,
  fmtTime,
  isAttention,
  launchAbTest,
  openCommentModal,
  cmpRefErrorBadge,
  refErrorBadge,
  parseHash,
  pctColorVar,
  pctSpan,
  profileTags,
  reconcileRunBuild,
  replaceHashQuiet,
  runSettingsHtml,
  showToast,
  statusDotClass,
  tag,
  thumbUrl,
  toneFor,
} from "../api.js";

const RS_HEADER_IDS = {
  build: "cmp-build",
  lock60: "cmp-lock60",
  shim: "cmp-shim",
  iniToggle: "cmp-ini-toggle",
  iniPanel: "cmp-ini-panel",
  iniText: "cmp-ini-text",
  iniStatus: "cmp-ini-status",
  iniReset: "cmp-ini-reset",
};
const RS_UNRUN_IDS = {
  build: "cmp-unrun-build",
  lock60: "cmp-unrun-lock60",
  shim: "cmp-unrun-shim",
  iniToggle: "cmp-unrun-ini-toggle",
  iniPanel: "cmp-unrun-ini-panel",
  iniText: "cmp-unrun-ini-text",
  iniStatus: "cmp-unrun-ini-status",
  iniReset: "cmp-unrun-ini-reset",
};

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
  allRuns: [], // every run (incl. Retail-only, failed, not-yet-compared) from /api/runs
  runDetailCache: new Map(), // run id -> /api/runs/{id} payload (artifacts)
  openRunShots: new Set(), // run ids whose screenshot strip is expanded
  readyBuilds: [],
  scenarios: [],
  scenarioGroups: [],
  activeScenario: "",
  activeItem: null,
  sidebarCollapsed: false,
  sidebarFilter: "compared", // "compared" | "review" | "all"
  sidebarQuery: "",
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

function buildScenarioGroups(scenarios, comparisons, running, allRuns = viewState.allRuns) {
  const allRunsBySc = new Map();
  for (const r of allRuns || []) {
    const list = allRunsBySc.get(r.scenario_name) || [];
    list.push(r);
    allRunsBySc.set(r.scenario_name, list);
  }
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
  for (const [name, list] of allRunsBySc.entries()) {
    if (!scMap.has(name)) {
      scMap.set(name, { name, subsystem: "misc", intent: "", status: "confirmed", exit_frame: list[0]?.frames_run || 0, shot_frames: [] });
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
    const needsReview = isAttention(latest);
    const scRuns = (allRunsBySc.get(name) || []).slice().sort((a, b) => Number(b.id) - Number(a.id));
    const referenced = new Set(runs.flatMap((c) => [Number(c.retail_run_id), Number(c.viblivion_run_id)]));
    const newestReferenced = referenced.size ? Math.max(...referenced) : 0;
    // Runs no comparison uses that are newer than everything compared: the ones that would otherwise vanish.
    const newer = scRuns.filter((r) => !referenced.has(Number(r.id)) && Number(r.id) > newestReferenced && r.status !== "running");
    // Only successful runs can still be compared; failed ones are reported as failures.
    const pendingRuns = newer.filter((r) => r.status === "ok");
    const failedRuns = newer.filter((r) => r.status !== "ok");
    groups.push({
      allRuns: scRuns,
      // Newest comparison that has a score (the latest may be an UNDIFFED placeholder).
      lastScored: runs.find((c) => !c.undiffed && (c.headline_pct ?? c.mean_ssim) != null) || null,
      pendingRuns,
      failedRuns,
      hasRuns: scRuns.length > 0,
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
    const actA = a.hasComparison || a.hasRuns;
    const actB = b.hasComparison || b.hasRuns;
    if (actA !== actB) return actA ? -1 : 1;
    // Most recent activity first: a new uncompared run counts as activity too.
    const lastA = Math.max(Number(a.allRuns[0]?.id || 0), Number(a.latest?.viblivion_run_id || 0));
    const lastB = Math.max(Number(b.allRuns[0]?.id || 0), Number(b.latest?.viblivion_run_id || 0));
    return lastB - lastA || a.name.localeCompare(b.name);
  });
  return groups;
}

function getFilteredScenarioGroups() {
  const q = viewState.sidebarQuery.trim().toLowerCase();
  let mode = viewState.sidebarFilter;
  const comparedCount = viewState.scenarioGroups.filter((g) => g.hasComparison || g.hasRuns || g.live).length;
  if (mode === "compared" && comparedCount === 0) {
    mode = "all";
  }

  return viewState.scenarioGroups.filter((g) => {
    if (mode === "compared" && !g.hasComparison && !g.hasRuns && !g.live) return false;
    if (mode === "review" && !g.live && !g.pendingRuns.length) return false;
    if (!q) return true;
    const buildStr = g.runs.map((r) => `${r.retail_run_id} ${r.viblivion_run_id} ${r.viblivion_run?.build_label || ""}`).join(" ");
    const hay = `${g.name} ${g.subsystem} ${g.intent} ${buildStr}`.toLowerCase();
    return hay.includes(q);
  });
}

// Display names of the two sides: Retail vs viblivion, or Build A vs Build B for two viblivion runs.
const L = { a: "Retail", b: "viblivion", buildPair: false };
function setPairLabels(item) {
  if (item?.is_build_pair) Object.assign(L, { a: "Build A", b: "Build B", buildPair: true });
  else Object.assign(L, { a: "Retail", b: "viblivion", buildPair: false });
}

let buildsCache = null;
async function buildsById() {
  if (!buildsCache) buildsCache = apiGet("/api/builds?limit=500").then((j) => new Map((j.builds || []).map((b) => [Number(b.id), b])));
  return buildsCache;
}
function buildLabelOf(builds, id) {
  const b = builds.get(Number(id));
  return b ? b.label || b.git_ref || `build ${id}` : `build ${id}`;
}

/**
 * A pair not in the comparison list as a workspace item: viblivion vs viblivion (build A vs build B),
 * or Retail vs viblivion not compared yet (its report is computed on open). Null for any other pair.
 */
async function buildPairItem(baseId, candId) {
  const [a, b, builds] = await Promise.all([apiGet(`/api/runs/${baseId}`), apiGet(`/api/runs/${candId}`), buildsById()]);
  if (b.engine_kind !== "viblivion" || a.scenario_name !== b.scenario_name) return null;
  if (a.engine_kind !== "viblivion" && a.engine_kind !== "retail") return null;
  const isBuildPair = a.engine_kind === "viblivion";
  const side = (r) => ({
    ...(r.summary || {}),
    id: Number(r.id),
    status: r.status,
    frames_run: r.frames_run,
    started_at: r.started_at,
    finished_at: r.finished_at,
    build_id: r.build_id,
    build_label: buildLabelOf(builds, r.build_id),
  });
  const grp = viewState.scenarioGroups.find((g) => g.name === a.scenario_name);
  return {
    scenario_name: a.scenario_name,
    subsystem: grp?.subsystem || "",
    scenario_intent: grp?.intent || "",
    retail_run_id: Number(a.id),
    viblivion_run_id: Number(b.id),
    retail_run: side(a),
    viblivion_run: side(b),
    compared_at: "",
    headline_pct: null,
    verdict_label: "",
    is_build_pair: isBuildPair,
    is_adhoc_pair: true, // opened by hand: live refreshes must not replace it with the scenario's latest
    is_latest_for_scenario: true,
  };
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

/**
 * Live banners for the workspace:
 *  - a prominent notice when the SELECTED scenario is running/queued (with job + run ids and progress),
 *    making clear that the frames shown are from the previous comparison;
 *  - a compact strip listing other running/queued scenarios.
 */
function renderLiveBannerHtml(running) {
  const grp = viewState.scenarioGroups.find((g) => g.name === viewState.activeScenario);
  const all = running || [];
  const active = all.filter((r) => r.scenario_name === viewState.activeScenario);
  const others = all.filter((r) => r.scenario_name !== viewState.activeScenario);
  const notice = active.length ? renderActiveLiveNoticeHtml(active[0], viewState.activeItem, grp) : "";
  const strip = others.length
    ? `<div class="cmp-live-strip">
         <span class="pulse-dot"></span>
         <span class="muted">Also in progress:</span>
         ${others
           .slice(0, 3)
           .map(
             (r) =>
               `<button type="button" class="cmp-live-chip" data-live-sc="${esc(r.scenario_name)}"><span class="mono">${esc(
                 r.scenario_name
               )}</span><span class="muted">${esc(r.status === "queued" ? "queued" : r.phase || "running")}</span></button>`
           )
           .join("")}
         ${others.length > 3 ? `<span class="muted">+${others.length - 3} more</span>` : ""}
         <a class="btn btn-sm btn-ghost" href="#live">Queue →</a>
       </div>`
    : "";
  return `${notice}${strip}`;
}

function renderActiveLiveNoticeHtml(live, activeItem, grp) {
  const isQueued = live.status === "queued";
  const target = Number(live.target_exit_frame || 0);
  const pct = target > 0 ? Math.min(100, Math.round((Number(live.frames_run || 0) * 100) / target)) : 0;
  const pinned = activeItem && (activeItem.is_adhoc_pair || activeItem.is_build_pair);
  const prevCompared = pinned
    ? `Below is the pair you opened, ${enginePair(
        activeItem.retail_run_id,
        activeItem.viblivion_run_id,
        activeItem.viblivion_run?.build_label || ""
      )}; it stays open when this run finishes.`
    : activeItem
    ? `Frames and numbers below are from the <strong>previous comparison</strong> ${enginePair(
        activeItem.retail_run_id,
        activeItem.viblivion_run_id,
        activeItem.viblivion_run?.build_label || ""
      )} <span class="muted">compared ${esc(fmtRelative(activeItem.compared_at))}</span>. This view switches to the new comparison when the run finishes.`
    : `Results will appear here when the run finishes.`;
  const runningCount = (grp?.runs || []).length;
  return `
    <section class="live-notice ${isQueued ? "is-queued" : ""}" id="cmp-live-notice">
      ${
        live.latest_shot_sha
          ? `<img class="live-notice-frame" src="${esc(artifactUrl(live.latest_shot_sha))}" alt="Latest live frame" title="Latest frame captured by the running engine">`
          : ""
      }
      <div class="live-notice-body">
        <div class="live-notice-title">
          <span class="pulse-dot"></span>
          <strong>${isQueued ? "Queued" : "Running now"}</strong>
          <span class="mono">job #${esc(live.job_id ?? "—")}</span>
          ${live.phase && !isQueued ? badge("running", live.phase) : ""}
          ${live.active_run_id ? engineTag(live.active_engine, live.active_run_id) : ""}
          ${live.viblivion_build_label ? tag(live.viblivion_build_label, { title: "viblivion build for this job" }) : ""}
          ${live.started_at && !isQueued ? `<span class="muted mono">${esc(fmtDuration(live.started_at))}</span>` : ""}
        </div>
        ${
          isQueued
            ? `<div class="muted">Waiting for a worker slot.</div>`
            : live.active_run_id
              ? `<div class="live-notice-progress">
                   <div class="progress-track is-live"><div class="progress-fill" style="width:${pct}%;"></div></div>
                   <span class="mono">frame ${live.frames_run}/${target || "?"} · ${pct}% · shots ${live.shots_captured}/${live.expected_shots || "?"}${
                     fpsText(live.fps) ? ` · <span class="live-fps">${esc(fpsText(live.fps))}</span>` : ""
                   }</span>
                 </div>`
              : `<div class="muted">Between engine runs (${esc(live.phase || "working")}).</div>`
        }
        <div class="live-notice-stale">${prevCompared}${runningCount > 1 ? ` <span class="muted">${runningCount} earlier comparisons exist.</span>` : ""}</div>
      </div>
      <a class="btn btn-sm" href="#live">Queue →</a>
    </section>`;
}

function wireLiveBanner() {
  document.querySelectorAll("#cmp-live-banner [data-live-sc]").forEach((b) =>
    b.addEventListener("click", () => selectScenario(b.dataset.liveSc, null, true))
  );
}

function renderSidebarListHtml() {
  const listEl = document.getElementById("cmp-sc-list");
  const countsEl = document.getElementById("cmp-sc-filter-bar");
  if (!listEl) return;

  const comparedCount = viewState.scenarioGroups.filter((g) => g.hasComparison || g.hasRuns || g.live).length;
  const reviewCount = viewState.scenarioGroups.filter((g) => g.live || g.pendingRuns.length).length;
  const allCount = viewState.scenarioGroups.length;
  const effFilter =
    viewState.sidebarFilter === "compared" && comparedCount === 0 ? "all" : viewState.sidebarFilter;

  if (countsEl) {
    countsEl.innerHTML = `
      <button type="button" class="cmp-filter-pill ${effFilter === "compared" ? "active" : ""}" data-sfilt="compared">
        Has runs <span>${comparedCount}</span>
      </button>
      <button type="button" class="cmp-filter-pill ${effFilter === "review" ? "active" : ""}" data-sfilt="review" title="Scenarios running now or with runs not compared yet">
        New runs <span>${reviewCount}</span>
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

      let rightHtml = `<span class="cmp-sc-unrun">Not run</span>`;
      let statusDotCls = "is-none";
      const pend = g.pendingRuns || [];
      const fails = g.failedRuns || [];
      const pendNote = !pend.length && fails.length
        ? `<span class="cmp-sc-subnote is-fail" title="${esc(fails.map((r) => `${r.engine_kind} #${r.id} (${r.status})`).join(", "))}">${fails.length} failed run${fails.length === 1 ? "" : "s"}</span>`
        : pend.length
        ? `<span class="cmp-sc-subnote is-new" title="${esc(pend.map((r) => `${r.engine_kind} #${r.id} (${r.status})`).join(", "))}">+${pend.length} new run${pend.length === 1 ? "" : "s"}</span>`
        : "";
      if (!latest && !g.live && g.hasRuns) {
        const r0 = g.allRuns[0];
        statusDotCls = r0.status === "ok" ? "is-warn" : "is-fail";
        rightHtml = `<span class="cmp-sc-pct mono muted">—</span><span class="cmp-sc-subnote" title="${esc(
          g.allRuns.map((r) => `${r.engine_kind} #${r.id} (${r.status})`).join(", ")
        )}">${esc(shortCaptureState(g.allRuns))}</span>`;
      }
      if (g.live) {
        statusDotCls = "is-live";
        rightHtml = `<span class="live-chip is-inline ${g.live.status === "queued" ? "is-queued" : ""}"><span class="pulse-dot"></span>${
          g.live.status === "queued" ? "Queued" : "Live"
        }</span>${
          latest && latest.headline_pct !== null && latest.headline_pct !== undefined
            ? `<span class="cmp-sc-subnote" title="Previous comparison">prev ${Number(latest.headline_pct).toFixed(1)}%</span>`
            : ""
        }`;
      } else if (latest && latest.undiffed) {
        // Newest viblivion run is not compared to Retail yet: show the last score, marked as old.
        const prev = g.lastScored;
        const prevPct = prev ? (prev.headline_pct ?? (prev.mean_ssim != null ? Number(prev.mean_ssim) * 100 : null)) : null;
        statusDotCls = prev ? statusDotClass(prev) : "is-warn";
        const why = `viblivion #${latest.viblivion_run_id} is not compared to Retail #${latest.retail_run_id} yet; open it to compute.` +
          (prev ? ` Shown: previous score (R#${prev.retail_run_id} vs V#${prev.viblivion_run_id}).` : "");
        rightHtml = `
          ${prevPct != null ? `<span class="cmp-sc-pct mono muted" title="${esc(why)}">${Number(prevPct).toFixed(1)}%</span>` : `<span class="cmp-sc-pct mono muted" title="${esc(why)}">—</span>`}
          <span class="cmp-sc-subnote is-new" title="${esc(why)}">pending</span>
        `;
      } else if (latest) {
        const pct = latest.headline_pct;
        statusDotCls = statusDotClass(latest);

        const pctStr =
          pct !== null && pct !== undefined
            ? `${Number(pct).toFixed(1)}%`
            : latest.mean_ssim !== null && latest.mean_ssim !== undefined
              ? `${(Number(latest.mean_ssim) * 100).toFixed(1)}%`
              : "—";
        const newestRun = (g.allRuns || []).reduce((a, r) => (!a || Number(r.id) > Number(a.id) ? r : a), null);
        const lastT = newestRun?.finished_at || newestRun?.started_at || latest.viblivion_run?.finished_at || latest.compared_at;
        const runsNote = `<span class="cmp-sc-subnote" title="Last run ${esc(fmtTime(lastT))}">${esc(fmtRelative(lastT))}</span>`;
        rightHtml = `
          <span class="cmp-sc-pct mono" style="color:${pctColorVar(pct)};">${esc(pctStr)}</span>
          ${pendNote || runsNote}
        `;
      }

      return `
        <button
          type="button"
          class="cmp-sc-item ${isSelected ? "active" : ""} ${!g.hasComparison && !g.hasRuns && !g.live ? "is-unrun" : ""}"
          data-sc-name="${esc(g.name)}"
          data-pref-base="${latest?.retail_run_id || ""}"
          data-pref-cand="${latest?.viblivion_run_id || ""}"
          title="${esc(g.intent || g.name)}"
        >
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
      ...missing.map((p) => badge("fail", `− ${p}`)),
      ...extra.map((p) => badge("warn", `+ ${p}`)),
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
        <thead><tr><th>#</th><th>${L.a}</th><th>${L.b}</th><th>Status</th></tr></thead>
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

// ---------------------------------------------------------------------------
// v4 report fields: environment drift, skill / created-form value diffs, console errors,
// and the full per-frame metric set (photometric fit, edge IoU, HUD max |Δ|, ...).
// ---------------------------------------------------------------------------

// Same thresholds the orchestrator uses to emit environment_drift observations.
const HOUR_DRIFT_THRESH = 0.02;
const TICK_DRIFT_THRESH_MS = 500;

function isFiniteNum(v) {
  return v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
}

function envDriftCount(env) {
  if (!env) return 0;
  return (
    (env.weather_mismatch ? 1 : 0) +
    (isFiniteNum(env.game_hour_delta) && Math.abs(Number(env.game_hour_delta)) > HOUR_DRIFT_THRESH ? 1 : 0) +
    (isFiniteNum(env.game_ticks_delta_ms) && Math.abs(Number(env.game_ticks_delta_ms)) > TICK_DRIFT_THRESH_MS ? 1 : 0)
  );
}

function consoleErrorsOf(cmp) {
  return cmp?.console_errors || cmp?.subsystem_checks?.audio_and_stats?.console_errors || [];
}

function hourDeltaHtml(v) {
  if (!isFiniteNum(v)) return `<span class="muted">—</span>`;
  const n = Number(v);
  const bad = Math.abs(n) > HOUR_DRIFT_THRESH;
  return `<span class="${bad ? "val-bad" : "val-ok"}" title="${fmtSigned(n * 60, 2)} game minutes">${fmtSigned(n, 4)} h</span>`;
}

function ticksDeltaHtml(v) {
  if (!isFiniteNum(v)) return `<span class="muted">—</span>`;
  const n = Number(v);
  const bad = Math.abs(n) > TICK_DRIFT_THRESH_MS;
  return `<span class="${bad ? "val-bad" : "val-ok"}">${fmtSigned(n, 0)} ms</span>`;
}

function weatherHtml(ref, cand, mismatch) {
  if (ref === null && cand === null) return `<span class="muted">—</span>`;
  return `<span class="mono">${esc(ref ?? "—")}</span> <span class="muted">→</span> <span class="mono ${
    mismatch ? "val-bad" : "val-ok"
  }">${esc(cand ?? "—")}</span>`;
}

/** Report-level environment drift + per-checkpoint drift + skill / created-form value diffs. */
function renderEnvironmentAndValuesHtml(cmp) {
  const env = cmp?.environment_drift;
  if (!env) {
    return `<div class="notice">This report predates environment / skill diffs. Use <strong>Recompute</strong> to regenerate it.</div>`;
  }
  const checkpoints = env.checkpoints || [];
  const usage = env.skill_usage_diffs || [];
  const levels = env.skill_level_diffs || [];
  const forms = env.created_form_diffs || [];
  const truncated = (shown, total) =>
    total > shown.length ? `<div class="muted small">Showing ${shown.length} of ${total}.</div>` : "";

  const cpTable = checkpoints.length
    ? `<div class="table-wrap"><table class="data-table">
         <thead><tr><th>Checkpoint</th><th>Weather (${L.a} → ${L.b})</th><th class="num">GameHour Δ</th><th class="num">Game ticks Δ</th><th>Status</th></tr></thead>
         <tbody>${checkpoints
           .map((c) => {
             const n = envDriftCount(c);
             return `<tr class="${n ? "is-bad" : ""}">
               <td class="mono">${esc(c.checkpoint)}.ess</td>
               <td>${weatherHtml(c.ref_weather, c.cand_weather, c.weather_mismatch)}</td>
               <td class="mono num">${hourDeltaHtml(c.game_hour_delta)}</td>
               <td class="mono num">${ticksDeltaHtml(c.game_ticks_delta_ms)}</td>
               <td>${n ? badge("warn", `${n} drift`) : badge("pass", "In sync")}</td>
             </tr>`;
           })
           .join("")}</tbody></table></div>`
    : "";

  const levelTable = levels.length
    ? `<h3 class="sub-title">Skill level diffs <span class="count">${env.skill_level_diff_count ?? levels.length}</span></h3>
       <div class="table-wrap"><table class="data-table">
         <thead><tr><th>Checkpoint</th><th>Skill</th><th class="num">${L.a}</th><th class="num">${L.b}</th><th class="num">Δ</th></tr></thead>
         <tbody>${levels
           .map(
             (d) => `<tr>
               <td class="mono">${esc(d.checkpoint || "")}</td>
               <td>${esc(d.skill_name ?? `#${d.skill_index}`)}</td>
               <td class="mono num">${esc(d.ref_levels ?? "—")}</td>
               <td class="mono num">${esc(d.cand_levels ?? "—")}</td>
               <td class="mono num val-bad">${
                 isFiniteNum(d.ref_levels) && isFiniteNum(d.cand_levels) ? fmtSigned(Number(d.cand_levels) - Number(d.ref_levels), 0) : "—"
               }</td>
             </tr>`
           )
           .join("")}</tbody></table></div>${truncated(levels, env.skill_level_diff_count || 0)}`
    : "";

  const usageTable = usage.length
    ? `<h3 class="sub-title">Skill usage (XP) diffs <span class="count">${env.skill_usage_diff_count ?? usage.length}</span></h3>
       <div class="table-wrap"><table class="data-table">
         <thead><tr><th>Checkpoint</th><th>Skill</th><th class="num">${L.a} usage</th><th class="num">${L.b} usage</th><th class="num">Δ</th></tr></thead>
         <tbody>${usage
           .map(
             (d) => `<tr>
               <td class="mono">${esc(d.checkpoint || "")}</td>
               <td>${esc(d.skill_name ?? `#${d.skill_index}`)}</td>
               <td class="mono num">${fmtNum(d.ref_usage, 4)}</td>
               <td class="mono num">${fmtNum(d.cand_usage, 4)}</td>
               <td class="mono num val-bad">${fmtSigned(d.delta, 4)}</td>
             </tr>`
           )
           .join("")}</tbody></table></div>${truncated(usage, env.skill_usage_diff_count || 0)}`
    : "";

  const formTable = forms.length
    ? `<h3 class="sub-title">Created form diffs <span class="count">${env.created_form_diff_count ?? forms.length}</span></h3>
       <div class="table-wrap"><table class="data-table">
         <thead><tr><th>Checkpoint</th><th>Form ID</th><th>Type</th><th>Reason</th><th>Subrecord differences</th></tr></thead>
         <tbody>${forms
           .map(
             (d) => `<tr>
               <td class="mono">${esc(d.checkpoint || "")}</td>
               <td class="mono">${esc(d.form_id ?? d.value ?? "—")}</td>
               <td class="mono">${esc(d.rec_type ?? "—")}</td>
               <td>${badge(d.reason === "extra_in_cand" ? "extra" : d.reason === "missing_in_cand" ? "missing" : "diff", (d.reason || "diff").replaceAll("_", " "))}</td>
               <td class="mono small wrap-cell">${(d.subrecord_diffs || []).map((s) => `<div>${esc(s)}</div>`).join("") || `<span class="muted">—</span>`}</td>
             </tr>`
           )
           .join("")}</tbody></table></div>${truncated(forms, env.created_form_diff_count || 0)}`
    : "";

  const nothing = !levels.length && !usage.length && !forms.length;
  return `
    <div class="metric-grid">
      <div class="metric"><div class="metric-k">Weather</div><div class="metric-v">${weatherHtml(env.ref_weather, env.cand_weather, env.weather_mismatch)}</div><div class="metric-h">${
        env.weather_mismatch ? "mismatch" : `${L.a} → ${L.b}`
      }</div></div>
      <div class="metric"><div class="metric-k">Max GameHour Δ</div><div class="metric-v mono">${hourDeltaHtml(env.game_hour_delta)}</div><div class="metric-h">threshold ±${HOUR_DRIFT_THRESH} h</div></div>
      <div class="metric"><div class="metric-k">Max game ticks Δ</div><div class="metric-v mono">${ticksDeltaHtml(env.game_ticks_delta_ms)}</div><div class="metric-h">threshold ±${TICK_DRIFT_THRESH_MS} ms</div></div>
      <div class="metric"><div class="metric-k">Skill level diffs</div><div class="metric-v mono ${env.skill_level_diff_count ? "val-bad" : "val-ok"}">${env.skill_level_diff_count ?? 0}</div></div>
      <div class="metric"><div class="metric-k">Skill usage diffs</div><div class="metric-v mono ${env.skill_usage_diff_count ? "val-bad" : "val-ok"}">${env.skill_usage_diff_count ?? 0}</div></div>
      <div class="metric"><div class="metric-k">Created form diffs</div><div class="metric-v mono ${env.created_form_diff_count ? "val-bad" : "val-ok"}">${env.created_form_diff_count ?? 0}</div></div>
    </div>
    ${cpTable}
    ${levelTable}
    ${usageTable}
    ${formTable}
    ${nothing ? `<div class="muted small" style="margin-top:8px;">Skill levels, skill usage and created forms match in every checkpoint.</div>` : ""}`;
}

function renderConsoleErrorsHtml(cmp) {
  const errs = consoleErrorsOf(cmp);
  if (!errs.length) return "";
  return `
    <div class="notice is-bad">
      <strong>${errs.length} console error${errs.length === 1 ? "" : "s"}</strong> in the viblivion Harness.log
      <pre class="code-pre is-compact">${esc(errs.join("\n"))}</pre>
    </div>`;
}

function biasSwatch(bias) {
  if (!Array.isArray(bias) || bias.length < 3) return `<span class="muted">—</span>`;
  const chan = ["R", "G", "B"];
  return `<span class="bias-row">${bias
    .map((v, i) => {
      const n = Number(v);
      const cls = Math.abs(n) >= 4 ? "val-bad" : Math.abs(n) >= 1.5 ? "val-warn" : "val-ok";
      return `<span class="bias-chan"><span class="bias-k chan-${chan[i].toLowerCase()}">${chan[i]}</span><span class="${cls}">${fmtSigned(n, 2)}</span></span>`;
    })
    .join("")}</span>`;
}

function ratioHtml(v, digits = 4, tol = 0.02) {
  if (!isFiniteNum(v)) return `<span class="muted">—</span>`;
  const n = Number(v);
  const off = Math.abs(n - 1);
  return `<span class="${off > tol * 2.5 ? "val-bad" : off > tol ? "val-warn" : "val-ok"}">${n.toFixed(digits)}</span>`;
}

/** Every numeric metric for the active frame, grouped. Updated on frame switch. */
function renderFrameMetricsHtml(shot) {
  if (!shot) return "";
  const m = shot.metrics;
  if (!m) {
    return `<div class="muted small">Only one engine captured frame f${esc(shot.frame)}; no pixel metrics.</div>`;
  }
  const pct = (v) => pctSpan(v, { digits: 2 });
  const num = (v, d = 4) => `<span class="mono">${fmtNum(v, d)}</span>`;
  const cell = (k, v, h = "") =>
    `<div class="metric"><div class="metric-k">${k}</div><div class="metric-v mono">${v}</div>${h ? `<div class="metric-h">${h}</div>` : ""}</div>`;
  const boxes = (m.diff_boxes || []).length;
  const photoGain =
    isFiniteNum(m.photometric_compensated_match_pct) && isFiniteNum(m.comparable_visual_match_pct)
      ? Number(m.photometric_compensated_match_pct) - Number(m.comparable_visual_match_pct)
      : null;

  return `
    <div class="metric-groups">
      <div class="metric-group">
        <div class="metric-group-title">Match</div>
        <div class="metric-grid">
          ${cell("Comparable match", pct(m.comparable_visual_match_pct), "headline")}
          ${cell("Raw match", pct(m.raw_visual_match_pct))}
          ${cell("Scene", pct(m.scene_match_pct))}
          ${cell("HUD", pct(m.hud_match_pct))}
          ${cell("SSIM", num(m.ssim))}
          ${cell("Comparable SSIM", num(m.comparable_ssim))}
          ${cell("Coverage", pct(m.comparable_coverage_pct), "compared area")}
          ${cell("Inliers", pct(m.comparable_inlier_pct), `raw ${fmtPct(m.raw_inlier_pct, 2)}`)}
        </div>
      </div>
      <div class="metric-group">
        <div class="metric-group-title">Error magnitude</div>
        <div class="metric-grid">
          ${cell("Tile max RMSE", num(m.tile_max_rmse, 3), `raw ${fmtNum(m.raw_tile_max_rmse, 3)}`)}
          ${cell("HUD tile max RMSE", num(m.hud_tile_max_rmse, 3))}
          ${cell("Mean |Δ|", num(m.mean_abs_diff, 3), "0–255")}
          ${cell("Max |Δ|", num(m.max_abs_diff, 0), "0–255")}
          ${cell(
            "HUD max |Δ|",
            isFiniteNum(m.hud_max_abs_diff)
              ? `<span class="${Number(m.hud_max_abs_diff) > 48 ? "val-bad" : Number(m.hud_max_abs_diff) > 16 ? "val-warn" : "val-ok"}">${m.hud_max_abs_diff}</span>`
              : `<span class="muted">—</span>`,
            "worst HUD channel, 0–255"
          )}
          ${cell("Diff pixels", `<span>${fmtNum(m.pct_diff_pixels, 3)}%</span>`, "of frame")}
          ${cell("Diff boxes", `<span>${boxes}</span>`, `${fmtNum(m.diff_box_area_pct, 2)}% of area`)}
          ${cell("Exempt area", `<span>${fmtNum(m.exempt_area_pct, 2)}%</span>`, `${(m.applied_exemptions || []).length} ROI(s)`)}
        </div>
      </div>
      <div class="metric-group">
        <div class="metric-group-title">Alignment &amp; photometric</div>
        <div class="metric-grid">
          ${cell(
            "Shift-compensated",
            pct(m.shift_compensated_match_pct),
            isFiniteNum(m.shift_best_dx) ? `dx ${fmtSigned(m.shift_best_dx, 0)} · dy ${fmtSigned(m.shift_best_dy, 0)} px` : ""
          )}
          ${cell(
            "Photometric-compensated",
            pct(m.photometric_compensated_match_pct),
            photoGain !== null ? `${fmtSigned(photoGain, 2)} pts vs raw` : "no aligned fit"
          )}
          ${cell("Luma gain", ratioHtml(m.photometric_gain, 4, 0.02), "vib = gain·retail + offset")}
          ${cell(
            "Luma offset",
            isFiniteNum(m.photometric_offset)
              ? `<span class="${Math.abs(Number(m.photometric_offset)) > 6 ? "val-bad" : Math.abs(Number(m.photometric_offset)) > 2 ? "val-warn" : "val-ok"}">${fmtSigned(m.photometric_offset, 2)}</span>`
              : `<span class="muted">—</span>`,
            "0–255"
          )}
          ${cell("Gamma ratio", ratioHtml(m.photometric_gamma_ratio, 4, 0.03), "1.0 = same curve")}
          ${cell("Color bias (vib − retail)", biasSwatch(m.color_bias_rgb), "mean per channel, 0–255")}
          ${cell(
            "Edge IoU",
            isFiniteNum(m.edge_iou)
              ? `<span class="${Number(m.edge_iou) < 0.6 ? "val-bad" : Number(m.edge_iou) < 0.85 ? "val-warn" : "val-ok"}">${Number(m.edge_iou).toFixed(4)}</span>`
              : `<span class="muted">—</span>`,
            "geometry agreement"
          )}
          ${m.size_mismatch ? cell("Size", `<span class="val-bad">${esc(m.ref_size)} vs ${esc(m.cand_size)}</span>`) : ""}
        </div>
      </div>
    </div>`;
}

function renderSemanticState(stateCmp) {
  if (!stateCmp?.comparable) {
    const refN = stateCmp?.ref_count ?? 0;
    const candN = stateCmp?.cand_count ?? 0;
    return `
      <div class="empty-state" style="padding:20px;">
        Semantic state alignment unavailable for this pair
        <span class="mono">(${L.a} samples: ${refN}, ${L.b} samples: ${candN})</span>.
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
               <th>${L.a} / ${L.b} Frame</th>
               <th>Cells (${L.a} / ${L.b})</th>
               <th>${L.a} Pos (X, Y, Z)</th>
               <th>${L.b} Pos (X, Y, Z)</th>
               <th>Pos Δ</th>
               <th>Yaw ${L.a} / ${L.b}</th>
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
               badge("known_bug", `${f.metric}=${f.value} (thresh ${f.threshold})`)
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
        <div class="muted" style="font-size:11px;">world entry ${L.a} f${stateCmp.ref_world_entry ?? "?"} · ${L.b} f${stateCmp.cand_world_entry ?? "?"}</div>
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
              ${
                sc.scored === false
                  ? badge("warn", "missing in Retail golden · not scored")
                  : badge("fail", sc.reason || "UNCOMPARABLE")
              }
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
        ? `<span title="Mutated state vs ${esc(ds.seed_name || "weye.ess")}">${badge(
            ds.delta_match_pct >= 98 ? "pass" : ds.delta_match_pct >= 80 ? "warn" : "fail",
            `Delta ${Number(ds.delta_match_pct).toFixed(2)}% (${ds.total_mutated} mutated)`
          )}</span>`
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
                        <thead><tr><th>Mutated Record</th><th>Cat</th><th>Flags (${L.a} / ${L.b})</th><th>Size</th><th>Status</th></tr></thead>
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
            <span class="mono muted" style="font-size:11.5px;">${L.a} ${(sc.ref_size_bytes / 1024).toFixed(1)} KB · ${L.b} ${(sc.cand_size_bytes / 1024).toFixed(1)} KB</span>
          </div>

          ${deltaBlockHtml}

          ${
            sc.environment_drift
              ? `<div class="save-env-line mono">
                   <span><span class="muted">weather</span> ${weatherHtml(sc.environment_drift.ref_weather, sc.environment_drift.cand_weather, sc.environment_drift.weather_mismatch)}</span>
                   <span><span class="muted">GameHour Δ</span> ${hourDeltaHtml(sc.environment_drift.game_hour_delta)}</span>
                   <span><span class="muted">ticks Δ</span> ${ticksDeltaHtml(sc.environment_drift.game_ticks_delta_ms)}</span>
                   <span><span class="muted">skill lvl</span> <span class="${(sc.skill_level_diffs || []).length ? "val-bad" : "val-ok"}">${(sc.skill_level_diffs || []).length}</span></span>
                   <span><span class="muted">skill XP</span> <span class="${(sc.skill_usage_diffs || []).length ? "val-bad" : "val-ok"}">${(sc.skill_usage_diffs || []).length}</span></span>
                   <span><span class="muted">created forms</span> <span class="${(sc.created_form_diffs || []).length ? "val-bad" : "val-ok"}">${(sc.created_form_diffs || []).length}</span></span>
                 </div>`
              : ""
          }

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
              <thead><tr><th>Core Save Invariant</th><th>${L.a}</th><th>${L.b}</th><th>Delta</th><th>Status</th></tr></thead>
              <tbody>${coreRows}</tbody>
            </table>
          </div>

          ${
            playerRows
              ? `<div class="table-wrap">
                   <table class="state-table">
                     <thead><tr><th>Player Record</th><th>Change Flags (${L.a} / ${L.b})</th><th>Payload Size</th><th>Status</th></tr></thead>
                     <tbody>${playerRows}</tbody>
                   </table>
                 </div>`
              : ""
          }

          ${
            globalDiffRows
              ? `<div class="table-wrap">
                   <table class="state-table">
                     <thead><tr><th>Global Diffs</th><th>${L.a}</th><th>${L.b}</th><th>Delta</th><th>Class</th></tr></thead>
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
        <td class="mono muted wrap-cell">${esc(c.detail)}</td>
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
            : `<div class="mono" style="color:var(--emerald);font-size:12px;">All ${ri.total_keys || 0} comparable shader/render capabilities match ${L.a} (${esc((ri.excluded_keys || []).join(", "))} excluded).</div>`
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
          <td class="mono muted wrap-cell">${esc(summary)}</td>
          <td class="muted wrap-cell">${esc(o.note || "")}</td>
          <td style="white-space:nowrap;">
            <div class="toolbar" style="gap:6px;flex-wrap:nowrap;">
              ${jumpBtn}
              <button
                type="button"
                class="btn btn-sm btn-ghost cmp-classify-sig"
                data-sig="${o.signature_id}"
                data-label="${esc(o.metric)}"
                data-status="${esc(o.classification_status || st)}"
                data-delta="${o.max_delta ?? ""}"
                data-note="${esc(o.note || "")}"
                data-pr="${esc(o.pr_url || "")}"
              >Comment</button>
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
      <section class="card">
        <div class="card-head">
          <div class="card-head-text">
            <h2 class="card-title">All checks <span class="count">${obs.length}</span></h2>
            <div class="card-sub">${unmatched.length} differing · differing checks listed first</div>
          </div>
          <div class="card-actions"><a class="btn btn-sm btn-ghost" href="#ledger?baseline=${viewState.baseId}&candidate=${viewState.candId}">Annotations →</a></div>
        </div>
        ${
          obsRowsHtml
            ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Check</th><th>Status</th><th class="num">Match</th><th>Value / summary</th><th>Note</th><th></th></tr></thead><tbody>${obsRowsHtml}</tbody></table></div>`
            : `<div class="empty-state"><div class="empty-title">No checks recorded for this pair</div></div>`
        }
      </section>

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


// ---------------------------------------------------------------------------
// Runs card: EVERY run of the scenario (Retail-only, failed, not yet compared),
// so nothing disappears just because it has no Retail+viblivion comparison.
// ---------------------------------------------------------------------------
const scenarioRunsCache = new Map(); // scenario -> { at, runs }

async function fetchScenarioRuns(name, { force = false } = {}) {
  const hit = scenarioRunsCache.get(name);
  if (hit && !force && Date.now() - hit.at < 15000) return hit.runs;
  const res = await apiGet(`/api/runs?scenario=${encodeURIComponent(name)}&limit=500`);
  const runs = (res.runs || []).slice().sort((a, b) => Number(b.id) - Number(a.id));
  scenarioRunsCache.set(name, { at: Date.now(), runs });
  return runs;
}

function runsCardShellHtml(grp) {
  if (!grp || (!grp.hasRuns && !grp.hasComparison)) return "";
  const pend = grp.pendingRuns || [];
  const open = !grp.hasComparison;
  return `
    <section class="card runs-card" id="cmp-runs-card">
      <details class="runs-disclosure" id="cmp-runs-details" ${open ? "open" : ""}>
        <summary class="card-head">
          <div class="card-head-text">
            <h2 class="card-title">Runs <span class="count" id="cmp-runs-count">${grp.allRuns.length || ""}</span></h2>
            <div class="card-sub">Every Retail and viblivion run of this scenario, including ones not compared yet</div>
          </div>
        </summary>
        <div id="cmp-runs-body"><div class="muted small">Loading runs…</div></div>
      </details>
    </section>`;
}

function partnerFor(run, runs) {
  const runWs = Boolean(run?.summary?.weather_sync);
  const okOf = (kind) =>
    runs.filter(
      (r) =>
        r.engine_kind === kind &&
        r.status === "ok" &&
        Boolean(r?.summary?.weather_sync) === runWs
    );
  if (run.engine_kind === "retail") {
    const vibs = okOf("viblivion");
    return vibs.find((v) => Number(v.id) > Number(run.id)) ? vibs.filter((v) => Number(v.id) > Number(run.id)).pop() : vibs[0] || null;
  }
  const rets = okOf("retail");
  return rets.find((r) => Number(r.id) < Number(run.id)) || rets[0] || null;
}

function runsTableHtml(runs) {
  const usedIn = new Map();
  for (const c of viewState.comparisons.filter((x) => x.scenario_name === viewState.activeScenario)) {
    for (const id of [c.retail_run_id, c.viblivion_run_id]) {
      const list = usedIn.get(Number(id)) || [];
      list.push(c);
      usedIn.set(Number(id), list);
    }
  }
  const active = viewState.activeItem;
  const rows = runs
    .map((r) => {
      const sm = r.summary || {};
      const cmps = usedIn.get(Number(r.id)) || [];
      const isActive = active && (Number(active.retail_run_id) === Number(r.id) || Number(active.viblivion_run_id) === Number(r.id));
      let cmpCell;
      if (cmps.length) {
        const c = cmps[0];
        cmpCell = `<a href="${cmpHref(c.retail_run_id, c.viblivion_run_id)}">${pctSpan(c.headline_pct)} <span class="muted small">vs #${
          r.engine_kind === "retail" ? c.viblivion_run_id : c.retail_run_id
        }</span></a>${cmps.length > 1 ? ` <span class="muted small">+${cmps.length - 1}</span>` : ""}`;
      } else if (r.status === "ok") {
        const p = partnerFor(r, runs);
        const oppKind = r.engine_kind === "retail" ? "viblivion" : "retail";
        const hasMismatchedOpp = !p && runs.some((x) => x.engine_kind === oppKind && x.status === "ok");
        cmpCell = p
          ? `<a class="btn btn-sm" href="${
              r.engine_kind === "retail" ? cmpHref(r.id, p.id) : cmpHref(p.id, r.id)
            }" title="Diff this run against ${esc(p.engine_kind)} #${p.id}">Compare with ${p.engine_kind === "retail" ? "Retail" : "viblivion"} #${p.id}</a>`
          : hasMismatchedOpp
            ? `<span class="muted small" title="Opposite-engine runs exist only with a different weather_sync setting">weather_sync mismatch</span>`
            : `<span class="muted small">no ${r.engine_kind === "retail" ? "viblivion" : "Retail"} run to pair</span>`;
      } else {
        cmpCell = `<span class="muted small">—</span>`;
      }
      const shotsTxt = sm.shots_expected ? `${sm.shots_captured ?? 0}/${sm.shots_expected}` : sm.shots_captured ?? "";
      const open = viewState.openRunShots.has(Number(r.id));
      const bad = !["ok", "running"].includes(r.status);
      return `
        <tr class="${bad ? "is-bad" : ""} ${isActive ? "is-current" : ""}">
          <td>${engineTag(r.engine_kind, r.id)}</td>
          <td>${badge(r.status === "ok" ? "done" : r.status, r.status)}</td>
          <td class="mono num">${r.frames_run ?? ""}</td>
          <td class="mono num">${esc(String(shotsTxt))}</td>
          <td class="mono">${esc(fmtDuration(r.started_at, r.finished_at))}</td>
          <td class="muted" title="${esc(fmtTime(r.started_at))}">${esc(fmtRelative(r.started_at))}</td>
          <td class="small">${[
            sm.render_devtype ? tag(sm.render_devtype) : "",
            sm.ini_overrides && Object.keys(sm.ini_overrides).length ? tag("INI", { title: JSON.stringify(sm.ini_overrides) }) : "",
            r.stuck_warning ? `<span class="text-danger" title="${esc(r.stuck_warning)}">${sm.orphaned ? "orphaned" : "stuck"}</span>` : "",
            refErrorBadge(sm),
          ].join(" ")}</td>
          <td>${cmpCell}</td>
          <td class="row-actions">${
            sm.shots_captured || r.status === "ok"
              ? `<button type="button" class="btn btn-sm btn-ghost btn-run-shots" data-run="${r.id}">${open ? "Hide shots" : "Shots"}</button>`
              : ""
          }</td>
        </tr>
        ${open ? `<tr class="run-shots-row"><td colspan="9"><div class="run-shots" data-run-shots="${r.id}"><span class="muted small">Loading screenshots…</span></div></td></tr>` : ""}`;
    })
    .join("");
  return `<div class="table-wrap is-scroll"><table class="data-table runs-table">
    <thead><tr><th>Run</th><th>Status</th><th class="num">Frames</th><th class="num">Shots</th><th>Duration</th><th>Started</th><th>Profile</th><th>Comparison</th><th></th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}

async function fillRunShots(runId) {
  const host = document.querySelector(`[data-run-shots="${runId}"]`);
  if (!host) return;
  try {
    let det = viewState.runDetailCache.get(runId);
    if (!det) {
      det = await apiGet(`/api/runs/${runId}`);
      viewState.runDetailCache.set(runId, det);
    }
    const shots = (det.artifacts || []).filter((a) => a.kind === "shot_png").sort((a, b) => Number(a.frame) - Number(b.frame));
    host.innerHTML = shots.length
      ? shots
          .map(
            (a) => `<a class="run-shot" href="${esc(artifactUrl(a.sha256))}" target="_blank" rel="noreferrer" title="Open full-size f${a.frame}">
                <img src="${esc(thumbUrl(a.sha256))}" alt="f${a.frame}" loading="lazy" decoding="async"><span class="mono">f${a.frame}</span></a>`
          )
          .join("")
      : `<span class="muted small">This run captured no screenshots.</span>`;
  } catch (err) {
    host.innerHTML = `<span class="text-danger small">Failed to load: ${esc(err.message)}</span>`;
  }
}

async function loadRunsCard({ force = false } = {}) {
  const body = document.getElementById("cmp-runs-body");
  if (!body) return;
  const name = viewState.activeScenario;
  let runs;
  try {
    runs = await fetchScenarioRuns(name, { force });
  } catch (err) {
    body.innerHTML = `<div class="text-danger small">Failed to load runs: ${esc(err.message)}</div>`;
    return;
  }
  if (name !== viewState.activeScenario || !document.getElementById("cmp-runs-body")) return;
  const countEl = document.getElementById("cmp-runs-count");
  if (countEl) countEl.textContent = String(runs.length);
  body.innerHTML = runs.length ? runsTableHtml(runs) : `<div class="muted small">No runs recorded for this scenario.</div>`;
  body.querySelectorAll(".btn-run-shots").forEach((b) =>
    b.addEventListener("click", () => {
      const id = Number(b.dataset.run);
      if (viewState.openRunShots.has(id)) viewState.openRunShots.delete(id);
      else viewState.openRunShots.add(id);
      loadRunsCard();
    })
  );
  for (const id of viewState.openRunShots) fillRunShots(id);
}

/** "Retail captured ×3 · viblivion not run yet" — what exists for a scenario without a comparison. */
function captureStateText(runs) {
  const ok = (k) => runs.filter((r) => r.engine_kind === k && r.status === "ok").length;
  const bad = (k) => runs.filter((r) => r.engine_kind === k && !["ok", "running"].includes(r.status)).length;
  const side = (k, label) => {
    const n = ok(k);
    const f = bad(k);
    if (n) return `${label} captured${n > 1 ? ` ×${n}` : ""}`;
    if (f) return `${label} failed${f > 1 ? ` ×${f}` : ""}`;
    return `${label} not run yet`;
  };
  return `${side("retail", "Retail")} · ${side("viblivion", "viblivion")}`;
}

/** Sidebar-sized version: "Retail ×4 · no vib". */
function shortCaptureState(runs) {
  const ok = (k) => runs.filter((r) => r.engine_kind === k && r.status === "ok").length;
  const r = ok("retail");
  const v = ok("viblivion");
  if (r && !v) return "Retail only";
  if (v && !r) return "vib only";
  if (!r && !v) return "runs failed";
  return "not compared";
}


// ---- Captures of a run with nothing to compare it with (viblivion-only / Retail-only scenarios) ----

function soloCapturesShellHtml(grp) {
  if (!(grp.allRuns || []).some((r) => r.status === "ok")) return "";
  return `<section class="card cmp-solo-card" id="cmp-solo-card"><div class="muted small">Loading captures&hellip;</div></section>`;
}

function soloRunLabel(builds, r) {
  const who = r.engine_kind === "retail" ? "Retail" : "viblivion";
  const b = r.engine_kind === "retail" ? "" : ` · ${buildLabelOf(builds, r.build_id)}`;
  return `${who} #${r.id}${b} · ${fmtRelative(r.finished_at || r.started_at)}`;
}

async function loadSoloCaptures(grp) {
  const host = document.getElementById("cmp-solo-card");
  if (!host) return;
  const name = grp.name;
  let runs;
  let builds;
  try {
    [runs, builds] = await Promise.all([fetchScenarioRuns(name), buildsById()]);
  } catch (err) {
    host.innerHTML = `<div class="text-danger small">Failed to load runs: ${esc(err.message)}</div>`;
    return;
  }
  if (viewState.activeScenario !== name || !document.getElementById("cmp-solo-card")) return;
  const ok = runs.filter((r) => r.status === "ok").sort((a, b) => Number(b.id) - Number(a.id));
  if (!ok.length) {
    host.remove();
    return;
  }
  const run = ok.find((r) => Number(r.id) === Number(viewState.soloRunId)) || ok[0];
  if (Number(viewState.soloRunId) !== Number(run.id)) viewState.soloShot = 0;
  viewState.soloRunId = Number(run.id);
  let det = viewState.runDetailCache.get(Number(run.id));
  if (!det) {
    try {
      det = await apiGet(`/api/runs/${run.id}`);
    } catch (err) {
      host.innerHTML = `<div class="text-danger small">Failed to load run #${run.id}: ${esc(err.message)}</div>`;
      return;
    }
    viewState.runDetailCache.set(Number(run.id), det);
  }
  if (viewState.activeScenario !== name || !document.getElementById("cmp-solo-card")) return;
  const shots = (det.artifacts || []).filter((a) => a.kind === "shot_png").sort((a, b) => Number(a.frame) - Number(b.frame));
  if (viewState.soloShot >= shots.length) viewState.soloShot = 0;
  const kinds = new Set(ok.map((r) => r.engine_kind));
  const scope = kinds.size > 1 ? "not compared yet" : kinds.has("retail") ? "Retail only" : "viblivion only";
  const isRetail = run.engine_kind === "retail";
  // Pairs this run can be compared in: Retail is always the baseline; between two viblivion runs
  // the other run is build A and this one build B (the usual build-vs-build orientation).
  const partners = ok.filter((r) => Number(r.id) !== Number(run.id) && !(isRetail && r.engine_kind === "retail"));
  const pairHref = (o) => (o.engine_kind === "retail" || isRetail
    ? cmpHref(isRetail ? run.id : o.id, isRetail ? o.id : run.id)
    : cmpHref(o.id, run.id));
  const runOpts = ok
    .map((r) => `<option value="${r.id}" ${Number(r.id) === Number(run.id) ? "selected" : ""}>${esc(soloRunLabel(builds, r))}</option>`)
    .join("");
  const vsOpts = partners
    .map((r) => `<option value="${esc(pairHref(r))}">${esc(soloRunLabel(builds, r))}</option>`)
    .join("");
  const cur = shots[viewState.soloShot];
  host.innerHTML = `
    <div class="cmp-solo-head">
      <h2 class="card-title">Captures</h2>
      <span class="muted small">${esc(scope)}: one run's screenshots, nothing to diff</span>
      <span class="cmp-solo-pickers">
        <label class="cmp-against"><span class="muted small">run</span>
          <select id="cmp-solo-run" class="select select-sm mono">${runOpts}</select></label>
        ${
          vsOpts
            ? `<label class="cmp-against" title="Open a comparison of this run with another run of the scenario">
                 <span class="muted small">compare with</span>
                 <select id="cmp-solo-vs" class="select select-sm mono"><option value="">choose a run…</option>${vsOpts}</select></label>`
            : ""
        }
      </span>
    </div>
    ${
      shots.length
        ? `<div class="cmp-solo-nav">
             <button type="button" class="btn btn-sm btn-ghost" id="cmp-solo-prev" title="Previous frame (←)">‹</button>
             <span class="mono">f${esc(String(cur.frame))} · ${viewState.soloShot + 1}/${shots.length}</span>
             <button type="button" class="btn btn-sm btn-ghost" id="cmp-solo-next" title="Next frame (→)">›</button>
             <span class="muted small">${isRetail ? "Retail 32-bit" : "viblivion 64-bit"} #${esc(String(run.id))}</span>
           </div>
           <a class="cmp-solo-stage" href="${esc(artifactUrl(cur.sha256))}" target="_blank" rel="noreferrer" title="Open full size">
             <img class="cmp-solo-img" src="${esc(artifactUrl(cur.sha256))}" alt="f${esc(String(cur.frame))}">
           </a>
           <div class="cmp-solo-strip">${shots
             .map(
               (a, i) => `<button type="button" class="cmp-solo-thumb ${i === viewState.soloShot ? "active" : ""}" data-i="${i}" title="f${a.frame}">
                   <img src="${esc(thumbUrl(a.sha256))}" alt="f${a.frame}" loading="lazy" decoding="async"><span class="mono">f${a.frame}</span></button>`
             )
             .join("")}</div>`
        : `<div class="muted small">Run #${esc(String(run.id))} captured no screenshots.</div>`
    }`;
  // Changing frames updates the card in place: the old image stays until the new one has loaded,
  // so the card keeps its height and the page does not jump.
  const stage = host.querySelector(".cmp-solo-stage");
  const img = host.querySelector(".cmp-solo-img");
  const fixStageSize = () => {
    if (stage && img?.naturalWidth) stage.style.aspectRatio = `${img.naturalWidth} / ${img.naturalHeight}`;
    host.style.minHeight = ""; // set while switching runs, see the run picker below
  };
  if (!img || img.complete) fixStageSize();
  else {
    img.addEventListener("load", fixStageSize, { once: true });
    img.addEventListener("error", fixStageSize, { once: true });
  }
  let want = 0;
  const show = (i) => {
    viewState.soloShot = i;
    const a = shots[i];
    const navLabel = host.querySelector(".cmp-solo-nav .mono");
    if (navLabel) navLabel.textContent = `f${a.frame} · ${i + 1}/${shots.length}`;
    host.querySelectorAll(".cmp-solo-thumb").forEach((b) => b.classList.toggle("active", Number(b.dataset.i) === i));
    const strip = host.querySelector(".cmp-solo-strip");
    const th = host.querySelector(`.cmp-solo-thumb[data-i="${i}"]`);
    if (strip && th) {
      // Scroll the strip sideways only; scrollIntoView could also scroll the page.
      const l = th.offsetLeft - strip.offsetLeft;
      if (l < strip.scrollLeft) strip.scrollLeft = l;
      else if (l + th.offsetWidth > strip.scrollLeft + strip.clientWidth) strip.scrollLeft = l + th.offsetWidth - strip.clientWidth;
    }
    const url = artifactUrl(a.sha256);
    const ticket = ++want;
    const pre = new Image();
    pre.onload = pre.onerror = () => {
      if (ticket !== want || !img?.isConnected) return;
      img.src = url;
      img.alt = `f${a.frame}`;
      if (stage) stage.href = url;
      fixStageSize();
    };
    pre.src = url;
    const next = shots[(i + 1) % shots.length];
    if (next) new Image().src = artifactUrl(next.sha256);
  };
  const step = (d) => {
    if (!shots.length) return;
    show((viewState.soloShot + d + shots.length) % shots.length);
  };
  document.getElementById("cmp-solo-prev")?.addEventListener("click", () => step(-1));
  document.getElementById("cmp-solo-next")?.addEventListener("click", () => step(1));
  host.querySelectorAll(".cmp-solo-thumb").forEach((b) => b.addEventListener("click", () => show(Number(b.dataset.i))));
  document.getElementById("cmp-solo-run")?.addEventListener("change", (e) => {
    viewState.soloRunId = Number(e.target.value);
    viewState.soloShot = 0;
    host.style.minHeight = `${host.offsetHeight}px`; // keep the page still until the new image loads
    loadSoloCaptures(grp);
  });
  document.getElementById("cmp-solo-vs")?.addEventListener("change", (e) => {
    if (e.target.value) location.hash = e.target.value;
  });
  viewState.soloStep = step;
  if (!viewState.soloKeysBound) {
    viewState.soloKeysBound = true;
    window.addEventListener("keydown", (ev) => {
      if (!document.getElementById("cmp-solo-card") || !viewState.soloStep) return;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") {
        ev.preventDefault();
        viewState.soloStep(ev.key === "ArrowLeft" ? -1 : 1);
      }
    });
  }
}

function renderUnrunScenarioWorkspaceHtml(grp) {
  const shotsTxt = (grp.shot_frames || []).length
    ? `${grp.shot_frames.length} screenshots (${grp.shot_frames.map((f) => `f${f}`).join(", ")})`
    : "No screenshot frames configured";
  return `
    <div id="cmp-live-banner" class="cmp-live-banner">${renderLiveBannerHtml(viewState.running)}</div>
    <section class="card cmp-top-card">
      <div class="cmp-title-row">
        ${
          viewState.sidebarCollapsed
            ? `<button type="button" id="cmp-expand-sidebar" class="icon-btn" title="Show scenario list">☰</button>`
            : ""
        }
        <h1 class="cmp-sc-heading mono">${esc(grp.name)}</h1>
        ${tag(grp.subsystem || "scenario")}
        ${grp.status && grp.status !== "confirmed" ? badge(grp.status) : ""}
      </div>
      ${grp.intent ? `<div class="cmp-intent-line">${esc(grp.intent)}</div>` : ""}
      <div class="detail-facts mono"><span><span class="muted">exit</span> f${grp.exit_frame}</span><span>${esc(shotsTxt)}</span></div>
    </section>
    ${soloCapturesShellHtml(grp)}
    <section class="card">
      <div class="empty-state">
        <div class="empty-title">${grp.hasRuns ? esc(captureStateText(grp.allRuns)) : grp.live ? "First run in progress" : "No runs yet"}</div>
        ${grp.hasRuns ? `<div class="muted small">A comparison appears once both a Retail and a viblivion run have finished.${grp.live ? " A run is in progress now." : ""}</div>` : ""}
        <div class="empty-body">
          An A/B test runs Retail (if no current golden exists) and viblivion with the same save and input script,
          then diffs screenshots, game state and <code>.ess</code> saves.
        </div>
        ${
          grp.live
            ? `<div class="empty-action"><a class="btn" href="#live">Open queue →</a></div>`
            : `<div class="empty-action">
                 ${runSettingsHtml(RS_UNRUN_IDS, { builds: viewState.readyBuilds, compact: true })}
                 <button type="button" id="cmp-run-unrun-btn" class="btn btn-primary" data-sc="${esc(grp.name)}">▶ Run A/B test</button>
               </div>`
        }
      </div>
    </section>
    ${runsCardShellHtml(grp)}`;
}

function renderWorkspaceHeaderHtml(grp, activeItem, cmp) {
  const sc = cmp?.scorecard;
  const topHeadline = sc?.headline_pct ?? activeItem.headline_pct;
  const topVerdict = sc?.verdict_label || activeItem.verdict_label || activeItem.overall_status;
  const buildLbl = activeItem.viblivion_run?.build_label || "viblivion";
  const runs = grp?.runs || [activeItem];
  const isLatest = Boolean(
    runs[0]
      ? runs[0].retail_run_id === activeItem.retail_run_id &&
        runs[0].viblivion_run_id === activeItem.viblivion_run_id
      : activeItem.is_latest_for_scenario
  );

  const runAge = (run) => {
    const t = run?.finished_at || run?.started_at;
    return t ? `<span class="run-age" title="Run finished ${esc(fmtTime(t))}">${esc(fmtRelative(t))}</span>` : "";
  };
  const bp = Boolean(activeItem.is_build_pair);
  const pairWithAges = `<span class="engine-pair">${bp ? '<span class="pair-side-k">A</span>' : ""}${engineTag(
    bp ? "viblivion" : "retail",
    activeItem.retail_run_id,
    bp ? activeItem.retail_run?.build_label || "" : ""
  )}${runAge(activeItem.retail_run)}<span class="engine-vs">vs</span>${bp ? '<span class="pair-side-k">B</span>' : ""}${engineTag(
    "viblivion",
    activeItem.viblivion_run_id,
    buildLbl
  )}${runAge(activeItem.viblivion_run)}</span>`;
  const againstSlot = `<span id="cmp-against-slot" class="cmp-against-slot"></span>`;
  let runSelectorHtml;
  if (bp) {
    runSelectorHtml = `${pairWithAges}${againstSlot}`;
  } else if (runs.length > 1) {
    const opts = runs
      .map((r, idx) => {
        const sel =
          r.retail_run_id === activeItem.retail_run_id && r.viblivion_run_id === activeItem.viblivion_run_id
            ? "selected"
            : "";
        const p = r.headline_pct !== null && r.headline_pct !== undefined ? ` · ${Number(r.headline_pct).toFixed(1)}%` : "";
        return `<option value="${r.retail_run_id}_${r.viblivion_run_id}" ${sel}>${idx === 0 ? "Latest" : `${idx + 1}/${runs.length}`} · Retail #${r.retail_run_id} vs vib #${r.viblivion_run_id} (${esc(
          r.viblivion_run?.build_label || "viblivion"
        )})${p} · ${esc(fmtRelative(r.compared_at))}</option>`;
      })
      .join("");
    runSelectorHtml = `
      ${pairWithAges}${againstSlot}
      <select id="cmp-run-select" class="select select-sm mono" title="Switch to another comparison of this scenario">${opts}</select>
      ${
        !isLatest && runs[0]
          ? `<button type="button" id="cmp-jump-latest" class="btn btn-sm btn-primary" data-base="${runs[0].retail_run_id}" data-cand="${runs[0].viblivion_run_id}">Jump to latest</button>`
          : ""
      }`;
  } else {
    runSelectorHtml = `${pairWithAges}${againstSlot}`;
  }

  return `
    <div class="cmp-top-card card">
      <div class="cmp-top-row">
        <div class="cmp-title-row">
          ${
            viewState.sidebarCollapsed
              ? `<button type="button" id="cmp-expand-sidebar" class="icon-btn" title="Show scenario list">☰</button>`
              : ""
          }
          <div class="segmented is-tight" title="Previous / next scenario ([ / ])">
            <button type="button" id="cmp-prev-sc" aria-label="Previous scenario">‹</button>
            <button type="button" id="cmp-next-sc" aria-label="Next scenario">›</button>
          </div>
          <h1 class="cmp-sc-heading mono">${esc(activeItem.scenario_name)}</h1>
          ${activeItem.subsystem ? tag(activeItem.subsystem) : ""}
          ${profileTags(cmp?.candidate_run?.summary ? { ...activeItem, viblivion_run: { ...activeItem.viblivion_run, ...cmp.candidate_run.summary } } : activeItem)}
          ${activeItem.retail_oracle_stale ? tag("Stale Retail", { tone: "warning", title: "Retail golden predates current oracle settings" }) : ""}
          ${cmpRefErrorBadge(activeItem)}
        </div>
        <div class="cmp-headline-box">
          ${pctSpan(topHeadline, { cls: "cmp-headline-num" })}
          ${badge(activeItem.undiffed ? "UNDIFFED" : topVerdict)}
        </div>
      </div>
      ${grp?.intent ? `<div class="cmp-intent-line">${esc(grp.intent)}</div>` : ""}
      <div class="cmp-pair-row">
        <div class="cmp-pair">${runSelectorHtml}</div>
        <div class="cmp-top-actions">
          ${runSettingsHtml(RS_HEADER_IDS, { builds: viewState.readyBuilds, compact: true })}
          <button type="button" id="cmp-recompute-btn" class="btn btn-sm btn-ghost" title="Re-evaluate scorecard and save diffs from stored artifacts">↻ Recompute</button>
          <button type="button" id="cmp-rerun-live" class="btn btn-sm btn-primary" title="Queue a new Retail vs viblivion run for this scenario">▶ Re-run</button>
        </div>
      </div>
      ${(() => {
        // A run whose game exited before the scenario's end (older runs have no stopped_early flag).
        const cr = cmp?.candidate_run;
        const s = cr?.summary || {};
        const early = s.stopped_early ?? (s.clean_quit === false && Number(s.shots_captured) < Number(s.shots_expected));
        if (!early) return "";
        const why = s.diagnostic || `game exited at frame ${cr.frames_run} before the scenario's end: ${s.shots_captured}/${s.shots_expected} shots`;
        return `<div class="hard-gate-banner"><strong>viblivion #${esc(String(cr.id))} stopped early:</strong> ${esc(why.replace(/\.+$/, ""))}. Shots after that frame are missing, not black.</div>`;
      })()}
      ${
        sc?.hard_gate_failed
          ? `<div class="hard-gate-banner"><strong>Hard gate failed:</strong> ${esc((sc.hard_gate_reasons || []).join(" · "))}. Verdict capped at State / system fail regardless of visual parity.</div>`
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
          ${alertCount > 0 ? `<span class="cmp-subtab-alert">${alertCount}</span>` : ""}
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
  const env = cmp?.environment_drift || {};
  const envDrift = envDriftCount(env);
  const v4ValueDiffs =
    Number(env.skill_usage_diff_count || 0) + Number(env.skill_level_diff_count || 0) + Number(env.created_form_diff_count || 0);
  const consoleErrs = consoleErrorsOf(cmp).length;
  const smSub = `${sm.shared_samples || 0} state pts · ${sm.save_checkpoints || (cmp?.save_comparisons || []).length} .ess${
    envDrift ? ` · ${envDrift} env drift` : ""
  }`;
  const sysSub = `${sr.rhi_errors || 0} RHI · ${ac.audio_errors || 0} audio · ${consoleErrs} console err`;
  const chkPct = obs.length
    ? ((obs.length - nonMatchCount) * 100) / obs.length
    : activeItem.headline_pct;
  const chkSub = `${obs.length - nonMatchCount}/${obs.length} matched`;

  return `
    <div class="cmp-subtabs" role="tablist" aria-label="Inspection tracks">
      ${mkTab("visual", "Frames", visPct, visSub)}
      ${mkTab("state", "State & saves", smPct, smSub, (sm.discrete_failures || 0) + envDrift + v4ValueDiffs)}
      ${mkTab("subsys", "Audio & RHI", combinedSysPct, sysSub, (sr.rhi_errors || 0) + (ac.audio_errors || 0) + consoleErrs)}
      ${mkTab("checks", "All checks", chkPct, chkSub, nonMatchCount)}
    </div>`;
}

function renderVisualPanelHtml(cmp) {
  const shots = cmp?.shots || [];

  const shotSelectOptions = shots
    .map((s, idx) => {
      const m = s.metrics;
      const summary = m
        ? `${Number(m.comparable_visual_match_pct ?? m.ssim * 100).toFixed(1)}% · ${m.frame_verdict || s.effective_status}`
        : s.effective_status;
      return `<option value="${idx}" ${idx === viewState.shotIndex ? "selected" : ""} title="${esc(summary)}">f${s.frame} · ${m ? `${Number(m.comparable_visual_match_pct ?? m.ssim * 100).toFixed(1)}%` : esc(s.effective_status)}</option>`;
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
          <div class="shot-card-bar tone-${toneFor(normStatus)}"></div>
        </button>`;
    })
    .join("");
  const modes = [
    [1, "Both", "Side by side"],
    [2, L.a, `${L.a} only`],
    [3, L.b, `${L.b} only`],
    [4, "Diff ×4", "Amplified difference"],
    [5, "Blink", `Alternate ${L.a} / ${L.b}`],
    [6, "Wipe", "Split wipe (drag on image)"],
    [7, "Overlay", `${L.b} blended over ${L.a}`],
  ];
  const curBoxes = shots[viewState.shotIndex]?.metrics?.diff_boxes || [];

  return `
    <section class="card compare-controls">
      <div class="frame-nav">
        <button type="button" id="shot-prev" class="icon-btn" ${shots.length <= 1 ? "disabled" : ""} title="Previous frame (←)">‹</button>
        <select id="shot-select" class="select select-sm mono" aria-label="Captured frame">
          ${shotSelectOptions || `<option>No shots</option>`}
        </select>
        <button type="button" id="shot-next" class="icon-btn" ${shots.length <= 1 ? "disabled" : ""} title="Next frame (→)">›</button>
        <span id="shot-pos" class="mono muted small">${shots.length ? `${viewState.shotIndex + 1}/${shots.length}` : "0/0"}</span>
        <div id="cmp-metrics-strip" class="compare-metrics-strip"></div>
        <button type="button" id="cmp-classify-btn" class="btn btn-sm btn-ghost" title="Add a note to this frame's check" ${
          shots[viewState.shotIndex]?.signature_id ? "" : "disabled"
        }>Comment</button>
      </div>

      ${shots.length > 1 ? `<div class="shot-rail" id="shot-rail">${railHtml}</div>` : ""}

      <div class="viewer">
        <div class="viewer-bar">
          <div class="segmented" role="tablist" aria-label="View mode">
            ${modes
              .map(
                ([id, lbl, desc]) =>
                  `<button type="button" class="cmp-mode ${viewState.mode === id ? "active" : ""}" data-mode="${id}" title="${esc(desc)} (${id})"><span class="cmp-keycap">${id}</span><span class="mode-lbl">${lbl}</span></button>`
              )
              .join("")}
          </div>

          <label class="cmp-slider-ctl ${viewState.mode === 5 ? "" : "hidden"}" id="blink-ctl" title="Blink interval">
            <input id="blink-ms" type="range" min="120" max="1200" step="40" value="${viewState.blinkMs}">
            <span id="blink-ms-val" class="mono">${viewState.blinkMs}ms</span>
          </label>
          <label class="cmp-slider-ctl ${viewState.mode === 6 ? "" : "hidden"}" id="wipe-ctl" title="Split position (or drag on the image)">
            <input id="wipe-pct" type="range" min="0" max="100" value="${viewState.wipePct}">
            <span id="wipe-pct-val" class="mono">${viewState.wipePct}%</span>
          </label>
          <label class="cmp-slider-ctl ${viewState.mode === 7 ? "" : "hidden"}" id="overlay-ctl" title="viblivion opacity">
            <input id="overlay-alpha" type="range" min="0" max="100" value="${Math.round(viewState.overlayAlpha * 100)}">
            <span id="overlay-alpha-val" class="mono">${Math.round(viewState.overlayAlpha * 100)}%</span>
          </label>

          <span class="spacer"></span>

          <div class="viewer-group" title="Step through differing regions (N / Shift+N)">
            <span class="viewer-group-k">Diff regions</span>
            <button type="button" id="cmp-prev-box" class="icon-btn" aria-label="Previous diff region" ${curBoxes.length ? "" : "disabled"}>‹</button>
            <span id="cmp-box-pos" class="mono viewer-box-pos">${curBoxes.length ? `–/${curBoxes.length}` : "0"}</span>
            <button type="button" id="cmp-next-box" class="icon-btn" aria-label="Next diff region" ${curBoxes.length ? "" : "disabled"}>›</button>
          </div>
          <label class="exempt-toggle" title="Outline audited non-comparable regions (exempt ROIs)">
            <input type="checkbox" id="cmp-show-exempt" ${viewState.showExempt ? "checked" : ""}>ROIs
          </label>
          <div class="segmented is-tight" aria-label="Zoom">
            <button type="button" id="zoom-out" title="Zoom out (−)">−</button>
            <button type="button" id="zoom-fit" title="Fit (0)"><span id="zoom-readout" class="mono">Fit</span></button>
            <button type="button" id="zoom-in" title="Zoom in (+)">+</button>
          </div>
        </div>

        <div class="compare-stage-wrap" id="cmp-stage-wrap">
          <div class="compare-stage ${viewState.mode === 1 ? "side-by-side" : "single-pane"}" id="cmp-stage">
            <div class="pane" id="pane-primary">
              <div class="pane-label">
                <span id="label-primary">RETAIL 32-BIT</span>
                <span id="res-primary"></span>
              </div>
              <div class="pane-canvas-box">
                <canvas id="canvas-primary" class="shot-canvas"></canvas>
              </div>
            </div>
            <div class="pane ${viewState.mode === 1 ? "" : "hidden"}" id="pane-secondary">
              <div class="pane-label">
                <span id="label-secondary">VIBLIVION 64-BIT</span>
                <span id="res-secondary"></span>
              </div>
              <div class="pane-canvas-box">
                <canvas id="canvas-secondary" class="shot-canvas"></canvas>
              </div>
            </div>
          </div>
        </div>

        <div class="pixel-hud" id="pixel-hud">
          <span>Hover the image to read ${L.a} vs ${L.b} RGB values</span>
          <span class="muted" style="margin-left:auto;">Hold <kbd>Space</kbd> to peek ${L.a} · Ctrl+wheel zoom</span>
        </div>
      </div>
    </section>
    <section class="card">
      <div class="card-head">
        <div class="card-head-text"><h2 class="card-title">Frame metrics</h2></div>
        <div class="card-meta mono" id="cmp-frame-metrics-label"></div>
      </div>
      <div id="cmp-frame-metrics">${renderFrameMetricsHtml(shots[viewState.shotIndex])}</div>
    </section>`;
}

function renderActiveSubPanelHtml(cmp) {
  if (viewState.subTab === "state") {
    return `
      <section class="card">
        <div class="card-head">
          <div class="card-head-text"><h2 class="card-title">Environment drift &amp; value diffs</h2>
          <div class="card-sub">Weather, game clock, skills and created forms from the .ess checkpoints</div></div>
        </div>
        ${renderEnvironmentAndValuesHtml(cmp)}
      </section>
      <section class="card">
        <div class="card-head">
          <div class="card-head-text"><h2 class="card-title">Game state over time</h2></div>
          <div class="card-meta mono">${cmp?.state_comparison?.comparable ? `aligned on ${esc(cmp.state_comparison.aligned_by)}` : ""}</div>
        </div>
        ${renderSemanticState(cmp?.state_comparison)}
      </section>
      <section class="card">
        <div class="card-head">
          <div class="card-head-text"><h2 class="card-title">Save checkpoints (.ess)</h2></div>
          <div class="card-meta mono">${(cmp?.save_comparisons || []).length} checkpoint(s)</div>
        </div>
        ${renderSaveComparisonsHtml(cmp?.save_comparisons)}
      </section>`;
  }
  if (viewState.subTab === "subsys") {
    return `
      <section class="card">
        <div class="card-head">
          <div class="card-head-text"><h2 class="card-title">Stability, Vulkan RHI, RendererInfo &amp; audio</h2></div>
        </div>
        ${renderConsoleErrorsHtml(cmp)}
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
  setPairLabels(activeItem);

  if (!activeItem) {
    viewState.cmpData = null;
    if (grp) {
      if (viewState.soloScenario !== grp.name) {
        viewState.soloScenario = grp.name;
        viewState.soloRunId = null;
        viewState.soloShot = 0;
      }
      ws.innerHTML = renderUnrunScenarioWorkspaceHtml(grp);
      bindUnrunWorkspaceEvents();
      loadRunsCard();
      loadSoloCaptures(grp);
      // The page loads only the newest 500 runs of all scenarios: a scenario last run before them
      // looks unrun. Ask for its own runs and redraw if it has any.
      if (!grp.hasRuns && !grp.checkedOwnRuns) {
        grp.checkedOwnRuns = true;
        const own = await fetchScenarioRuns(grp.name).catch(() => []);
        if (own.length && viewState.activeScenario === grp.name && !viewState.activeItem) {
          grp.allRuns = own.slice().sort((a, b) => Number(b.id) - Number(a.id));
          grp.hasRuns = true;
          renderWorkspaceForCurrentSelection();
        }
      }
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
        <div class="muted" style="font-size:12px;margin-top:4px;">${L.a} #${activeItem.retail_run_id} vs ${L.b} #${activeItem.viblivion_run_id}</div>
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
    <div id="cmp-header-host">${renderWorkspaceHeaderHtml(grp, activeItem, cmp)}</div>
    <div id="cmp-subpanel-host" style="display:flex;flex-direction:column;gap:12px;">
      ${renderActiveSubPanelHtml(cmp)}
    </div>
    ${runsCardShellHtml(grp)}`;

  wireHeaderEvents();
  fillAgainstPicker();
  loadRunsCard();
  await wireActiveSubPanelEvents();
  if (!viewState.keyHandler && document.getElementById("cmp-layout")) {
    bindGlobalCompareKeys();
  }
}

/**
 * "Compare against" picker next to the run pair: the candidate viblivion run is diffed against
 * Retail (default) or against the newest successful run of any other viblivion build of this scenario.
 */
const runFramesCache = new Map(); // run id -> Promise<frame numbers of its screenshots>
function runFrames(id) {
  const k = Number(id);
  if (!runFramesCache.has(k)) {
    runFramesCache.set(
      k,
      apiGet(`/api/runs/${k}`)
        .then((d) => (d.artifacts || []).filter((a) => a.kind === "shot_png").map((a) => Number(a.frame)))
        .catch(() => [])
    );
  }
  return runFramesCache.get(k);
}

async function fillAgainstPicker() {
  const item = viewState.activeItem;
  if (!item) return;
  let runs;
  let builds;
  try {
    [runs, builds] = await Promise.all([fetchScenarioRuns(item.scenario_name), buildsById()]);
  } catch {
    return;
  }
  const slot = document.getElementById("cmp-against-slot");
  if (!slot || viewState.activeItem !== item) return;
  const candId = Number(item.viblivion_run_id);
  const baseId = Number(item.retail_run_id);
  const cand = runs.find((r) => Number(r.id) === candId);
  const candBuild = Number(cand?.build_id ?? item.viblivion_run?.build_id);
  // Per other build: the newest successful run whose screenshots line up with this run's frames
  // (older runs often used a different capture schedule, which leaves nothing to diff visually).
  const byBuild = new Map();
  for (const r of runs) {
    if (r.engine_kind !== "viblivion" || r.status !== "ok" || Number(r.id) === candId || Number(r.build_id) === candBuild) continue;
    const list = byBuild.get(Number(r.build_id)) || [];
    list.push(r);
    byBuild.set(Number(r.build_id), list);
  }
  const candFrames = new Set(await runFrames(candId));
  const overlapOf = async (r) => (await runFrames(r.id)).filter((f) => candFrames.has(f)).length;
  const perBuild = new Map();
  await Promise.all(
    [...byBuild.entries()].map(async ([k, list]) => {
      list.sort((a, b) => Number(b.id) - Number(a.id));
      let pick = null;
      for (const r of list.slice(0, 4)) {
        const ov = await overlapOf(r);
        if (!pick || ov > pick.ov) pick = { r, ov };
        if (ov >= candFrames.size && ov > 0) break;
      }
      perBuild.set(k, pick);
    })
  );
  const base = runs.find((r) => Number(r.id) === baseId);
  if (item.is_build_pair && base) perBuild.set(Number(base.build_id), { r: base, ov: await overlapOf(base) });
  if (viewState.activeItem !== item || !document.getElementById("cmp-against-slot")) return;
  if (!perBuild.size) {
    slot.innerHTML = "";
    return;
  }
  const n = candFrames.size;
  const opts = [...perBuild.values()]
    .sort((a, b) => (b.ov > 0) - (a.ov > 0) || Number(b.r.id) - Number(a.r.id))
    .map(({ r, ov }) => {
      const sel = item.is_build_pair && Number(r.id) === baseId ? "selected" : "";
      const match = ov > 0 ? `${ov}/${n} frames` : "no shared frames";
      return `<option value="${r.id}" ${sel}>${esc(buildLabelOf(builds, r.build_id))} · #${r.id} · ${match}</option>`;
    })
    .join("");
  slot.innerHTML = `<label class="cmp-against" title="Diff this viblivion run against Retail or against another viblivion build">
      <span class="muted small">against</span>
      <select id="cmp-against" class="select select-sm mono">
        <option value="retail" ${item.is_build_pair ? "" : "selected"}>Retail</option>
        <optgroup label="Other viblivion builds (newest run with matching frames)">${opts}</optgroup>
      </select>
    </label>`;
  document.getElementById("cmp-against")?.addEventListener("change", async (e) => {
    const v = e.target.value;
    if (v === "retail") {
      const grp = viewState.scenarioGroups.find((g) => g.name === item.scenario_name);
      const hit = viewState.comparisons.find((c) => c.viblivion_run_id === candId) || grp?.latest;
      if (hit) {
        history.replaceState(null, "", cmpHref(hit.retail_run_id, hit.viblivion_run_id));
        selectScenario(hit.scenario_name, hit);
      }
      return;
    }
    const bp = await buildPairItem(Number(v), candId).catch(() => null);
    if (!bp) return;
    history.replaceState(null, "", cmpHref(bp.retail_run_id, bp.viblivion_run_id));
    selectScenario(bp.scenario_name, bp);
  });
}

function bindUnrunWorkspaceEvents() {
  document.getElementById("cmp-expand-sidebar")?.addEventListener("click", () => toggleSidebar(false));
  bindRunSettings(RS_UNRUN_IDS);
  wireLiveBanner();
  document.getElementById("cmp-run-unrun-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const scName = btn.dataset.sc;
    if (!scName) return;
    btn.disabled = true;
    const res = await launchAbTest(scName);
    if (res) {
      btn.textContent = "Queued";
      patchCompareLive("job_queued", { job_id: res.job_id, scenario: scName });
    } else {
      btn.disabled = false;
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

  bindRunSettings(RS_HEADER_IDS);
  wireLiveBanner();

  document.getElementById("cmp-rerun-live")?.addEventListener("click", async (e) => {
    const scenarioName = viewState.activeItem?.scenario_name;
    if (!scenarioName) return;
    const btn = e.currentTarget;
    btn.disabled = true;
    const res = await launchAbTest(scenarioName);
    if (res) patchCompareLive("job_queued", { job_id: res.job_id, scenario: scenarioName });
    setTimeout(() => {
      btn.disabled = false;
    }, 1500);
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
          initialStatus: btn.dataset.status || "",
          initialDelta: btn.dataset.delta || "",
          initialNote: btn.dataset.note || "",
          initialPr: btn.dataset.pr || "",
        });
      });
    });
    return;
  }

  if (viewState.subTab !== "visual") {
    if (viewState.blinkTimer) {
      clearInterval(viewState.blinkTimer);
      viewState.blinkTimer = null;
    }
    return;
  }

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
  document.getElementById("cmp-next-box")?.addEventListener("click", () => jumpNextBox(1));
  document.getElementById("cmp-prev-box")?.addEventListener("click", () => jumpNextBox(-1));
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
      initialStatus: shot.classification_status || shot.effective_status || "",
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
  const cmpQs = new URLSearchParams({ limit: "500", include_scenarios: "true" });
  if (viewState.baseId && viewState.candId) {
    cmpQs.set("include_baseline", String(viewState.baseId));
    cmpQs.set("include_candidate", String(viewState.candId));
  }
  const [payload, runsPayload] = await Promise.all([
    apiGet(`/api/comparisons?${cmpQs.toString()}`),
    apiGet("/api/runs?limit=500").catch(() => null),
  ]);
  viewState.running = payload.running || [];
  viewState.comparisons = payload.comparisons || [];
  if (runsPayload) viewState.allRuns = runsPayload.runs || [];
  scenarioRunsCache.delete(viewState.activeScenario);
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

let pendingFollow = null; // { base, cand } of a just-finished comparison for the active scenario

export function patchCompareLive(topic, payload = {}) {
  if (topic === "compare_finished" && payload.baseline_run_id && payload.candidate_run_id) {
    cmpReportCache.delete(cacheKey(payload.baseline_run_id, payload.candidate_run_id));
    // Follow automatically when the user is looking at the latest comparison of the scenario that just finished.
    const viewingLatest = !viewState.activeItem || Boolean(viewState.activeItem.is_latest_for_scenario);
    if (viewingLatest) pendingFollow = { base: Number(payload.baseline_run_id), cand: Number(payload.candidate_run_id) };
    showToast(`New comparison ready \u00b7 Retail #${payload.baseline_run_id} vs viblivion #${payload.candidate_run_id}`, "ok", {
      label: "View \u2192",
      href: `#compare?baseline=${payload.baseline_run_id}&candidate=${payload.candidate_run_id}`,
    });
  }

  if (viewState.liveRefreshTimer) return;
  viewState.liveRefreshTimer = setTimeout(async () => {
    viewState.liveRefreshTimer = null;
    if (!document.getElementById("cmp-layout")) return;
    try {
      const prevGrp = viewState.scenarioGroups.find((g) => g.name === viewState.activeScenario);
      const prevRunsCount = (prevGrp?.runs || []).length;
      const prevPairKey = viewState.activeItem
        ? cacheKey(viewState.activeItem.retail_run_id, viewState.activeItem.viblivion_run_id)
        : "";
      const wasViewingLatest =
        !viewState.activeItem ||
        (!viewState.activeItem.is_build_pair &&
          (prevGrp?.latest
            ? cacheKey(prevGrp.latest.retail_run_id, prevGrp.latest.viblivion_run_id) === prevPairKey
            : Boolean(viewState.activeItem.is_latest_for_scenario)));

      await refreshComparisonsIndexQuiet();
      if (pendingFollow) {
        const hit = viewState.comparisons.find(
          (c) => c.retail_run_id === pendingFollow.base && c.viblivion_run_id === pendingFollow.cand
        );
        pendingFollow = null;
        if (hit && hit.scenario_name === viewState.activeScenario) {
          await selectScenario(hit.scenario_name, hit);
          return;
        }
      }
      const activeGrp = viewState.scenarioGroups.find((g) => g.name === viewState.activeScenario);
      const latest = activeGrp?.latest || null;
      if (latest && !viewState.activeItem?.is_build_pair && !viewState.activeItem?.is_adhoc_pair) {
        const latestKey = cacheKey(latest.retail_run_id, latest.viblivion_run_id);
        const stillInGroup =
          !prevPairKey ||
          (activeGrp?.runs || []).some(
            (r) => cacheKey(r.retail_run_id, r.viblivion_run_id) === prevPairKey
          );
        if ((wasViewingLatest && latestKey !== prevPairKey) || !stillInGroup) {
          await selectScenario(activeGrp.name, latest);
          return;
        }
        const nowLatest = latestKey === prevPairKey;
        const headerHost = document.getElementById("cmp-header-host");
        if (
          headerHost &&
          viewState.activeItem &&
          ((activeGrp?.runs || []).length !== prevRunsCount || nowLatest !== wasViewingLatest)
        ) {
          headerHost.innerHTML = renderWorkspaceHeaderHtml(activeGrp, viewState.activeItem, viewState.cmpData);
          wireHeaderEvents();
          fillAgainstPicker();
        }
      }
      if (!viewState.activeItem && (topic === "run_finished" || topic === "job_finished")) {
        // Unpaired scenario: a finished run changes what the workspace shows (runs list, wording).
        await renderWorkspaceForCurrentSelection();
        return;
      }
      const bannerEl = document.getElementById("cmp-live-banner");
      if (bannerEl) {
        bannerEl.innerHTML = renderLiveBannerHtml(viewState.running);
        wireLiveBanner();
      }
      if (topic === "run_finished" || topic === "job_finished") loadRunsCard({ force: true });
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

  const cmpQs = new URLSearchParams({ limit: "500", include_scenarios: "true" });
  if (qBase && qCand) {
    cmpQs.set("include_baseline", String(qBase));
    cmpQs.set("include_candidate", String(qCand));
  }

  // Fire initial pair report fetch in parallel if baseline & candidate are already in URL!
  const parallelReportPromise =
    qBase && qCand ? fetchComparisonReport(qBase, qCand).catch(() => null) : null;

  const [payload, runsPayload, buildsMap] = await Promise.all([
    apiGet(`/api/comparisons?${cmpQs.toString()}`),
    apiGet("/api/runs?limit=500").catch(() => ({ runs: [] })),
    buildsById().catch(() => new Map()),
  ]);
  if (parallelReportPromise) await parallelReportPromise;

  viewState.readyBuilds = [...buildsMap.values()]
    .filter((b) => b.engine_kind === "viblivion" && b.status === "ready")
    .sort((a, b) => Number(b.id) - Number(a.id));
  reconcileRunBuild(viewState.readyBuilds);

  viewState.allRuns = runsPayload.runs || [];
  viewState.running = payload.running || [];
  viewState.comparisons = payload.comparisons || [];
  viewState.scenarios = payload.scenarios || [];
  viewState.scenarioGroups = buildScenarioGroups(
    viewState.scenarios,
    viewState.comparisons,
    viewState.running
  );

  let sel = resolveInitialSelection(viewState.comparisons, viewState.scenarioGroups, params);
  if (qBase && qCand && !(sel.item && sel.item.retail_run_id === qBase && sel.item.viblivion_run_id === qCand)) {
    const bp = await buildPairItem(qBase, qCand).catch(() => null);
    if (bp) sel = { scenario: bp.scenario_name, item: bp, fellBack: false };
  }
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
  if (viewState.keyHandler) {
    window.removeEventListener("keydown", viewState.keyHandler);
    viewState.keyHandler = null;
  }
  if (viewState.keyUpHandler) {
    window.removeEventListener("keyup", viewState.keyUpHandler);
    viewState.keyUpHandler = null;
  }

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
      jumpNextBox(ev.shiftKey ? -1 : 1);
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
  if (posEl) posEl.textContent = shots.length ? `${viewState.shotIndex + 1}/${shots.length}` : "0/0";
  const prevBtn = document.getElementById("shot-prev");
  const nextBtn = document.getElementById("shot-next");
  if (prevBtn) prevBtn.disabled = viewState.shotIndex <= 0;
  if (nextBtn) nextBtn.disabled = viewState.shotIndex >= shots.length - 1;

  updateBoxNav();

  const strip = document.getElementById("cmp-metrics-strip");
  if (strip) {
    if (!shot) {
      strip.innerHTML = "";
    } else if (!shot.metrics) {
      const side = !shot.cand_sha256 ? "cand" : !shot.ref_sha256 ? "ref" : "";
      const why = !side ? `f${shot.frame} (single side)` : missingShotInfo(side).short;
      strip.innerHTML = `${side ? badge("fail", "missing shot") : badge(shot.effective_status)} <span class="metric-pill" title="${esc(
        side ? missingShotText(side) : ""
      )}"><span class="metric-pill-k">f${shot.frame}</span>${esc(why)}</span>`;
    } else {
      const m = shot.metrics;
      const verdict = m.frame_verdict || shot.effective_status;
      const compPct = m.comparable_visual_match_pct ?? m.ssim * 100;
      const shiftHtml =
        m.shift_compensated_match_pct !== null && m.shift_compensated_match_pct !== undefined
          ? `<span class="metric-pill" title="Best match after camera/timing offset dx=${m.shift_best_dx} dy=${m.shift_best_dy}"><span class="metric-pill-k">Shift (${m.shift_best_dx >= 0 ? "+" : ""}${m.shift_best_dx}px)</span>${Number(m.shift_compensated_match_pct).toFixed(1)}%</span>`
          : "";
      const photoHtml =
        m.photometric_compensated_match_pct !== null && m.photometric_compensated_match_pct !== undefined
          ? `<span class="metric-pill" title="Match after fitting luma gain ${fmtNum(m.photometric_gain, 3)} / offset ${fmtSigned(
              m.photometric_offset,
              1
            )}"><span class="metric-pill-k">Photometric</span>${Number(m.photometric_compensated_match_pct).toFixed(1)}%</span>`
          : "";
      const hudMaxHtml =
        m.hud_max_abs_diff !== null && m.hud_max_abs_diff !== undefined
          ? `<span class="metric-pill"><span class="metric-pill-k">HUD max Δ</span>${m.hud_max_abs_diff}</span>`
          : "";
      strip.innerHTML = `
        ${badge(verdict)}
        <span class="metric-pill"><span class="metric-pill-k">Match</span><strong style="color:${pctColorVar(compPct)};">${Number(compPct).toFixed(1)}%</strong></span>
        <span class="metric-pill"><span class="metric-pill-k">Scene</span>${Number(m.scene_match_pct ?? 0).toFixed(1)}%</span>
        <span class="metric-pill"><span class="metric-pill-k">HUD</span><span style="color:${pctColorVar(m.hud_match_pct)};">${Number(m.hud_match_pct ?? 100).toFixed(1)}%</span></span>
        ${hudMaxHtml}
        ${shiftHtml}
        ${photoHtml}
        ${shot.effective_status && shot.effective_status !== "MATCH" ? badge(shot.effective_status) : ""}
      `;
    }
  }

  const fm = document.getElementById("cmp-frame-metrics");
  if (fm) fm.innerHTML = renderFrameMetricsHtml(shot);
  const fmLbl = document.getElementById("cmp-frame-metrics-label");
  if (fmLbl) fmLbl.textContent = shot ? `f${shot.frame} · ${viewState.shotIndex + 1}/${shots.length}` : "";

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
      if (!document.getElementById("cmp-layout")) {
        clearListeners();
        return;
      }
      if (!document.getElementById("cmp-stage")) {
        clearInterval(viewState.blinkTimer);
        viewState.blinkTimer = null;
        return;
      }
      viewState.blinkOnA = !viewState.blinkOnA;
      drawActiveShot();
    }, viewState.blinkMs);
  }
}

function jumpNextBox(step = 1) {
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  const boxes = shot?.metrics?.diff_boxes || [];
  if (!boxes.length) {
    showToast("No differing regions in this frame.", "info");
    return;
  }
  const cur = viewState.boxIndex < 0 ? (step > 0 ? -1 : 0) : viewState.boxIndex;
  viewState.boxIndex = (cur + step + boxes.length) % boxes.length;
  updateBoxNav();
  drawActiveShot();
}

function updateBoxNav() {
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  const n = shot?.metrics?.diff_boxes?.length || 0;
  const pos = document.getElementById("cmp-box-pos");
  if (pos) pos.textContent = n ? `${viewState.boxIndex >= 0 ? viewState.boxIndex + 1 : "–"}/${n}` : "0";
  for (const id of ["cmp-prev-box", "cmp-next-box"]) {
    const b = document.getElementById(id);
    if (b) b.disabled = n === 0;
  }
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

  // Short labels; the CSS keeps them on one line so side-by-side canvases stay vertically aligned.
  const retailHeader = L.buildPair
    ? `A · VIBLIVION #${baseId} · ${viewState.activeItem?.retail_run?.build_label || ""}`
    : `RETAIL 32-BIT #${baseId}`;
  const vibHeader = `${L.buildPair ? "B · " : ""}VIBLIVION${L.buildPair ? "" : " 64-BIT"} #${candId} · ${buildLbl}`;
  const modeNames = {
    1: retailHeader,
    2: retailHeader,
    3: vibHeader,
    4: `DIFF ×4 · ${L.a} #${baseId} vs ${L.b} #${candId}`,
    5: viewState.blinkOnA ? `BLINK · ${L.a.toUpperCase()} #${baseId}` : `BLINK · ${L.b.toUpperCase()} #${candId}`,
    6: `SPLIT ${viewState.wipePct}% · ${L.a} | ${L.b}`,
    7: `OVERLAY ${Math.round(viewState.overlayAlpha * 100)}% · ${L.b} over ${L.a}`,
  };
  if (lbl1) {
    lbl1.textContent =
      viewState.spacePeekRetail && viewState.mode !== 1
        ? `PEEK · ${retailHeader}`
        : modeNames[viewState.mode] || "VIEW";
    lbl1.title = lbl1.textContent;
  }
  if (lbl2) {
    lbl2.textContent = vibHeader;
    lbl2.title = vibHeader;
  }
  const resText = `${w}\u00d7${h}`;
  if (res1) res1.textContent = resText;
  if (res2) res2.textContent = resText;

  const zReadout = document.getElementById("zoom-readout");
  if (zReadout) {
    const pct = Math.round(viewState.zoom * 100);
    zReadout.textContent = viewState.zoom <= 1.01 ? "Fit" : `${pct}%`;
  }
}

// Why one side of a shot has no image: the run ended before that frame (e.g. the game quit early), or it
// simply has no capture there. Shown in place of a blank pane, which looked like a black frame.
/**
 * Why one side has no shot at the current frame: { long, short }.
 * "Stopped" only when the run really ended early (H-46); a run that took all its shots just
 * has a different capture schedule (e.g. an edited scenario script).
 */
function missingShotInfo(side) {
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  if (!shot) return { long: "", short: "" };
  const run = side === "ref" ? viewState.cmpData?.baseline_run : viewState.cmpData?.candidate_run;
  const who = side === "ref" ? L.a : L.b;
  const s = run?.summary || {};
  const ended = Number(run?.frames_run || 0);
  const got = Number(s.shots_captured ?? NaN);
  const want = Number(s.shots_expected ?? NaN);
  const stoppedEarly = s.stopped_early ?? (s.clean_quit === false && got < want);
  if (stoppedEarly && ended > 0 && ended < Number(shot.frame)) {
    return {
      long: `No ${who} shot at f${shot.frame}: the run stopped at frame ${ended}, before the scenario's end`,
      short: `no ${who} shot · run stopped at f${ended}`,
    };
  }
  if (want > 0 && got >= want) {
    return {
      long: `No ${who} shot at f${shot.frame}: that run took all ${got} of its shots, at other frames (different capture schedule)`,
      short: `no ${who} shot · not in its schedule`,
    };
  }
  return { long: `No ${who} shot captured at f${shot.frame}`, short: `no ${who} shot` };
}

function missingShotText(side) {
  return missingShotInfo(side).long;
}

function drawMissingPane(ctx, w, h, text) {
  ctx.fillStyle = "#050912";
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = "#f59e0b";
  ctx.setLineDash([6, 4]);
  ctx.lineWidth = 2;
  ctx.strokeRect(6, 6, w - 12, h - 12);
  ctx.setLineDash([]);
  ctx.fillStyle = "#fbbf24";
  ctx.font = `${Math.max(13, Math.round(w / 40))}px sans-serif`;
  ctx.textAlign = "center";
  const words = text.split(" ");
  const lines = [];
  let cur = "";
  for (const wd of words) {
    const next = cur ? `${cur} ${wd}` : wd;
    if (ctx.measureText(next).width > w - 60 && cur) {
      lines.push(cur);
      cur = wd;
    } else cur = next;
  }
  if (cur) lines.push(cur);
  const lh = Math.max(18, Math.round(w / 28));
  lines.forEach((ln, i) => ctx.fillText(ln, w / 2, h / 2 + (i - (lines.length - 1) / 2) * lh));
  ctx.textAlign = "start";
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
    if (!cand) drawMissingPane(ctx2, w, h, missingShotText("cand"));
    if (!ref) {
      ctx1.restore();
      ctx1.save();
      drawMissingPane(ctx1, w, h, missingShotText("ref"));
    }
  } else if (viewState.spacePeekRetail && ref) {
    ctx1.drawImage(ref, 0, 0);
  } else {
    if (viewState.mode === 2 && ref) ctx1.drawImage(ref, 0, 0);
    else if (viewState.mode === 3 && cand) ctx1.drawImage(cand, 0, 0);
    else if (viewState.mode === 3 && !cand) drawMissingPane(ctx1, w, h, missingShotText("cand"));
    else if (viewState.mode === 2 && !ref) drawMissingPane(ctx1, w, h, missingShotText("ref"));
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
        ? `<span class="rgb-swatch" style="background:rgb(${rgbA.join(",")});"></span>${L.a}=(${rgbA.join(",")})`
        : `${L.a}=\u2014`;
      const swatchB = rgbB
        ? `<span class="rgb-swatch" style="background:rgb(${rgbB.join(",")});"></span>${L.b}=(${rgbB.join(",")})`
        : `${L.b}=\u2014`;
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
        <span class="muted" style="margin-left:auto;">Hold Space to peek ${L.a} \u00b7 Ctrl+Wheel zoom</span>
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

function openClassifyModal({ signatureId, label, initialStatus = "", initialDelta = "", initialNote = "", initialPr = "" }) {
  openCommentModal({
    signatureId,
    label,
    status: initialStatus,
    maxDelta: initialDelta,
    note: initialNote,
    prUrl: initialPr,
    onSaved: async () => {
      await refreshComparisonsIndexQuiet();
      await renderWorkspaceForCurrentSelection({ forceFetch: true });
    },
  });
}
