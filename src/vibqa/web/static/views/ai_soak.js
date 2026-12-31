/** Read-only process history. Session lifetimes can span multiple engine processes. */
import { esc } from "../api.js";
import { getIfChanged, lastBodies, poll, sessionHref, sessionPages, setHtml } from "./ai_shared.js";
import { menuButton } from "./ai_watch.js";

const url = "/api/ai/soak";
const num = n => n == null ? "—" : n.toLocaleString("en-US");
function elapsed(s) {
  s = Math.floor(s);
  return s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.floor(s / 60) % 60}m`
    : s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`;
}
const date = t => new Date(t * 1000).toLocaleString(undefined, {
  month:"short", day:"numeric", hour:"numeric", minute:"2-digit"
});
const title = r => r.character_name || r.career || r.sessions.at(-1);
const state = r => `<span class="sk-state ${r.live ? "live" : ""}">${r.live ? "Running" : "Recorded"}</span>`;

function metric(label, m, color, unit = "") {
  const values = m?.history || [];
  let plot = "";
  if (values.length > 1) {
    const lo = Math.min(...values), hi = Math.max(...values);
    const points = values.map((value,i) => `${i * 160 / (values.length - 1)},${hi === lo ? 19 : 35 - (value-lo)*32/(hi-lo)}`).join(" ");
    plot = `<svg viewBox="0 0 160 40" preserveAspectRatio="none" aria-hidden="true">
      <polygon fill="currentColor" opacity=".09" points="0,40 ${points} 160,40"/>
      <polyline points="${points}" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
  }
  const delta = m && m.latest - m.start;
  return `<article class="sk-metric" style="--sk-color:var(--${color})"><h3>${label}</h3>
    <strong>${num(m?.latest)} <small>${m ? unit : ""}</small></strong>${plot}
    <p>${m ? `Peak ${num(m.peak)}${unit ? " "+unit : ""} · ${delta > 0 ? "+" : ""}${num(delta)} since first sample` : "No measurement recorded"}</p></article>`;
}

function detail(r) {
  const hours = r.uptime_s / 3600;
  const goals = [6, 24, 100];
  const next = goals.find(h => hours < h);
  const active = r.cooldowns.filter(c => c.expires_at * 1000 > Date.now());
  const timeline = r.sessions.map((s,i) => `<a href="${esc(sessionHref(s))}" title="${esc(s)}">
      ${esc(s)} <code>${esc(r.codes[i]?.slice(0,8))}</code></a>`).join("");
  const rate = r.gb_per_100h == null ? "—" : r.gb_per_100h.toLocaleString(undefined,{maximumFractionDigits:2});
  return `<section class="sk-hero"><div class="sk-identity">
      <div class="sk-flex">${state(r)} <b>PID ${r.pid}</b> <span>${r.build ? "Build #"+esc(r.build) : "Build unknown"}</span></div>
      <h2>${esc(title(r))}</h2><p>Started ${date(r.since)} · ${num(r.samples)} meter samples</p>
    </div><div class="sk-progress"><div class="sk-flex"><strong>${elapsed(r.uptime_s)}</strong><span>${next ? `${(hours / next * 100).toFixed(1)}% of ${next}h` : "100h reached"}</span></div>
      <div class="sk-goals">${goals.map((h,i) => {
        const prev = goals[i-1] || 0;
        const pct = Math.min(100,Math.max(0,100*(hours-prev)/(h-prev)));
        return `<div class="${hours >= h ? "met" : ""}"><div><i style="width:${pct}%"></i></div>${hours >= h ? "✓ " : ""}${h}h</div>`;
      }).join("")}</div></div></section>
    <div class="sk-grid">
      ${metric("Working set · RSS",r.metrics.working_set_mb,"accent","MiB")}
      ${metric("Private memory",r.metrics.private_mb,"violet","MiB")}
      ${metric("Win32 handles",r.metrics.handles,"emerald")}
    </div>
    <section class="sk-chain"><div class="sk-flex"><h3>Process continuity</h3>
      <span>${num(r.sessions.length)} session${r.sessions.length === 1 ? "" : "s"} · ${num(r.handovers)} handover${r.handovers === 1 ? "" : "s"} · ${num(r.releases)} code change${r.releases === 1 ? "" : "s"} survived</span></div>
      <div class="sk-links">${timeline}</div></section>
    <div class="sk-grid sk-info">
      <article><h3>Loads</h3><p>Cell loads <b>${num(r.cell_loads)}</b></p><p>Save loads <b>${num(r.loads)}</b></p></article>
      <article><h3>Sealed journals</h3><p>Chapters <b>${num(r.chapters)}</b></p><p>GB / 100h <b>${rate}</b></p>
        ${r.invalid ? `<p>${r.invalid} invalid seals excluded</p>` : ""}</article>
      <article><h3>Quarantine</h3><p>Active cooldowns <b>${r.ledger ? active.length : "—"}</b></p>
        ${r.ledger ? active.map(c=>`<p title="Quest stage ${esc(c.quest_stage_hash)}">${esc(c.verb)} ${esc(c.target_id)} <b>${elapsed(c.expires_at-Date.now()/1000)}</b></p>`).join("") : "<p>No ledger published</p>"}</article>
    </div>`;
}

const columns = [
  ["name", "Character"], ["build", "Build"], ["pid", "PID"], ["until", "Last seen"],
  ["uptime_s", "Uptime"], ["handovers", "Handovers"], ["chapters", "Chapters"],
];
const names = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

function compareRuns(a, b, key, direction) {
  // Keep unknown builds last in either direction. Sort times before formatting them.
  if (key === "build" && (a.build == null || b.build == null)) {
    return Number(a.build == null) - Number(b.build == null);
  }
  const order = key === "name" ? names.compare(title(a), title(b)) : a[key] - b[key];
  return direction * order;
}

function longestRuns(runs, scope) {
  const ranked = runs.slice().sort((a, b) => b.uptime_s - a.uptime_s);
  if (scope === "all") return ranked.slice(0, 10);
  if (scope !== "builds") return ranked.filter(r => String(r.build) === scope).slice(0, 10);

  // Take the ten longest distinct build records before ordering them by build number.
  const best = new Map();
  for (const run of ranked) {
    if (run.build != null && !best.has(String(run.build))) best.set(String(run.build), run);
    if (best.size === 10) break;
  }
  return [...best.values()].sort((a, b) => b.build - a.build);
}

function bars(rows, current) {
  if (!rows.length) return '<p>No build numbers recorded yet.</p>';
  const maximum = Math.max(1, ...rows.map(r => r.uptime_s));
  return rows.map(r => `<button class="sk-bar" data-id="${esc(r.id)}" aria-pressed="${r === current}"
      title="${esc(title(r))} · PID ${r.pid} · ${r.live ? "Running" : date(r.until)}">
    <b>${r.build == null ? "—" : "#" + esc(r.build)}</b>
    <span class="sk-track" aria-hidden="true"><i style="width:${100 * r.uptime_s / maximum}%"></i></span>
    <strong>${elapsed(r.uptime_s)}</strong>
    <span class="sk-bar-name">${esc(title(r))}</span>
    <span class="sk-bar-pid">PID ${r.pid}</span>
    ${r.live ? '<span class="sk-state live">Running</span>' : ""}
  </button>`).join("");
}

export async function renderSoak(root, params) {
  root.innerHTML = `<div class="ai-all sk"><header>${menuButton()}<h1 class="page-title">Engine stability</h1>
    ${sessionPages("soak")}</header>
    <div class="sk-status" role="status">Reading engine history…</div>
    <div class="sk-body hidden">
      <div class="sk-detail"></div>
      <section class="sk-chain sk-longest" aria-labelledby="sk-chart-title">
        <div class="sk-flex"><h2 id="sk-chart-title">Longest runtimes</h2>
          <select class="select select-sm" aria-label="Runtimes to compare"></select></div>
        <p class="sk-caption"></p><div class="sk-bars"></div>
      </section>
      <div class="sk-flex"><h2>Process history</h2><span>Latest sample per process</span></div>
      <div class="sk-table"><table aria-label="Process history"><thead><tr>
        ${columns.map(([key, label]) => `<th scope="col"><button data-sort="${key}">${label}</button></th>`).join("")}
      </tr></thead><tbody></tbody></table></div>
      <button class="btn sk-more">Show more processes</button>
      <p class="sk-note">Uptime follows one PID and process birth time. Write rates cover the three sealed journals only. A dash means the measurement is unavailable.</p>
    </div></div>`;
  const body = root.querySelector(".sk-body"), status = root.querySelector(".sk-status");
  const scope = body.querySelector("select");
  let runs = [], selected = params.get("engine"), current, limit = 8;
  let sortKey = "until", direction = -1;

  function drawHistory() {
    for (const button of body.querySelectorAll("[data-sort]")) {
      const th = button.closest("th");
      if (button.dataset.sort === sortKey) th.setAttribute("aria-sort", direction === 1 ? "ascending" : "descending");
      else th.removeAttribute("aria-sort");
    }
    const list = runs.slice().sort((a, b) => compareRuns(a, b, sortKey, direction));
    setHtml(body.querySelector("tbody"), list.slice(0, limit).map(r => `<tr class="${r === current ? "chosen" : ""}">
      <td><button data-id="${esc(r.id)}" title="${esc(r.sessions.at(-1))}" aria-pressed="${r === current}">${esc(title(r))}</button></td>
      <td>${r.build == null ? "—" : "#" + esc(r.build)}</td><td>${r.pid}</td>
      <td>${r.live ? "Running" : date(r.until)}</td><td>${elapsed(r.uptime_s)}</td>
      <td>${r.handovers}</td><td>${r.chapters}</td></tr>`).join(""));
    body.querySelector(".sk-more").hidden = limit >= runs.length;
  }

  function drawChart() {
    body.querySelector(".sk-caption").textContent = scope.value === "builds"
      ? "Best single run for each of the top 10 builds, newest build first."
      : "Top 10 processes by uninterrupted uptime, longest first.";
    setHtml(body.querySelector(".sk-bars"), bars(longestRuns(runs, scope.value), current));
  }

  function draw() {
    current = runs.find(r => r.id === selected) || runs.find(r => r.live) || runs.find(r => r.releases) || runs[0];
    body.classList.toggle("hidden", !current);
    if (!current) {
      status.textContent = "No engine history yet. Runs appear when the first process sample is recorded.";
      return;
    }
    status.textContent = `${runs.filter(r=>r.live).length} running · ${runs.length} processes · Longest recorded uptime ${elapsed(Math.max(...runs.map(r=>r.uptime_s)))}`;
    setHtml(body.querySelector(".sk-detail"), detail(current));
    const builds = [...new Set(runs.filter(r => r.build != null).map(r => String(r.build)))].sort((a,b) => b-a);
    const previous = scope.value;
    if (setHtml(scope, `<option value="builds">Compare builds</option><option value="all">All processes</option>
        ${builds.map(b => `<option value="${esc(b)}">Build #${esc(b)}</option>`).join("")}`)) {
      if (previous === "all" || builds.includes(previous)) scope.value = previous;
    }
    drawChart();
    drawHistory();
  }
  scope.addEventListener("change", drawChart);
  body.addEventListener("click", e => {
    const button = e.target.closest("button");
    if (!button) return;
    const key = button.dataset.sort;
    if (key) {
      direction = key === sortKey ? -direction : key === "name" ? 1 : -1;
      sortKey = key;
      drawHistory();
    } else if (button.dataset.id) {
      selected = button.dataset.id;
      history.replaceState(null, "", `#ai?soak=1&engine=${encodeURIComponent(selected)}`);
      draw();
      body.scrollIntoView({block:"start"});
    } else if (button.classList.contains("sk-more")) {
      limit += 16;
      drawHistory();
    }
  });
  async function refresh() {
    try {
      const data=await getIfChanged(url);
      if (data || !runs.length || runs.some(r=>r.cooldowns.length)) {
        runs=(data||lastBodies.get(url))?.runs||[];
        draw();
      }
    } catch { status.textContent="Engine history unavailable. Retrying in 30 seconds."; }
  }
  await refresh();
  poll(body,30000,refresh);
}
