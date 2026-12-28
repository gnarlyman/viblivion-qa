/** Historical AI play. Only the selected summary travels to the browser. */
import { esc, emptyState } from "../api.js";
import { getIfChanged, lastBodies, poll, sessionHref } from "./ai_shared.js";
import { menuButton } from "./ai_watch.js";

const num = n => n == null ? "—" : n.toLocaleString("en-US");
const hrs = ms => ms ? (ms / 3600000).toLocaleString("en-US", {maximumFractionDigits: 1}) + " h" : "—";
const link = p => `<a title="${esc(p.sid)}" href="${esc(sessionHref(p.sid))}">${esc(p.name)}</a>`;
const tile = (name, value, note) => `<div><span>${name}</span><strong>${value}</strong><small>${note}</small></div>`;
const panel = (name, html, note="") => `<section><h2>${name}</h2>${note ? `<p>${note}</p>` : ""}${html}</section>`;
const empty = '<p>No matching observations</p>';
const trophy = `<svg viewBox="0 0 48 48" width="42" height="42" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round">
  <path d="M13 6h22c0 15-3 22-11 24-8-2-11-9-11-24ZM13 10H5c0 10 4 13 11 13m19-13h8c0 10-4 13-11 13m-8 7v7m-8 5h16l-3-5H19z"/>
  <path d="m24 11 1.8 3.9 4.2.6-3 3 .7 4.1-3.7-2-3.7 2 .7-4.1-3-3 4.2-.6Z" fill="currentColor" stroke="none"/></svg>`;

function bars(items, label="") {
  if (!items.length) return empty;
  const max = Math.max(1, ...items.map(item => item[1]));
  const render = ([key,n]) => `<div class="hf-line"><span>${label}${esc(String(key ?? "Unknown"))}</span><i><b style="width:${100*n/max}%"></b></i><strong>${num(n)}</strong></div>`;
  return items.slice(0,8).map(render).join("") + (items.length > 8 ? `<details><summary>Show ${items.length-8} more</summary>${items.slice(8).map(render).join("")}</details>` : "");
}

function achievements(d) {
  const rows = d.milestones.map(([title, count, gains]) => `<div class="hf-quest"><span class="${count || gains ? 'earned' : ''}">${count || gains ? "◆" : "◇"} &nbsp;${esc(title)}</span><strong>${num(count)}</strong><strong>${num(d.measured ? gains : null)}</strong></div>`).join("");
  return panel("Quest milestones", `<div class="hf-quest hf-label"><span>Quest line or chapter</span><span>Paths</span><span>Earned</span></div>${rows}`,
    "Paths include inherited wins. Earned counts a completion once, even if the save branches.") +
    `<div class="hf-stack">${panel("Level milestones",bars(d.levels,"Level "),"Saved paths at or above each level.")}
    ${panel("Life experiences",bars(d.feats))}${panel("Skills mastered",bars(d.skills),"Saved paths with a base skill of 100.")}</div>`;
}

function combat(d) {
  const stats = d.stats;
  return panel("Saved kills", bars(["Creatures Killed","People Killed"].filter(k=>k in stats).map(k=>[k,stats[k]])) +
    `<p>${d.deaths && d.kills != null ? num(+(d.kills/d.deaths).toFixed(2)) + " saved kills per recorded death" : "No kill/death ratio available"}</p>`) +
    panel("Deaths by place",bars(d.dangerous)) +
    panel("Foes seen falling",bars(d.foes),"Session observations include unsaved fights and possible assists. These counts are separate from saved kills.") +
    panel("Nearby when the character died",bars(d.nearby),"Deaths with each foe nearby. The killing blow is unknown.") +
    panel("Deaths by level",bars(d.deathLevels,"Level "),"Uses the last saved level when the death log has none.") +
    panel("Recent deaths", d.recent.map(p=>`<div class="hf-pair">${link(p)}<span>${esc(p.value)}</span></div>`).join("") || empty);
}

function explore(d) {
  const marks = (items,dead)=>items.map(p=>{
    const [x,y] = p.xy;
    return `<a href="${esc(sessionHref(p.sid))}"><circle class="${dead?"hf-dead":""}" cx="${x}" cy="${-y}" r="${(dead?1.35:.52)+Math.log2(p.n)*0.4}"><title>${esc(p.label)} (${x}, ${y}) · ${p.n} ${dead?"deaths":"sessions"}</title></circle></a>`;
  }).join("");
  const dots = marks(d.points,false)+marks(d.fatalities,true);
  const range = Math.max(52,...[...d.points,...d.fatalities].flatMap(p=>p.xy.map(v=>Math.abs(v)+3)));
  const map = `<svg class="hf-map" viewBox="${-range} ${-range} ${range*2} ${range*2}" aria-label="Tamriel exterior cells, north up">
    <path d="M-${range} 0H${range}M0 -${range}V${range}" stroke="#35435a" stroke-width=".35"/>
    <text x="0" y="${4-range}" fill="#9caecc" text-anchor="middle" font-size="3">N</text>${dots}</svg>`;
  return panel("Tamriel · " + d.points.length + " exterior cells",dots ? map : empty,
    "Blue marks checkpoints and red marks recorded deaths in exterior cells. Larger dots mean more sessions. Select a dot to open a session.") +
    panel("Places visited · "+d.areas.length,bars(d.areas),"Number of sessions that recorded each area.");
}

function leaders(d) {
  return Object.entries(d.records).map(([label,players])=>panel(esc(label),players.map((p,i)=>
    `<div class="hf-rank"><span>${i+1}</span>${link(p)}<a href="#builds?build=${encodeURIComponent(p.build)}">${p.build ? "#"+esc(p.build) : ""}</a><strong>${label==="Longest survival" ? hrs(p.value) : num(p.value)}</strong></div>`).join("") || empty)).join("");
}

const sections = {
  "Achievements": achievements, "Combat & deaths": combat, Exploration: explore, Records: leaders,
  "All stats": d=>panel("Saved progress",Object.entries(d.stats).sort().map(([k,n])=>`<div class="hf-pair"><span>${esc(k)}</span><strong>${num(n)}</strong></div>`).join("") || empty)
    + panel("Session time",bars([["Play hours", Math.round(d.play/3600000)],["Wall hours", Math.round(d.wall/3600)]]),"Includes attempts that ended without a save. Concurrent sessions each contribute their own time.")
};
function filters(d,params) {
  const fields = {name:"Characters", race:"Races", role:"Classes", alignment:"Alignments", build:"Builds"};
  return `<form class="hf-filters">${Object.entries(fields).map(([k,label])=>{
    const opts = [...d.facets[k]];
    if (k==="build") opts.sort((a,b)=>Number(b)-Number(a));
    return `<select class="select select-sm" name="${k}" aria-label="${label}"><option value="">All ${label.toLowerCase()}</option>${opts.map(v=>`<option value="${esc(v)}" ${params.get(k)===v?"selected":""}>${esc(k==="build"?"#"+v:v.replaceAll("_"," "))}</option>`).join("")}</select>`;
  }).join("")}
  <div class="hf-dates">${["since","until"].map(k=>`<label>${k==="since"?"From":"To"} <input class="input input-sm" aria-label="${k}" name="${k}" type="date" value="${esc(params.get(k)||"")}"></label>`).join("")}
  <a href="#ai?hall=1">Reset</a></div></form>`;
}

function overview(d) {
  const day = d.stats["Days Passed"];
  return `<div class="hf-metrics">
    ${tile("Lifetimes",num(d.lives),num(d.sessions)+" sessions")}
    ${tile("Playtime",hrs(d.play),day==null?"Game days unknown":num(day)+" game days")}
    ${tile("Kills",num(d.kills),num(d.stats["Creatures Killed"])+" creatures · "+num(d.stats["People Killed"])+" people")}
    ${tile("Deaths",num(d.deaths),"All attempts")}
    ${tile("Quests",num(d.measured ? d.completed : null),"Saved completions")}
    ${tile("Gates closed",num(d.stats["Oblivion Gates Shut"]),num(d.stats["Places Discovered"])+" places discovered")}
  </div>
  <div class="hf-banner">${trophy}<div><small>MAIN QUEST &nbsp; / &nbsp; LIGHT THE DRAGONFIRES</small>
    <h2>${d.main==null?"No saved quest history":num(d.main)+" lifetime"+(d.main===1?"":"s")+" with the main quest complete"}</h2>
    <span>${d.measured ? num(d.wins.length)+" recorded completion"+(d.wins.length===1?"":"s") : "No measured progress"}${d.wins.map(p=>` · ${link(p)} <small>${esc(p.value)}</small>`).join("")}</span></div></div>
  <details class="hf-method"><summary>${num(d.measured)} of ${num(d.checkpoints)} sessions with new saves have comparable counters · How totals work</summary>
  Each terminal save path counts as a lifetime. A retry continues its previous path. Progress is the increase from the loaded save to the last save of each session. Unsaved progress and missing baselines are excluded. Deaths include attempts without a save. Quest totals cover completed base master quests and Umaril the Unfeathered. ${num(d.journals)} paths have readable quest flags. Filters apply to the recording session or the last session on a path, by UTC start date. Records use each name’s best observation. Survival uses available timing up to the loaded checkpoint. Main quest day is the first session-end save showing the win.</details>`;
}

export function renderHall(root,params) {
  root.innerHTML = `<div class="ai-all hf"><header>${menuButton()}<h1 class="page-title">Hall of Fame</h1><span class="ai-all-sub"></span>
    <nav class="ai-pages"><a href="#ai">Live sessions</a><a href="#ai?all=1">All sessions</a><a aria-current="page" href="#ai?hall=1">Hall of Fame</a></nav></header>
    <div class="hf-status" role="status">Reading session history…</div><div class="hf-content"></div></div>`;
  const content = root.querySelector(".hf-content");
  const status = root.querySelector(".hf-status");
  const query = new URLSearchParams(params);
  query.delete("hall");
  const url = "/api/ai/hall?"+query;
  let selected = "Achievements", pending = true, data;
  function show() {
    content.querySelectorAll("[data-section]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.section===selected)));
    content.querySelector(".hf-grid").innerHTML = sections[selected](data);
  }
  root.addEventListener("click",e=>{
    if (e.target.closest("[data-do=menu]")) window.dispatchEvent(new CustomEvent("vibqa:menu"));
    const tab = e.target.closest("[data-section]");
    if (tab) { selected=tab.dataset.section; show(); }
  });
  content.addEventListener("change",e=>{
    const form = new FormData(e.target.form);
    const q = new URLSearchParams({hall:1});
    for (const [k,v] of form) if(v) q.set(k,v);
    location.hash = "#ai?"+q;
  });
  async function tick(){
    try {
      const result = await getIfChanged(url) || lastBodies.get(url);
      if (!root.isConnected || !result) return;
      const {status:s,report:d} = result;
      pending = !d && !s.error;
      status.textContent = s.error ? "History refresh failed. Retrying automatically." : pending ? "Indexing saved paths… "+(s.total ? num(s.done)+" / "+num(s.total) : "") : "";
      if (!d || data===d) return;
      if (data && JSON.stringify(data) === JSON.stringify(d)) return;
      data=d;
      content.innerHTML = filters(d,params)+(d.sessions ? overview(d)+
        `<div class="hf-tabs">${Object.keys(sections).map(k=>`<button type="button" data-section="${k}">${k}</button>`).join("")}</div><div class="hf-grid"></div>` :
        emptyState("No sessions match","Choose different filters or reset the selection."));
      if(d.sessions) show();
    } catch { status.textContent="Could not load history. Retrying…"; }
  }
  tick().then(()=>poll(root,()=>pending?1800:30000,tick));
}
