/** Board: every scenario's latest Retail-vs-viblivion diff at a glance, plus live queue progress. */
import {
  apiGet,
  badge,
  cmpHref,
  cmpRefErrorBadge,
  deltaSpan,
  emptyState,
  esc,
  fmtDuration,
  fmtRelative,
  fmtTime,
  jobKindLabel,
  jobSummary,
  liveRunCardHtml,
  pageHeader,
  patchLiveRunCard,
  pctColorVar,
  statTile,
  statusDotClass,
  thumbUrl,
  trackNumbers,
  verdictOf,
} from "../api.js";

const boardState = {
  q: "",
  subsystem: "",
  filter: "all", // all | below | changed | live
  sort: "recent", // recent | worst | change | name
};

export function patchOverviewProgress(p) {
  return patchLiveRunCard("ov", p);
}

const runThumbCache = new Map(); // run id -> last shot sha ("" when none)

function buildRows(comparisons, running, allRuns = []) {
  const runsBySc = new Map();
  for (const r of allRuns) {
    const list = runsBySc.get(r.scenario_name) || [];
    list.push(r);
    runsBySc.set(r.scenario_name, list);
  }
  const pendingFor = (name, list) => {
    const ids = new Set(list.flatMap((c) => [Number(c.retail_run_id), Number(c.viblivion_run_id)]));
    const newest = ids.size ? Math.max(...ids) : 0;
    return (runsBySc.get(name) || []).filter(
      (r) => !ids.has(Number(r.id)) && Number(r.id) > newest && r.status === "ok" && r.golden_current !== false
    );
  };
  // Tile image: the last screenshot of the scenario's newest finished viblivion run.
  const lastVibOf = (name) =>
    (runsBySc.get(name) || [])
      .filter((r) => r.engine_kind === "viblivion" && r.status === "ok")
      .reduce((a, r) => (!a || Number(r.id) > Number(a.id) ? r : a), null);
  const bySc = new Map();
  for (const c of comparisons) {
    const list = bySc.get(c.scenario_name) || [];
    list.push(c);
    bySc.set(c.scenario_name, list);
  }
  const liveBySc = new Map();
  for (const r of running) if (!liveBySc.has(r.scenario_name)) liveBySc.set(r.scenario_name, r);

  const rows = [];
  for (const [name, list] of bySc.entries()) {
    list.sort((a, b) => Number(a.age_rank || 0) - Number(b.age_rank || 0));
    const latest = list.find((c) => c.is_latest_for_scenario) || list[0];
    const prev = list.find((c) => c !== latest && c.headline_pct !== null && c.headline_pct !== undefined) || null;
    const change =
      prev && latest.headline_pct !== null && latest.headline_pct !== undefined
        ? Number(latest.headline_pct) - Number(prev.headline_pct)
        : null;
    const lastRun = (runsBySc.get(name) || []).reduce((a, r) => (!a || Number(r.id) > Number(a.id) ? r : a), null);
    rows.push({ name, latest, prev, change, live: liveBySc.get(name) || null, runs: list.length, pending: pendingFor(name, list), lastRun, lastVib: lastVibOf(name) });
  }
  // Scenarios with runs but no Retail+viblivion comparison (Retail-only captures, failed viblivion runs).
  for (const [name, list] of runsBySc.entries()) {
    if (bySc.has(name)) continue;
    const sorted = list.slice().sort((a, b) => Number(b.id) - Number(a.id));
    rows.push({ name, latest: null, prev: null, change: null, live: liveBySc.get(name) || null, runs: 0, runOnly: sorted[0], pending: sorted, lastRun: sorted[0], lastVib: lastVibOf(name) });
  }
  // Running scenarios that were never compared still deserve a tile.
  for (const [name, live] of liveBySc.entries()) {
    if (!bySc.has(name) && !runsBySc.has(name)) rows.push({ name, latest: null, prev: null, change: null, live, runs: 0, pending: [] });
  }
  return rows;
}

function filteredRows(rows) {
  const q = boardState.q.trim().toLowerCase();
  const out = rows.filter((r) => {
    const c = r.latest;
    if (boardState.subsystem && (c?.subsystem || r.live?.subsystem) !== boardState.subsystem) return false;
    if (boardState.filter === "below" && !(c && c.headline_pct !== null && Number(c.headline_pct) < 95)) return false;
    if (boardState.filter === "changed" && !(r.change !== null && Math.abs(r.change) >= 0.05)) return false;
    if (boardState.filter === "live" && !r.live) return false;
    if (boardState.filter === "uncompared" && !(r.pending || []).length) return false;
    if (q) {
      const hay = `${r.name} ${c?.subsystem || ""} ${c?.scenario_intent || ""} ${c?.viblivion_run?.build_label || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
  const pct = (r) => (r.latest?.headline_pct ?? 999);
  out.sort((a, b) => {
    if (Boolean(a.live) !== Boolean(b.live)) return a.live ? -1 : 1;
    if (boardState.sort === "name") return a.name.localeCompare(b.name);
    if (boardState.sort === "recent") {
      const last = (r) => Math.max(Number(r.latest?.viblivion_run_id || 0), Number(r.runOnly?.id || 0), ...(r.pending || []).map((x) => Number(x.id)));
      return last(b) - last(a) || a.name.localeCompare(b.name);
    }
    if (boardState.sort === "change") {
      return Math.abs(b.change ?? 0) - Math.abs(a.change ?? 0) || a.name.localeCompare(b.name);
    }
    return Number(pct(a)) - Number(pct(b)) || a.name.localeCompare(b.name);
  });
  return out;
}

function tileHtml(r) {
  const c = r.latest;
  const live = r.live;
  const ro = r.runOnly;
  const pend = r.pending || [];
  // Image: a running viblivion run's live frame, else the last screenshot of the newest finished viblivion run.
  const fresh = pend.length ? pend.reduce((a, x) => (Number(x.id) > Number(a.id) ? x : a)) : null;
  const vib = r.lastVib;
  const liveVibShot = live && live.active_engine === "viblivion" ? live.latest_shot_sha : "";
  const matchedCmpThumb = vib && c && Number(vib.id) === Number(c.viblivion_run_id) ? c.thumb_sha || "" : "";
  const vibThumb = matchedCmpThumb || (vib ? runThumbCache.get(Number(vib.id)) : "");
  const thumb = liveVibShot || vibThumb || (!vib ? c?.thumb_sha : "") || "";
  const waitFresh = !liveVibShot && vib && !matchedCmpThumb && !runThumbCache.has(Number(vib.id));
  const showVibChip = Boolean(!liveVibShot && vib);
  const href = c ? cmpHref(c.retail_run_id, c.viblivion_run_id) : `#compare?scenario=${encodeURIComponent(r.name)}`;
  const pctVal = c?.headline_pct;
  const pctHtml =
    pctVal !== null && pctVal !== undefined
      ? `<span class="diff-tile-pct mono" style="color:${pctColorVar(pctVal)};" title="Parity of Retail #${c.retail_run_id} vs viblivion #${c.viblivion_run_id}, compared ${esc(fmtRelative(c.compared_at))}">${fresh || live ? `<span class="diff-tile-pct-k">R#${c.retail_run_id} · V#${c.viblivion_run_id}</span>` : ""}${Number(pctVal).toFixed(1)}%</span>`
      : "";
  const liveChip = live
    ? `<span class="live-chip ${live.status === "queued" ? "is-queued" : ""}"><span class="pulse-dot"></span>${
        live.status === "queued" ? "QUEUED" : "RUNNING"
      }</span>`
    : "";
  const verdict = c ? verdictOf(c) : "";
  return `
    <a class="diff-tile ${live ? "is-live" : ""}" href="${href}" title="${esc(c?.scenario_intent || r.name)}">
      <div class="diff-tile-media">
        ${
          waitFresh
            ? `<div class="diff-tile-noimg mono" data-run-thumb="${vib.id}">viblivion #${vib.id}</div>`
            : thumb
            ? `<img src="${esc(thumbUrl(thumb))}" alt="" loading="lazy" decoding="async">`
            : ro
              ? `<div class="diff-tile-noimg mono" data-run-thumb="${ro.id}">${esc(ro.engine_kind)} #${ro.id}</div>`
              : `<div class="diff-tile-noimg mono">no frames</div>`
        }
        ${pctHtml}
        ${liveChip}
        ${showVibChip ? `<span class="fresh-chip is-vib" title="Last screenshot of viblivion run #${vib.id}">vib #${vib.id} · ${esc(fmtRelative(vib.finished_at || vib.started_at))}</span>` : ""}
      </div>
      <div class="diff-tile-body">
        <div class="diff-tile-title">
          <span class="status-dot ${statusDotClass(c)}"></span>
          <strong class="mono">${esc(r.name)}</strong>
          ${r.change !== null ? deltaSpan(c.headline_pct, r.prev.headline_pct) : ""}
          ${c ? cmpRefErrorBadge(c) : ""}
        </div>
        ${
          c
            ? trackNumbers(c, { compact: true })
            : ro
              ? `<div class="small tile-runonly">${badge(ro.status === "ok" ? "done" : ro.status, ro.status)} <span class="mono">${esc(
                  ro.engine_kind === "retail" ? "Retail" : "viblivion"
                )} #${ro.id}</span> <span class="muted">· ${esc(
                  (() => {
                    const has = (k) => (r.pending || []).some((x) => x.engine_kind === k && x.status === "ok");
                    return has("retail") && !has("viblivion") ? "viblivion not run yet" : !has("retail") ? "Retail not captured yet" : "not compared yet";
                  })()
                )}</span></div>`
              : `<div class="muted small">Running for the first time</div>`
        }
        <div class="diff-tile-meta">
          ${c?.subsystem || live?.subsystem ? `<span>${esc(c?.subsystem || live?.subsystem)}</span>` : ""}
          ${verdict ? `<span>${esc(verdict === "UNDIFFED" ? "pending diff" : verdict.replaceAll("_", " ").toLowerCase())}</span>` : ""}
          ${
            r.lastRun && (!showVibChip || Number(r.lastRun.id) !== Number(vib?.id))
              ? `<span class="${pend.length ? "tile-fresh" : ""}" title="Latest run: ${esc(r.lastRun.engine_kind)} #${r.lastRun.id} (${esc(r.lastRun.status)}) ${esc(fmtTime(r.lastRun.started_at))}">${esc(
                  r.lastRun.engine_kind === "retail" ? "Retail" : "vib"
                )} #${r.lastRun.id} ${esc(fmtRelative(r.lastRun.finished_at || r.lastRun.started_at))}${
                  c && Number(r.lastRun.id) !== Number(c.retail_run_id) && Number(r.lastRun.id) !== Number(c.viblivion_run_id)
                    ? r.lastRun.status === "running"
                      ? " · running"
                      : r.lastRun.golden_current === false
                        ? " · not a baseline"
                        : " · not compared"
                    : ""
                }</span>`
              : ""
          }
          ${c ? `<span title="Numbers above: Retail #${c.retail_run_id} vs viblivion #${c.viblivion_run_id}, compared ${esc(fmtTime(c.compared_at))}">numbers: R#${c.retail_run_id} vs V#${c.viblivion_run_id} · ${esc(fmtRelative(c.compared_at))}</span>` : ""}
        </div>
      </div>
    </a>`;
}

function queueSection(activeRuns, running, jobs) {
  const queued = jobs
    .filter((j) => j.status === "queued")
    .sort((a, b) => Number(b.priority) - Number(a.priority) || Number(a.id) - Number(b.id));
  const runningJobs = jobs.filter((j) => j.status === "running");

  if (!activeRuns.length && !runningJobs.length && !queued.length) return "";

  const phaseLine = runningJobs.length
    ? runningJobs
        .map((j) => {
          const item = running.find((r) => r.job_id === j.id);
          return `<div class="queue-now">
            <span class="pulse-dot"></span>
            <strong>${esc(jobKindLabel(j.kind))}</strong>
            <span class="mono">#${j.id}</span>
            <span class="mono">${esc(j.payload?.scenario || jobSummary(j))}</span>
            ${item?.phase ? badge("running", item.phase) : ""}
            ${item?.active_run_id ? `<span class="muted mono">run #${item.active_run_id}</span>` : ""}
            <span class="muted">running ${esc(fmtDuration(j.started_at))}</span>
          </div>`;
        })
        .join("")
    : "";

  const cards = activeRuns.length
    ? `<div class="live-grid">${activeRuns.map((r) => liveRunCardHtml(r, "ov")).join("")}</div>`
    : "";

  const nextUp = queued.length
    ? `<div class="queue-col">
         <div class="queue-col-head">Next up <span class="muted">(${queued.length} queued)</span></div>
         <ol class="queue-list">
           ${queued
             .slice(0, 6)
             .map(
               (j) =>
                 `<li><span class="mono muted">#${j.id}</span> <span>${esc(jobKindLabel(j.kind))}</span> <span class="mono">${esc(
                   jobSummary(j)
                 )}</span></li>`
             )
             .join("")}
           ${queued.length > 6 ? `<li class="muted">+${queued.length - 6} more</li>` : ""}
         </ol>
       </div>`
    : "";

  return `
    <section class="card queue-strip">
      <div class="card-head">
        <div class="card-head-text"><h2 class="card-title">Active Queue</h2></div>
        <div class="card-meta mono">${Math.max(runningJobs.length, activeRuns.length)} running · ${queued.length} queued</div>
        <div class="card-actions"><a class="btn btn-sm btn-ghost" href="#live">Open queue →</a></div>
      </div>
      ${phaseLine}
      ${cards}
      ${nextUp}
    </section>`;
}

/** Tiles for run-only scenarios have no comparison thumbnail; fetch the run's first screenshot. */
async function fillRunThumbs() {
  const slots = [...document.querySelectorAll("[data-run-thumb]")];
  await Promise.all(
    slots.map(async (el) => {
      const id = Number(el.dataset.runThumb);
      try {
        if (!runThumbCache.has(id)) {
          const det = await apiGet(`/api/runs/${id}`);
          const shot = (det.artifacts || []).filter((a) => a.kind === "shot_png").sort((a, b) => Number(a.frame) - Number(b.frame)).pop();
          runThumbCache.set(id, shot ? shot.sha256 : "");
        }
        const sha = runThumbCache.get(id);
        if (sha && el.isConnected) el.outerHTML = `<img src="${esc(thumbUrl(sha))}" alt="" loading="lazy" decoding="async">`;
      } catch {
        // leave the placeholder
      }
    })
  );
}

export async function renderOverview(root) {
  const [cmpPayload, active, runsPayload] = await Promise.all([
    apiGet("/api/comparisons?limit=500"),
    apiGet("/api/active"),
    apiGet("/api/runs?limit=500").catch(() => ({ runs: [] })),
  ]);
  const comparisons = cmpPayload.comparisons || [];
  const running = cmpPayload.running || [];
  const activeRuns = active.active_runs || [];
  const jobs = active.jobs || [];

  const rows = buildRows(comparisons, running, runsPayload.runs || []);
  const compared = rows.filter((r) => r.latest);
  const pcts = compared.map((r) => r.latest.headline_pct).filter((v) => v !== null && v !== undefined).map(Number);
  const mean = pcts.length ? pcts.reduce((a, b) => a + b, 0) / pcts.length : null;
  const below = compared.filter((r) => r.latest.headline_pct !== null && Number(r.latest.headline_pct) < 95).length;
  const up = rows.filter((r) => r.change !== null && r.change >= 0.05).length;
  const down = rows.filter((r) => r.change !== null && r.change <= -0.05).length;
  const lastCmp = compared.map((r) => r.latest.compared_at).sort().pop();
  const newRunCount = rows.reduce((n, r) => n + (r.pending || []).length, 0);
  const newRunScenarios = rows.filter((r) => (r.pending || []).length).length;
  const lastRunAt = (runsPayload.runs || []).map((r) => r.finished_at || r.started_at).filter(Boolean).sort().pop();
  const subsystems = [...new Set(rows.map((r) => r.latest?.subsystem || r.live?.subsystem).filter(Boolean))].sort();

  root.innerHTML = `
    ${pageHeader({
      title: "Board",
      subtitle: "Latest Retail 32-bit vs viblivion 64-bit diff for every scenario, plus scenarios with runs not compared yet. Click a tile to inspect frames, values and every run.",
    })}

    ${queueSection(activeRuns, running, jobs)}

    <section class="stat-row">
      ${statTile("Mean parity", mean === null ? "—" : `${mean.toFixed(1)}%`, `across ${compared.length} scenarios`, {
        color: pctColorVar(mean),
      })}
      ${statTile("Below 95%", String(below), `${compared.length - below} at or above 95%`, {
        color: below ? "var(--amber)" : "var(--emerald)",
      })}
      ${statTile(
        "Change vs previous run",
        `<span class="delta is-up">▲${up}</span> <span class="delta is-down">▼${down}</span>`,
        "scenarios whose parity moved"
      )}
      ${statTile(
        "New runs not compared",
        String(newRunCount),
        `in ${newRunScenarios} scenario${newRunScenarios === 1 ? "" : "s"}${lastRunAt ? ` · last run ${esc(fmtRelative(lastRunAt))}` : ""} · last comparison ${lastCmp ? esc(fmtRelative(lastCmp)) : "—"}`,
        { color: newRunCount ? "var(--amber)" : "" }
      )}
    </section>

    <section class="board-toolbar">
      <input id="bd-search" class="input" type="search" placeholder="Filter scenarios, subsystems, builds…" value="${esc(
        boardState.q
      )}" autocomplete="off">
      <div class="segmented" id="bd-filter">
        ${[
          ["all", `All ${rows.length}`],
          ["below", `Below 95% ${below}`],
          ["changed", `Changed ${up + down}`],
          ["live", `Live ${rows.filter((r) => r.live).length}`],
          ["uncompared", `Not compared ${rows.filter((r) => (r.pending || []).length).length}`],
        ]
          .map(([k, l]) => `<button type="button" data-f="${k}" class="${boardState.filter === k ? "active" : ""}">${esc(l)}</button>`)
          .join("")}
      </div>
      <select id="bd-sub" class="select">
        <option value="">All subsystems</option>
        ${subsystems.map((s) => `<option value="${esc(s)}" ${boardState.subsystem === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
      </select>
      <select id="bd-sort" class="select">
        <option value="worst" ${boardState.sort === "worst" ? "selected" : ""}>Sort: lowest parity</option>
        <option value="change" ${boardState.sort === "change" ? "selected" : ""}>Sort: biggest change</option>
        <option value="recent" ${boardState.sort === "recent" ? "selected" : ""}>Sort: most recent</option>
        <option value="name" ${boardState.sort === "name" ? "selected" : ""}>Sort: name</option>
      </select>
      <span id="bd-count" class="muted small"></span>
    </section>

    <section id="bd-grid" class="diff-grid"></section>
  `;

  const drawGrid = () => {
    const list = filteredRows(rows);
    const grid = document.getElementById("bd-grid");
    const count = document.getElementById("bd-count");
    if (count) count.textContent = `${list.length} shown`;
    if (!grid) return;
    setTimeout(fillRunThumbs, 0);
    grid.innerHTML = list.length
      ? list.map(tileHtml).join("")
      : rows.length
        ? emptyState("No scenarios match these filters.")
        : emptyState(
            "No comparisons yet",
            `Get started in three steps:
             <div class="onboard-steps">
               <div class="onboard-step"><strong>1. Verify environment</strong><span class="muted">Confirm Oblivion Data, Retail exe, and stand-in DLLs are ready.</span></div>
               <div class="onboard-step"><strong>2. Add a viblivion build</strong><span class="muted">Fetch the latest GitHub release or register a local <code>Oblivion64.exe</code>.</span></div>
               <div class="onboard-step"><strong>3. Launch an A/B test</strong><span class="muted">Pick any scenario to capture Retail + viblivion and diff frames, state &amp; saves.</span></div>
             </div>`,
            `<a class="btn" href="#doctor">1. System Checks</a><a class="btn" href="#builds">2. Builds</a><a class="btn btn-primary" href="#scenarios">3. Go to Scenarios</a>`
          );
  };
  drawGrid();

  document.getElementById("bd-search")?.addEventListener("input", (e) => {
    boardState.q = e.target.value;
    drawGrid();
  });
  document.getElementById("bd-sub")?.addEventListener("change", (e) => {
    boardState.subsystem = e.target.value;
    drawGrid();
  });
  document.getElementById("bd-sort")?.addEventListener("change", (e) => {
    boardState.sort = e.target.value;
    drawGrid();
  });
  document.querySelectorAll("#bd-filter [data-f]").forEach((b) =>
    b.addEventListener("click", () => {
      boardState.filter = b.dataset.f;
      document.querySelectorAll("#bd-filter [data-f]").forEach((x) => x.classList.toggle("active", x === b));
      drawGrid();
    })
  );
}
