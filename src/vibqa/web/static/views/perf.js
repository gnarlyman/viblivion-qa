/** Perf: real frames per second of every finished run, by concurrency, for spotting slowdowns (H-42). */
import { apiGet, cardHead, emptyState, engineTag, esc, fmtRelative, fpsText, pageHeader, tag } from "../api.js";

const perfState = { engine: "", scenario: "", bucket: "" };

const BUCKET_TITLE = {
  solo: "only this game running",
  "2-4": "2-4 games running at once (time-weighted mean)",
  "5-8": "5-8 games running at once",
  "9+": "9 or more games running at once",
};

function median(xs) {
  const s = [...xs].sort((a, b) => a - b);
  if (!s.length) return null;
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

function runLinks(ids) {
  const shown = ids.slice(-3).map((id) => `<span class="mono" title="Run #${id}">#${id}</span>`).join(" ");
  return ids.length > 3 ? `<span class="muted" title="${ids.map((i) => `#${i}`).join(" ")}">+${ids.length - 3}</span> ${shown}` : shown;
}

function regressionsHtml(regs, dropPct) {
  if (!regs.length) {
    return `<div class="muted small">No suspected slowdowns of ${dropPct}% or more. A flag needs at least two runs on the slower side.</div>`;
  }
  const rows = regs
    .map(
      (g) => `
      <tr>
        <td class="mono"><a href="#perf?scenario=${encodeURIComponent(g.scenario)}" data-perf-sc="${esc(g.scenario)}">${esc(g.scenario)}</a></td>
        <td>${engineTag(g.engine)}</td>
        <td><span title="${esc(BUCKET_TITLE[g.bucket] || "")}">${esc(g.bucket)}</span></td>
        <td class="mono">${g.kind === "build" ? `${esc(g.baseline_build_label)} → ${esc(g.build_label)}` : "recent runs"}</td>
        <td class="mono num">${esc(fpsText(g.baseline_fps))}</td>
        <td class="mono num val-bad">${esc(fpsText(g.fps))}</td>
        <td class="mono num val-bad">${g.delta_pct}%</td>
        <td class="small">${runLinks(g.baseline_runs)} → ${runLinks(g.run_ids)}</td>
      </tr>`
    )
    .join("");
  return `
    <div class="table-wrap is-scroll"><table class="data-table">
      <thead><tr><th>Scenario</th><th>Engine</th><th>Load</th><th>Compared</th><th>Before</th><th>Now</th><th>Change</th><th>Runs (before → now)</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`;
}

/** Marks runs made with non-default timing (e.g. Retail without the 16 ms frame sleep, H-44). */
function modeTag(r) {
  const m = String(r.harness_mode || "").match(/frame_ms=(\d+)/);
  return m ? ` ${tag(`${m[1]} ms sleep`, { title: "Retail captured with OBLIVION_FRAME_MS=" + m[1] + " (default 16): compared only with runs made the same way" })}` : "";
}

function summaryHtml(rows) {
  const groups = new Map();
  for (const r of rows) {
    const k = `${r.scenario}|${r.engine}|${r.bucket}|${r.harness_mode || ""}`;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(r);
  }
  const lines = [...groups.values()]
    .map((list) => {
      const latest = list[list.length - 1];
      const med = median(list.map((r) => r.fps));
      const ratio = med ? latest.fps / med : 1;
      return { latest, med, n: list.length, ratio, min: Math.min(...list.map((r) => r.fps)), max: Math.max(...list.map((r) => r.fps)) };
    })
    .sort((a, b) => a.ratio - b.ratio);
  if (!lines.length) return emptyState("No finished runs match these filters.");
  return `
    <div class="table-wrap is-scroll"><table class="data-table">
      <thead><tr><th>Scenario</th><th>Engine</th><th>Load</th><th>Runs</th><th>Range</th><th>Median</th><th>Latest</th><th>Latest vs median</th><th>Latest build</th></tr></thead>
      <tbody>${lines
        .map(
          (l) => `
        <tr>
          <td class="mono"><a href="#perf" data-perf-sc="${esc(l.latest.scenario)}">${esc(l.latest.scenario)}</a></td>
          <td>${engineTag(l.latest.engine)}${modeTag(l.latest)}</td>
          <td><span title="${esc(BUCKET_TITLE[l.latest.bucket] || "")}">${esc(l.latest.bucket)}</span></td>
          <td class="mono num">${l.n}</td>
          <td class="mono num muted">${esc(fpsText(l.min))} – ${esc(fpsText(l.max))}</td>
          <td class="mono num">${esc(fpsText(l.med))}</td>
          <td class="mono num">${esc(fpsText(l.latest.fps))}</td>
          <td class="mono num ${l.ratio < 0.85 ? "val-bad" : l.ratio > 1.15 ? "val-ok" : ""}">${l.n > 1 ? `${Math.round((l.ratio - 1) * 100)}%` : "—"}</td>
          <td>${tag(l.latest.build_label || `build ${l.latest.build_id}`)}</td>
        </tr>`
        )
        .join("")}</tbody>
    </table></div>`;
}

function historyHtml(rows) {
  if (!rows.length) return emptyState("No finished runs for this scenario.");
  const maxFps = Math.max(...rows.map((r) => r.fps));
  return `
    <div class="table-wrap is-scroll"><table class="data-table">
      <thead><tr><th>Run</th><th>Engine</th><th>Build</th><th>When</th><th>Load (mean / peak games)</th><th>Frames</th><th>Wall</th><th>Real fps</th><th></th></tr></thead>
      <tbody>${[...rows]
        .reverse()
        .map(
          (r) => `
        <tr>
          <td class="mono">#${r.run_id}</td>
          <td>${engineTag(r.engine)}${modeTag(r)}</td>
          <td>${tag(r.build_label || `build ${r.build_id}`)}</td>
          <td class="muted" title="${esc(r.started_at || "")}">${esc(fmtRelative(r.started_at))}</td>
          <td class="mono"><span title="${esc(BUCKET_TITLE[r.bucket] || "")}">${r.concurrency_mean ?? "?"} / ${r.concurrency_max ?? "?"}</span> <span class="muted">${esc(r.bucket)}</span></td>
          <td class="mono num">${r.frames ?? ""}</td>
          <td class="mono num">${r.wall_s != null ? `${Number(r.wall_s).toFixed(1)}s` : ""}</td>
          <td class="mono num">${esc(fpsText(r.fps))}</td>
          <td style="width:28%;"><div class="progress-track"><div class="progress-fill" style="width:${Math.max(1, (100 * r.fps) / maxFps).toFixed(1)}%;"></div></div></td>
        </tr>`
        )
        .join("")}</tbody>
    </table></div>`;
}

export async function renderPerf(root) {
  const hashSc = new URLSearchParams((location.hash.split("?")[1] || "")).get("scenario");
  if (hashSc) perfState.scenario = hashSc;
  const data = await apiGet("/api/perf");
  const all = data.rows || [];
  const scenarios = [...new Set(all.map((r) => r.scenario))].sort();
  const pick = (rows) =>
    rows.filter(
      (r) => (!perfState.engine || r.engine === perfState.engine) && (!perfState.bucket || r.bucket === perfState.bucket)
    );
  const regs = (data.regressions || []).filter(
    (g) =>
      (!perfState.engine || g.engine === perfState.engine) &&
      (!perfState.bucket || g.bucket === perfState.bucket) &&
      (!perfState.scenario || g.scenario === perfState.scenario)
  );

  root.innerHTML = `
    ${pageHeader({
      title: "Performance",
      subtitle:
        "Real frames per wall-clock second of every finished run (frames / wall time, start-up included). Speed depends on how many games run at once, so runs are only compared within the same load bucket. Running jobs show a live rate on the Board, Queue, Runs and Compare pages.",
    })}
    <section class="board-toolbar">
      <div class="segmented" id="perf-engine">
        ${[["", "Both engines"], ["retail", "Retail"], ["viblivion", "viblivion"]]
          .map(([k, l]) => `<button type="button" data-e="${k}" class="${perfState.engine === k ? "active" : ""}">${esc(l)}</button>`)
          .join("")}
      </div>
      <div class="segmented" id="perf-bucket">
        ${[["", "Any load"], ["solo", "Solo"], ["2-4", "2-4"], ["5-8", "5-8"], ["9+", "9+"]]
          .map(([k, l]) => `<button type="button" data-b="${k}" class="${perfState.bucket === k ? "active" : ""}" title="${esc(BUCKET_TITLE[k] || "all runs")}">${esc(l)}</button>`)
          .join("")}
      </div>
      <select id="perf-sc" class="input">
        <option value="">All scenarios</option>
        ${scenarios.map((s) => `<option value="${esc(s)}" ${s === perfState.scenario ? "selected" : ""}>${esc(s)}</option>`).join("")}
      </select>
      <span class="muted small">${all.length} finished runs</span>
    </section>
    <section class="card">
      ${cardHead("Suspected slowdowns", {
        sub: `Candidates to rerun, not verdicts: viblivion speed varies widely between identical runs (H-43). viblivion: a build's median at least ${esc(data.drop_pct)}% below the previous build's, two or more runs each. Retail: the last two runs both at least ${esc(data.drop_pct)}% below the median of the five before.`,
      })}
      ${regressionsHtml(regs, data.drop_pct)}
    </section>
    ${
      perfState.scenario
        ? `<section class="card">${cardHead(`History: <span class="mono">${esc(perfState.scenario)}</span>`, { sub: "Newest first. The bar is relative to this scenario's fastest run shown." })}
             ${historyHtml(pick(all.filter((r) => r.scenario === perfState.scenario)))}</section>`
        : ""
    }
    <section class="card">
      ${cardHead("By scenario", { sub: "Latest run against the median of all runs in the same load bucket, worst first. Pick a scenario for its run history." })}
      ${summaryHtml(pick(perfState.scenario ? all.filter((r) => r.scenario === perfState.scenario) : all))}
    </section>`;

  const rerender = () => renderPerf(root);
  root.querySelectorAll("#perf-engine [data-e]").forEach((b) =>
    b.addEventListener("click", () => {
      perfState.engine = b.dataset.e;
      rerender();
    })
  );
  root.querySelectorAll("#perf-bucket [data-b]").forEach((b) =>
    b.addEventListener("click", () => {
      perfState.bucket = b.dataset.b;
      rerender();
    })
  );
  root.querySelector("#perf-sc")?.addEventListener("change", (e) => {
    perfState.scenario = e.target.value;
    history.replaceState(null, "", perfState.scenario ? `#perf?scenario=${encodeURIComponent(perfState.scenario)}` : "#perf");
    rerender();
  });
  root.querySelectorAll("[data-perf-sc]").forEach((a) =>
    a.addEventListener("click", (e) => {
      e.preventDefault();
      perfState.scenario = a.dataset.perfSc;
      history.replaceState(null, "", `#perf?scenario=${encodeURIComponent(perfState.scenario)}`);
      rerender();
    })
  );
}
