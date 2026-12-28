import {esc,fmtRelative,fmtTime} from "../api.js";
import {getIfChanged,lastBodies,poll,sessionHref} from "./ai_shared.js";

const hours = ms => ms == null ? "—" : (ms/3600000).toFixed(1)+" h";
function crashOverview(d) {
  const extra=d.extra||[];
  const label=d.total_crashes===1?"crash":"crashes";
  return `<div class="bs-total"><strong class="${d.total_crashes?"bs-alert":""}">${d.total_crashes} recorded ${label}</strong>
    ${d.latest?`<span>Most recent · ${esc(fmtTime(d.latest))}</span>`:""}</div>` +
    (extra.length ? `<details class="bs-dumps" open>
      <summary>${extra.length} additional ${extra.length===1?"dump":"dumps"} without a matching exit record</summary>
      <p>These count toward the build total. They have no confirmed session duration, so the AI crash rate excludes them.</p>
      ${extra.map(p=>`<div class="bs-dump">
        <span>${esc(fmtTime(p.end))}</span>
        <span>${p.sid?`<a href="${esc(sessionHref(p.sid))}">${esc(p.sid)}</a>`:esc(p.owner)}</span>
        <span class="mono">${esc(p.at||p.code)}</span>
        <span>${esc([p.issue,p.code,p.state].filter(Boolean).join(" · "))}</span>
      </div>`).join("")}
    </details>`:"");
}

function summary(name,d,ai,hasDumps) {
  if (!d.total) return `<section><h3>${name}</h3><p>No finished ${ai?"sessions":"runs"} recorded.</p></section>`;
  const c=d.counts;
  const recent=d.recent[0];
  const href=p=>p.sid?sessionHref(p.sid):"/api/runs/"+p.id;
  const rate=(d.exits*3600000/d.ms*100);
  const exposure=ai?`${hours(d.ms)} played · ${d.timed}/${d.total} timed${d.ms?" · "+rate.toFixed(1)+" crash exits per 100 h":""}`:
    `${d.total} runs · ${((c.clean||0)*100/d.total).toFixed(1)}% passed`;
  return `<section>
    <h3>${name}<span>${exposure}</span></h3>
    <div class="bs-counts"><div><strong>${d.total}</strong>${ai?"Sessions":"Runs"}</div>
    <div><strong>${c.clean||0}</strong>${ai?"Clean exits":"Passed"}</div>
    ${c.kept?`<div><strong>${c.kept}</strong>Kept running</div>`:""}
    <div><strong class="${d.exits?"bs-alert":""}">${d.exits}</strong>Crash exits</div>
    <div><strong>${c.timeout||0}</strong>Timeouts</div>
    ${ai?`<div><strong>${c.forced||0}</strong>Forced</div>`:""}
    <div><strong>${c.other||0}</strong>Other</div></div>
    <div class="bs-last">Last crash exit &nbsp;${recent?`<a href="${esc(href(recent))}" title="${esc(fmtTime(recent.end))}">${esc(fmtRelative(recent.end))} · ${esc(recent.sid||"Run #"+recent.id)}</a>`:"<span>None recorded</span>"}</div>
    <p>${ai ? hours(d.since)+" of clean play" : (d.clean_since ?? "—")+" passing runs"} ${hasDumps?"since the last crash affecting this count":recent?"since the last crash":"on record"}</p>
    ${d.longest?`<p>Longest game without a restart: <a href="${esc(sessionHref(d.longest.sid))}">${hours(d.longest.ms)}</a> · ${d.longest.sessions} ${d.longest.sessions===1?"session":"sessions"} · ${d.longest.loads} ${d.longest.loads===1?"save":"saves"} loaded in it${d.longest.crashed?" · it crashed":""}</p>`:""}
    ${recent?`<details><summary>Crash history · latest ${d.recent.length}</summary>${d.recent.map(p=>`<div class="bs-event">
    <a href="${esc(href(p))}">${esc(p.sid||"Run #"+p.id)}</a> · ${esc(fmtTime(p.end))} · ${esc(p.reason||"")}
    ${p.crashes.map(x=>`<div>${x.code==null?"":("0x"+(x.code>>>0).toString(16).toUpperCase())} ${esc(x.at||"")} ${x.dump?"· dump recorded":""}</div>`).join("")}</div>`).join("")}</details>`:""}
    </section>`;
}

export function renderStability(root, builds, initial) {
  if(!root) return;
  const build=Number(initial)||builds[0].id;
  const options=builds.some(b=>b.id===build)?builds:[{id:build},...builds];
  root.innerHTML=`<div class="bs-head"><h2>Build stability</h2>
    <select aria-label="Track build" class="select select-sm">${options.map(b=>`<option value="${Number(b.id)}" ${build===b.id?"selected":""}>#${Number(b.id)} · ${esc(b.label||b.branch||b.engine_kind||"Archived build")}</option>`).join("")}</select>
    <a href="#ai?hall=1&amp;build=${build}">Hall of Fame ↗</a></div>
    <div class="bs-status" role="status">Reading game exits and crash dumps…</div>
    <div class="bs-overview"></div>
    <div class="bs-grid"></div>
    <details class="bs-note"><summary>How stability is measured</summary>Finished AI sessions and scenario runs are tracked separately. A crash requires a dump or Windows exception exit code. Timeouts, forced quits and other failures are separate. "Kept running" sessions ended, for example by a death, while the game played on for the next session. They count as clean. Crashes include shutdown and retry exits. Exit times use the finish of the affected session or run. Additional dumps use the file timestamp. Each group counts clean results that started after its latest crash exit or any newer additional dump. Simultaneous games contribute separately. Small samples can hide rare crashes.</details>`;
  const picker=root.querySelector("select");
  const box=root.querySelector(".bs-grid");
  const overview=root.querySelector(".bs-overview");
  const status=root.querySelector(".bs-status");
  let pending=true;
  picker.addEventListener("change",()=>{location.hash="#builds?build="+picker.value;});
  const url="/api/builds/"+build+"/stability";
  async function tick() {
    try {
      const {report:d,status:s}=await getIfChanged(url)||lastBodies.get(url);
      pending=!d&&!s.error;
      status.textContent=s.error?"Could not refresh game exits. Retrying…":pending?"Reading game exits and crash dumps… "+(s.total?s.done+" / "+s.total:""):"";
      if (!d) return;
      const open=[...box.querySelectorAll("details")].map(e=>e.open);
      const expanded=overview.querySelector("details")?.open;
      overview.innerHTML=crashOverview(d);
      if(expanded===false && overview.querySelector("details")) overview.querySelector("details").open=false;
      box.innerHTML=summary("AI play",d.ai,true,d.extra.length)+summary("Scenarios",d.runs,false,d.extra.length);
      box.querySelectorAll("details").forEach((e,i)=>{e.open=!!open[i];});
    } catch {status.textContent="Could not load stability. Retrying…";}
  }
  tick().then(()=>poll(root,()=>pending?1300:30000,tick));
}
