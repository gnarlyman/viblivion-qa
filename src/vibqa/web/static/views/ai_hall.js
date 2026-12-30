/** Historical AI play. Only the selected summary travels to the browser. */
import { esc, emptyState } from "../api.js";
import { getIfChanged, lastBodies, poll, sessionPages, sessionHref } from "./ai_shared.js";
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
  return panel("Quest milestones", `<div class="hf-quest hf-label"><span>Quest line or chapter</span><span>Branches</span><span>Earned</span></div>${rows}`,
    "Branches include inherited wins. Earned counts a completion once, even if the save branches.") +
    `<div class="hf-stack">${panel("Level milestones",bars(d.levels,"Level "),"Saved branches at or above each level.")}
    ${panel("Life experiences",bars(d.feats))}${panel("Skills mastered",bars(d.skills),"Saved branches with a base skill of 100.")}</div>`;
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
  const all = [...d.points, ...d.fatalities];
  const range = Math.max(52, ...all.flatMap(p=>p.xy.map(v=>Math.abs(v)+3)));
  // MapMenu positions icons in usable pixels, not fractions of the square DDS.
  // The original texture's painted area ends at row 1672. Keep its native scale.
  const {west,north,columns,rows,width,height} = d.map ||
    {west:-range,north:range,columns:2*range,rows:2*range,width:2048,height:2048};
  const dx=width/columns, dy=height/rows;
  const marks = (items,dead)=>items.map(p=>{
    const [x,y] = p.xy;
    const cx=(x+.5-west)*dx, cy=(north-y-.5)*dy;
    const radius=(dead ? 9 : 4.4) + Math.log2(p.n)*1.8;
    const title=`${p.label} (${x}, ${y}) · ${p.n} ${dead ? (p.n===1?"death":"deaths") : (p.n===1?"session":"sessions")}`;
    return `<a href="${esc(sessionHref(p.sid))}" aria-label="${esc(title)}" data-cell="${esc(title)}">
      <circle cx="${cx}" cy="${cy}" r="${radius}"><title>${esc(title)}</title></circle></a>`;
  }).join("");
  const layer=(name,label,n)=>`<button type="button" data-layer="${name}" aria-pressed="true">${label} · ${num(n)}</button>`;
  const deaths=d.fatalities.reduce((sum,p)=>sum+p.n,0);
  const heightPx=d.map ? Math.max(1672,...all.map(p=>(north-p.xy[1])*dy+12)) : 2048;
  const map=`<div class="hf-map-tools">
      ${layer("visits","Visited cells",d.points.length)}${layer("deaths","Deaths",deaths)}
      <div><button type="button" data-zoom="-1" aria-label="Zoom out">−</button>
        <button type="button" data-zoom="0" aria-label="Reset map zoom">100%</button>
        <button type="button" data-zoom="1" aria-label="Zoom in">+</button></div>
    </div>
    <div class="hf-viewport" tabindex="0" aria-label="Cyrodiil map">
      <svg class="hf-map" viewBox="0 0 2048 ${heightPx}" aria-label="Tamriel exterior cells, north up">
        ${d.map ? `<image href="${esc(d.map.url)}" width="2048" height="2048"/>` : ""}
        <g class="hf-visits">${marks(d.points,false)}</g>
        <g class="hf-deaths">${marks(d.fatalities,true)}</g>
      </svg>
    </div>
    <p class="hf-readout"></p>`;
  return `<section class="hf-atlas"><h2>Cyrodiil</h2>
    <p>Markers show exterior cell centers. Larger dots mean more sessions or deaths. Select a dot to open a session.</p>
    ${all.length ? map : empty}</section>` +
    panel("Places visited · "+d.areas.length,bars(d.areas),"Number of sessions that recorded each area.");
}

function bindMap(grid,state) {
  const viewport=grid.querySelector(".hf-viewport");
  if (!viewport) return;
  const svg=viewport.querySelector("svg");
  const readout=grid.querySelector(".hf-readout");
  let hint="Hover over a cell for details. Zoom in and drag to move the map.";
  const fallback=()=>{
    hint="Local map unavailable. Showing exterior cells on a coordinate grid.";
    readout.textContent=hint;
  };
  const image=svg.querySelector("image");
  if (image) image.addEventListener("error",fallback);
  else fallback();
  readout.textContent=hint;
  for (const button of grid.querySelectorAll("[data-layer]")) {
    const key=button.dataset.layer;
    const apply=()=>{
      button.setAttribute("aria-pressed",String(state[key]));
      svg.querySelector(".hf-"+key).style.display=state[key]?"":"none";
    };
    button.onclick=()=>{state[key]=!state[key];apply();};
    apply();
  }
  const controls=grid.querySelectorAll("[data-zoom]");
  function zoom(step) {
    const x=(viewport.scrollLeft+viewport.clientWidth/2)/svg.clientWidth;
    const y=(viewport.scrollTop+viewport.clientHeight/2)/svg.clientHeight;
    if (step!==undefined) state.zoom=step===0 ? 1 : Math.min(4,Math.max(1,state.zoom*2**step));
    svg.style.width=state.zoom*100+"%";
    viewport.classList.toggle("can-pan",state.zoom>1);
    viewport.scrollLeft=x*svg.clientWidth-viewport.clientWidth/2;
    viewport.scrollTop=y*svg.clientHeight-viewport.clientHeight/2;
    controls[0].disabled=state.zoom===1;
    controls[1].textContent=state.zoom*100+"%";
    controls[2].disabled=state.zoom===4;
  }
  controls.forEach(b=>b.onclick=()=>zoom(Number(b.dataset.zoom)));
  zoom();
  viewport.scrollTo(state.left,state.top);
  viewport.onscroll=()=>{state.left=viewport.scrollLeft;state.top=viewport.scrollTop;};
  let pan=null, moved=false;
  viewport.onpointerdown=e=>{
    moved=false;
    if(state.zoom>1 && e.button===0 && e.pointerType==="mouse") {
      pan={x:e.clientX,y:e.clientY,left:viewport.scrollLeft,top:viewport.scrollTop};
      e.preventDefault();
    }
  };
  viewport.onpointermove=e=>{
    if(pan && (moved || Math.hypot(pan.x-e.clientX,pan.y-e.clientY)>4)) {
      moved=true;
      viewport.setPointerCapture(e.pointerId);
      viewport.scrollTo(pan.left+pan.x-e.clientX,pan.top+pan.y-e.clientY);
    }
    readout.textContent=e.target.closest("[data-cell]")?.dataset.cell || hint;
  };
  viewport.onpointerup=viewport.onpointercancel=()=>{pan=null;};
  viewport.onpointerleave=()=>{if(!moved) pan=null;readout.textContent=hint;};
  viewport.onlostpointercapture=()=>{pan=null;};
  viewport.onclick=e=>{if(moved && e.detail) e.preventDefault();};
  viewport.onfocusin=e=>{readout.textContent=e.target.closest("[data-cell]")?.dataset.cell || hint;};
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
  const labs = params.get("labs");
  return `<form class="hf-filters">
  <select class="select select-sm" name="labs" aria-label="Lab sessions">
    <option value="">Exclude labs</option>
    <option value="include" ${labs==="include"?"selected":""}>Include labs</option>
    <option value="only" ${labs==="only"?"selected":""}>Labs only</option>
  </select>
  ${Object.entries(fields).map(([k,label])=>{
    const opts = [...d.facets[k]];
    if (params.get(k) && !opts.includes(params.get(k))) opts.push(params.get(k));
    if (k==="build") opts.sort((a,b)=>Number(b)-Number(a));
    return `<select class="select select-sm" name="${k}" aria-label="${label}"><option value="">All ${label.toLowerCase()}</option>${opts.map(v=>`<option value="${esc(v)}" ${params.get(k)===v?"selected":""}>${esc(k==="build"?"#"+v:v.replaceAll("_"," "))}</option>`).join("")}</select>`;
  }).join("")}
  <div class="hf-dates">${["since","until"].map(k=>`<label>${k==="since"?"From":"To"} <input class="input input-sm" aria-label="${k}" name="${k}" type="date" value="${esc(params.get(k)||"")}"></label>`).join("")}
  <a href="#ai?hall=1">Reset</a></div></form>`;
}

const questDate = new Intl.DateTimeFormat("en-US", {dateStyle:"long", timeZone:"UTC"});

function mainQuest(d) {
  const count = d.wins.length;
  const headline = count ? `${num(count)} main quest completion${count===1?"":"s"}`
    : d.measured ? "No main quest completions recorded" : "No measured main quest progress";
  const winners = d.wins.map(p => {
    const date = new Date(p.value+"T00:00:00Z");
    const when = Number.isNaN(date.getTime()) ? "" : ` · <time datetime="${esc(p.value)}">${questDate.format(date)}</time>`;
    return `<div class="hf-winner">${link(p)}${when}</div>`;
  }).join("");
  let note = "";
  if (d.main > 1 && d.main_shared) note = `${num(d.main)} lifetime branches share this achievement.`;
  else if (d.main > 0 && (!count || d.main !== count)) {
    note = `${num(d.main)} lifetime ${d.main===1?"branch has":"branches have"} the main quest complete.`;
  }
  return `<div class="hf-banner">${trophy}<div><small>MAIN QUEST &nbsp; / &nbsp; LIGHT THE DRAGONFIRES</small>
    <h2>${headline}</h2>${winners}${note ? `<em>${note}</em>` : ""}</div></div>`;
}

function overview(d) {
  const day = d.stats["Days Passed"];
  return `<div class="hf-metrics">
    ${tile("Lifetimes",num(d.lives),`${num(d.sessions)} ${d.sessions===1?"session":"sessions"}${d.lab_sessions?` · ${num(d.lab_sessions)} ${d.lab_sessions===1?"lab":"labs"}`:""}<br>${num(d.branches)} ${d.branches===1?"branch":"branches"}`)}
    ${tile("Playtime",hrs(d.play),day==null?"Game days unknown":num(day)+" game days")}
    ${tile("Kills",num(d.kills),num(d.stats["Creatures Killed"])+" creatures · "+num(d.stats["People Killed"])+" people")}
    ${tile("Deaths",num(d.deaths),"All attempts")}
    ${tile("Quests",num(d.measured ? d.completed : null),"Saved completions")}
    ${tile("Gates closed",num(d.stats["Oblivion Gates Shut"]),num(d.stats["Places Discovered"])+" places discovered")}
  </div>
  ${mainQuest(d)}
  <details class="hf-method"><summary>${num(d.measured)} of ${num(d.checkpoints)} sessions with new saves have comparable counters · How totals work</summary>
  Labs are sessions with the lab flag or the word “lab” or “labs” in their ID or label. Exclude labs is the default. Each new game or distinct imported starting save counts as one lifetime. Each saved path at its last checkpoint counts as a branch, including a lifetime with no forks. Retries continue the same branch. Progress is the increase from the loaded save to the last save of each session. Unsaved progress and missing baselines are excluded. Deaths include attempts without a save. Quest totals cover completed base master quests and Umaril the Unfeathered. ${num(d.journals)} branches have readable quest flags. Filters apply to the recording session or the last session on a branch, by UTC start date. Records use each name’s best observation. Survival uses available timing up to the loaded checkpoint. Main quest day is the first session-end save showing the win.</details>`;
}

export function renderHall(root,params) {
  root.innerHTML = `<div class="ai-all hf"><header>${menuButton()}<h1 class="page-title">Hall of Fame</h1><span class="ai-all-sub"></span>
    ${sessionPages("hall")}</header>
    <div class="hf-status" role="status">Reading session history…</div><div class="hf-content"></div></div>`;
  const content = root.querySelector(".hf-content");
  const status = root.querySelector(".hf-status");
  const query = new URLSearchParams(params);
  query.delete("hall");
  query.delete("section");
  const url = "/api/ai/hall?"+query;
  const storageKey = "vibqa:hall:"+url;
  const mapState={zoom:1,left:0,top:0,visits:true,deaths:true};
  let selected = params.get("section")==="exploration"?"Exploration":"Achievements", pending = true, data;
  function show() {
    content.querySelectorAll("[data-section]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.section===selected)));
    const grid=content.querySelector(".hf-grid");
    grid.classList.toggle("hf-explore",selected==="Exploration");
    grid.innerHTML = sections[selected](data);
    content.querySelector(".hf-filters a").href=selected==="Exploration"?"#ai?hall=1&section=exploration":"#ai?hall=1";
    if(selected==="Exploration") bindMap(grid,mapState);
  }
  function paint(result) {
    if (!result) return;
    const {status:s={},report:d} = result;
    pending = !d && !s.error;
    status.textContent = s.error ? "History refresh failed. Retrying automatically." : pending ? "Indexing saved paths… "+(s.total ? num(s.done)+" / "+num(s.total) : "") : "";
    if (!d || data===d) return;
    if (data && JSON.stringify(data) === JSON.stringify(d)) return;
    data=d;
    content.innerHTML = filters(d,params)+(d.sessions ? overview(d)+
      `<div class="hf-tabs">${Object.keys(sections).map(k=>`<button type="button" data-section="${k}">${k}</button>`).join("")}</div><div class="hf-grid"></div>` :
      emptyState("No sessions match","Choose different filters or reset the selection."));
    if(d.sessions) show();
    else if (selected==="Exploration") content.querySelector(".hf-filters a").href="#ai?hall=1&section=exploration";
  }
  root.addEventListener("click",e=>{
    if (e.target.closest("[data-do=menu]")) window.dispatchEvent(new CustomEvent("vibqa:menu"));
    const tab = e.target.closest("[data-section]");
    if (tab) {
      selected=tab.dataset.section;
      if(selected==="Exploration") params.set("section","exploration");
      else params.delete("section");
      history.replaceState(null,"","#ai?"+params);
      show();
    }
  });
  content.addEventListener("change",e=>{
    const form = new FormData(e.target.form);
    const q = new URLSearchParams({hall:1});
    if (selected==="Exploration") q.set("section","exploration");
    for (const [k,v] of form) if(v) q.set(k,v);
    location.hash = "#ai?"+q;
  });
  let cached = lastBodies.get(url);
  if (!cached?.report) {
    try {
      const saved = sessionStorage.getItem(storageKey);
      if (saved) cached = JSON.parse(saved);
    } catch { cached = undefined; }
  }
  if (cached?.report) paint(cached);
  async function tick(){
    try {
      const fresh = await getIfChanged(url);
      if (!root.isConnected) return;
      if (fresh?.report) {
        try { sessionStorage.setItem(storageKey, JSON.stringify(fresh)); } catch { /* quota or privacy mode */ }
      }
      paint(fresh || lastBodies.get(url) || cached);
    } catch { if (!data) status.textContent="Could not load history. Retrying…"; }
  }
  tick().then(()=>poll(root,()=>pending?1800:30000,tick));
}
