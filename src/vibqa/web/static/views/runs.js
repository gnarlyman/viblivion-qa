/** Runs: every Retail and viblivion run, newest first. Each run is a result: its outcome, screenshots and (if paired) parity. */
import {
  apiGet,
  artifactUrl,
  badge,
  cmpHref,
  emptyState,
  engineTag,
  esc,
  fmtDuration,
  fmtRelative,
  fmtTime,
  fpsText,
  pageHeader,
  pctSpan,
  refErrorBadge,
  runRealFps,
  tag,
  thumbUrl,
} from "../api.js";

const runsState = {
  q: "",
  engine: "", // "" | retail | viblivion
  status: "", // "" | ok | bad | running
  shown: 60,
  open: new Set(),
};
const detailCache = new Map(); // run id -> artifacts (shot_png sorted)
let thumbObserver = null;

function shotsOf(det) {
  return (det?.artifacts || []).filter((a) => a.kind === "shot_png").sort((a, b) => Number(a.frame) - Number(b.frame));
}

async function runDetail(id) {
  if (!detailCache.has(id)) detailCache.set(id, apiGet(`/api/runs/${id}`).then(shotsOf).catch(() => []));
  return detailCache.get(id);
}

function dayLabel(iso) {
  if (!iso) return "Unknown date";
  const d = new Date(iso);
  const today = new Date();
  const y = new Date(today);
  y.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return "Today";
  if (d.toDateString() === y.toDateString()) return "Yesterday";
  return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
}

function resultFacts(r) {
  const sm = r.summary || {};
  const facts = [];
  if (r.status === "running") {
    facts.push(`<span class="mono">frame ${r.frames_run ?? 0}</span>`);
    if (fpsText(sm.fps)) facts.push(`<span class="mono live-fps">${esc(fpsText(sm.fps))}</span>`);
  }
  else {
    if (sm.shots_expected) {
      const full = Number(sm.shots_captured) >= Number(sm.shots_expected);
      facts.push(`<span class="mono ${full ? "val-ok" : "val-bad"}">${sm.shots_captured ?? 0}/${sm.shots_expected} shots</span>`);
    }
    if (r.premise_ok === false) facts.push(`<span class="val-bad">premise failed</span>`);
    if (r.frames_run) facts.push(`<span class="mono">${Number(r.frames_run)} frames</span>`);
    if (sm.saves_captured) facts.push(`<span class="mono">${sm.saves_captured} save${sm.saves_captured === 1 ? "" : "s"}</span>`);
    if (r.stuck_warning) facts.push(`<span class="val-bad" title="${esc(r.stuck_warning)}">${sm.orphaned ? "orphaned" : "stuck"}</span>`);
    const refErr = refErrorBadge(sm);
    if (refErr) facts.push(refErr);
    const real = runRealFps(r);
    if (real) facts.push(`<span class="mono" title="Real frames per wall-clock second for the whole run, start-up included">${esc(fpsText(real))}</span>`);
  }
  return facts.join(`<span class="dotsep">·</span>`);
}

function runRowHtml(r, ctx) {
  const cmps = ctx.byRun.get(Number(r.id)) || [];
  const c = cmps[0];
  const build = ctx.builds.get(Number(r.build_id));
  const open = runsState.open.has(Number(r.id));
  const bad = !["ok", "running"].includes(r.status);
  const directThumb = r.engine_kind === "viblivion" && c && Number(c.viblivion_run_id) === Number(r.id) ? c.thumb_sha || "" : "";
  const cmpCell = c
    ? `<a class="run-cmp" href="${cmpHref(c.retail_run_id, c.viblivion_run_id)}" title="Compared ${esc(fmtTime(c.compared_at))}">
         ${pctSpan(c.headline_pct, { cls: "pct-lg" })}
         <span class="muted small">vs ${r.engine_kind === "retail" ? "vib" : "Retail"} #${r.engine_kind === "retail" ? c.viblivion_run_id : c.retail_run_id}</span>
       </a>`
    : r.status === "running"
      ? `<span class="muted small">running</span>`
      : `<span class="muted small">${r.engine_kind === "retail" ? "no viblivion run yet" : "no Retail pair"}</span>`;
  return `
    <article class="run-row ${bad ? "is-bad" : ""} ${r.status === "running" ? "is-live" : ""}" data-run="${r.id}">
      <button type="button" class="run-thumb" data-run-open="${r.id}" title="Show screenshots">
        <span class="run-thumb-img ${directThumb ? "is-filled" : ""}" data-run-thumb="${r.id}">${
          directThumb ? `<img src="${esc(thumbUrl(directThumb))}" alt="" loading="lazy" decoding="async">` : ""
        }</span>
      </button>
      <div class="run-main">
        <div class="run-title">
          <a class="mono run-sc" href="#compare?scenario=${encodeURIComponent(r.scenario_name)}">${esc(r.scenario_name)}</a>
        </div>
        <div class="run-meta">
          ${engineTag(r.engine_kind, r.id)}
          ${build ? tag(build.label || build.git_ref || `build ${r.build_id}`, { title: `build #${r.build_id}` }) : ""}
          ${badge(r.status === "ok" ? "done" : r.status, r.status)}
          ${resultFacts(r)}
        </div>
      </div>
      <div class="run-cmp-cell">${cmpCell}</div>
      <div class="run-when">
        <div title="${esc(fmtTime(r.started_at))}">${esc(fmtRelative(r.finished_at || r.started_at))}</div>
        <div class="muted small mono">${esc(fmtDuration(r.started_at, r.finished_at))}</div>
      </div>
      <button type="button" class="btn btn-sm btn-ghost" data-run-open="${r.id}">${open ? "Hide" : "Shots"}</button>
      ${open ? `<div class="run-shots run-shots-full" data-run-shots="${r.id}"><span class="muted small">Loading screenshots…</span></div>` : ""}
    </article>`;
}

export async function renderRuns(root) {
  const [ret, vib, cmpResp, buildsResp] = await Promise.all([
    apiGet("/api/runs?engine_kind=retail&limit=500"),
    apiGet("/api/runs?engine_kind=viblivion&limit=500"),
    apiGet("/api/comparisons?limit=500"),
    apiGet("/api/builds?limit=200"),
  ]);
  const runs = [...(ret.runs || []), ...(vib.runs || [])].sort((a, b) => Number(b.id) - Number(a.id));
  const byRun = new Map();
  for (const c of cmpResp.comparisons || []) {
    for (const id of [Number(c.retail_run_id), Number(c.viblivion_run_id)]) {
      const list = byRun.get(id) || [];
      list.push(c);
      byRun.set(id, list);
    }
  }
  for (const list of byRun.values()) list.sort((a, b) => String(b.compared_at).localeCompare(String(a.compared_at)));
  const builds = new Map((buildsResp.builds || []).map((b) => [Number(b.id), b]));
  const ctx = { byRun, builds };

  const capped = (ret.runs || []).length >= 500 || (vib.runs || []).length >= 500;
  const plus = capped ? "+" : "";
  const counts = {
    all: runs.length,
    retail: runs.filter((r) => r.engine_kind === "retail").length,
    viblivion: runs.filter((r) => r.engine_kind === "viblivion").length,
    bad: runs.filter((r) => !["ok", "running"].includes(r.status)).length,
  };

  root.innerHTML = `
    ${pageHeader({
      title: "Runs",
      subtitle: `Every run, newest first${capped ? " (latest 500 per engine)" : ""}: ${counts.all}${plus} total. Each shows its outcome, screenshots and parity when paired.`,
    })}
    <section class="board-toolbar">
      <input id="runs-q" class="input" type="search" placeholder="Filter by scenario, run # or build…" value="${esc(runsState.q)}" autocomplete="off">
      <div class="segmented" id="runs-engine">
        ${[["", `All ${counts.all}${plus}`], ["retail", `Retail ${counts.retail}${(ret.runs || []).length >= 500 ? "+" : ""}`], ["viblivion", `viblivion ${counts.viblivion}${(vib.runs || []).length >= 500 ? "+" : ""}`]]
          .map(([k, l]) => `<button type="button" data-e="${k}" class="${runsState.engine === k ? "active" : ""}">${esc(l)}</button>`)
          .join("")}
      </div>
      <div class="segmented" id="runs-status">
        ${[["", "Any status"], ["bad", `Failed ${counts.bad}`], ["running", "Running"]]
          .map(([k, l]) => `<button type="button" data-s="${k}" class="${runsState.status === k ? "active" : ""}">${esc(l)}</button>`)
          .join("")}
      </div>
      <span id="runs-count" class="muted small"></span>
    </section>
    <section id="runs-list" class="runs-list"></section>`;

  const filtered = () => {
    const q = runsState.q.trim().toLowerCase();
    return runs.filter((r) => {
      if (runsState.engine && r.engine_kind !== runsState.engine) return false;
      if (runsState.status === "bad" && ["ok", "running"].includes(r.status)) return false;
      if (runsState.status === "running" && r.status !== "running") return false;
      if (q) {
        const b = ctx.builds.get(Number(r.build_id));
        const hay = `${r.scenario_name} #${r.id} ${r.id} ${b?.label || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  };

  const fillThumbs = () => {
    if (thumbObserver) {
      thumbObserver.disconnect();
      thumbObserver = null;
    }
    const slots = [...document.querySelectorAll("#runs-list [data-run-thumb]:not(.is-filled)")];
    if (!slots.length) return;
    thumbObserver = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          thumbObserver?.unobserve(e.target);
          const el = e.target;
          const id = Number(el.dataset.runThumb);
          el.classList.add("is-filled");
          runDetail(id).then((shots) => {
            const s = shots[shots.length - 1];
            el.innerHTML = s ? `<img src="${esc(thumbUrl(s.sha256))}" alt="" decoding="async">` : `<span class="muted small">no shots</span>`;
          });
        }
      },
      { rootMargin: "400px" }
    );
    slots.forEach((s) => thumbObserver.observe(s));
  };

  const fillOpenShots = () => {
    for (const id of runsState.open) {
      const host = document.querySelector(`[data-run-shots="${id}"]`);
      if (!host) continue;
      runDetail(id).then((shots) => {
        host.innerHTML = shots.length
          ? shots
              .map(
                (a) => `<a class="run-shot" href="${esc(artifactUrl(a.sha256))}" target="_blank" rel="noreferrer" title="Open full size">
                   <img src="${esc(thumbUrl(a.sha256))}" alt="f${a.frame}" loading="lazy" decoding="async"><span class="mono">f${a.frame}</span></a>`
              )
              .join("")
          : `<span class="muted small">This run captured no screenshots.</span>`;
      });
    }
  };

  const draw = () => {
    const list = filtered();
    const host = document.getElementById("runs-list");
    const cnt = document.getElementById("runs-count");
    if (cnt) cnt.textContent = `${Math.min(list.length, runsState.shown)} of ${list.length} shown`;
    if (!host) return;
    if (!list.length) {
      host.innerHTML = emptyState("No runs match these filters.");
      return;
    }
    let html = "";
    let lastDay = "";
    for (const r of list.slice(0, runsState.shown)) {
      const day = dayLabel(r.started_at);
      if (day !== lastDay) {
        html += `<div class="runs-day">${esc(day)}</div>`;
        lastDay = day;
      }
      html += runRowHtml(r, ctx);
    }
    if (list.length > runsState.shown) {
      html += `<div class="runs-more"><button type="button" class="btn" id="runs-more">Show ${Math.min(100, list.length - runsState.shown)} more</button></div>`;
    }
    host.innerHTML = html;
    host.querySelectorAll("[data-run-open]").forEach((b) =>
      b.addEventListener("click", () => {
        const id = Number(b.dataset.runOpen);
        if (runsState.open.has(id)) runsState.open.delete(id);
        else runsState.open.add(id);
        draw();
      })
    );
    document.getElementById("runs-more")?.addEventListener("click", () => {
      runsState.shown += 100;
      draw();
    });
    fillThumbs();
    fillOpenShots();
  };

  draw();
  document.getElementById("runs-q")?.addEventListener("input", (e) => {
    runsState.q = e.target.value;
    runsState.shown = 60;
    draw();
  });
  document.querySelectorAll("#runs-engine [data-e]").forEach((b) =>
    b.addEventListener("click", () => {
      runsState.engine = b.dataset.e;
      runsState.shown = 60;
      document.querySelectorAll("#runs-engine [data-e]").forEach((x) => x.classList.toggle("active", x === b));
      draw();
    })
  );
  document.querySelectorAll("#runs-status [data-s]").forEach((b) =>
    b.addEventListener("click", () => {
      runsState.status = b.dataset.s;
      runsState.shown = 60;
      document.querySelectorAll("#runs-status [data-s]").forEach((x) => x.classList.toggle("active", x === b));
      draw();
    })
  );
}
