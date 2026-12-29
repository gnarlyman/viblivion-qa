/** Read-only process history. Session lifetimes can span multiple engine processes. */
import { esc } from "../api.js";
import { getIfChanged, lastBodies, poll, sessionHref } from "./ai_shared.js";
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
const title = r => r.career || r.sessions.at(-1);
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

export async function renderSoak(root, params) {
  root.innerHTML = `<div class="ai-all sk"><header>${menuButton()}<h1 class="page-title">Engine stability</h1>
    <nav class="ai-pages"><a href="#ai">Live sessions</a><a href="#ai?all=1">All sessions</a><a href="#ai?hall=1">Hall of Fame</a><a aria-current="page" href="#ai?soak=1">Engine stability</a></nav></header>
    <div class="sk-status" role="status">Reading engine history…</div><div class="sk-body"></div></div>`;
  const body = root.querySelector(".sk-body"), status = root.querySelector(".sk-status");
  let runs = [], selected = params.get("engine"), limit = 8;
  function draw() {
    const current = runs.find(r=>r.id===selected) || runs.find(r=>r.live) || runs.find(r=>r.releases) || runs[0];
    if (!current) {
      status.textContent = "No engine history yet. Runs appear when the first process sample is recorded.";
      body.innerHTML = "";
      return;
    }
    status.textContent = `${runs.filter(r=>r.live).length} running · ${runs.length} processes · Longest recorded uptime ${elapsed(Math.max(...runs.map(r=>r.uptime_s)))}`;
    const list = [current,...runs.filter(r=>r!==current)];
    body.innerHTML = detail(current) + `<div class="sk-flex"><h2>Process history</h2><span>Latest sample per process</span></div>
      <div class="sk-table"><table><thead><tr><th>Career or session</th><th>PID</th><th>Last seen</th><th>Uptime</th><th>Handovers</th><th>Chapters</th></tr></thead>
      <tbody>${list.slice(0,limit).map(r=>`<tr class="${r===current?"chosen":""}"><td><button data-id="${esc(r.id)}" aria-pressed="${r===current}">${esc(title(r))}</button></td>
      <td>${r.pid}</td><td>${r.live?"Running":date(r.until)}</td><td>${elapsed(r.uptime_s)}</td><td>${r.handovers}</td><td>${r.chapters}</td></tr>`).join("")}</tbody></table></div>
      ${limit < runs.length ? '<button class="btn sk-more">Show more processes</button>' : ""}
      <p class="sk-note">Uptime follows one PID and process birth time. Write rates cover the three sealed journals only. A dash means the measurement is unavailable.</p>`;
  }
  body.addEventListener("click",e=>{
    const button=e.target.closest("button");
    if (!button) return;
    if (button.dataset.id) {
      selected=button.dataset.id;
      history.replaceState(null,"",`#ai?soak=1&engine=${encodeURIComponent(selected)}`);
      draw();
      body.scrollIntoView({block:"start"});
    } else if (button.classList.contains("sk-more")) { limit+=16; draw(); }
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
