/** AI Sessions: watch AI play sessions live (docs/AI_PLAY_DESIGN.md, "Live AI Sessions page").
 *
 * One vitals stream per visible view. Slower metadata polls are conditional (ETag / 304):
 * the overview polls once a second and the selected session four times a second.
 * Images are immutable URLs (browser-cached JPEGs), preloaded before they replace the shown one, and a
 * newer frame simply supersedes one still loading. Nothing here can slow a session or its game. */

import { badge, cardHead, emptyState, esc, fmtRelative, pageHeader, parseHash, showToast, statTile } from "../api.js";

import { prepareVideo, videoControls } from "./ai_video.js";

const LIST_MS = 1000;
const DETAIL_MS = 250;
const FINISHED_MS = 10000;
const HIDDEN_RETRY_MS = 1500;

// Conditional GET: returns the parsed body, or null when the server answers 304 (nothing new).
const etags = new Map();
const lastBodies = new Map();
async function getIfChanged(url) {
  const headers = {};
  const tag = etags.get(url);
  if (tag) headers["If-None-Match"] = tag;
  const res = await fetch(url, { cache: "no-store", headers });
  if (res.status === 304) return null;
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  const body = await res.json();
  const et = res.headers.get("etag");
  if (et) etags.set(url, et);
  lastBodies.set(url, body);
  if (etags.size > 64) { etags.clear(); lastBodies.clear(); }
  return body;
}

const STATE_TONE = {
  playing: "running", booting: "running", starting: "running", admitted: "running", paused: "warn",
  waiting_slot: "queued", stopping: "warn", finished: "ok", lost: "fail",
};
const VERDICT_TONE = { passed: "pass", failed: "fail", refused: "warn", unverified: "warn" };
// AI-340: how a finished run went, from game data. The goal verdict is shown beside it, smaller.
const OUTCOME_TONE = {
  goal_met: "pass", progressed: "ok", died: "fail", stalled: "warn", no_progress: "neutral", error: "fail",
};

// AI-340: the badge already names the outcome; show only what the run did.
function didText(headline) {
  const parts = String(headline || "").split(" · ");
  if (/^(Progressed|No progress|Goal met)$/.test(parts[0])) parts.shift();
  return parts.join(" · ") || "–";
}

function outcomeText(o) {
  return String(o || "").replaceAll("_", " ");
}

function stateBadge(s) {
  if (!s.active && s.outcome) return badge(OUTCOME_TONE[s.outcome] || "neutral", outcomeText(s.outcome));
  if (!s.active && s.verdict) return badge(VERDICT_TONE[s.verdict] || "neutral", s.verdict);
  const label = s.state === "waiting_slot" ? "waiting for slot" : s.state || "unknown";
  return badge(STATE_TONE[s.state] || "neutral", label);
}

function fmtMs(ms) {
  if (ms === null || ms === undefined) return "";
  const s = Math.round(ms / 1000);
  return s >= 60 ? `${Math.floor(s / 60)}m${String(s % 60).padStart(2, "0")}s` : `${s}s`;
}

function timeLimits(s) {
  if (s.unlimited) return "Unlimited";
  const parts = [];
  if (s.wall_limit_s) {
    const elapsed = s.wall_s == null ? "" : `${fmtMs(s.wall_s * 1000)} / `;
    parts.push(`Elapsed ${elapsed}${fmtMs(s.wall_limit_s * 1000)}`);
  }
  if (s.max_active_ms) parts.push(`Play ${fmtMs(s.t_ms ?? 0)} / ${fmtMs(s.max_active_ms)}`);
  return parts.join(" · ");
}

function invText(inv) {
  if (!inv || typeof inv !== "object") return "";
  return Object.entries(inv).map(([k, v]) => `${esc(k)} ${esc(v)}`).join(" · ");
}

function actionText(a) {
  if (!a || typeof a !== "object") return "";
  if (a.type === "plan" && Array.isArray(a.goals)) return a.goals.length
    ? `plan · ${a.goals.length} goal${a.goals.length === 1 ? "" : "s"}` : "clear plan";
  const extra = Object.entries(a).filter(([k]) => k !== "type").map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`);
  return `${a.type}${extra.length ? " " + extra.join(" ") : ""}`;
}

function thumb(url, w) {
  return url ? `${url}?w=${w}` : "";
}

// ---- image swapping without flicker or pile-ups ----
function swapImage(img, url) {
  if (!img || !url || img.dataset.want === url) return;
  img.dataset.want = url;
  const pre = new Image();
  pre.onload = () => { if (img.dataset.want === url) img.src = url; };
  pre.src = url;
}

// The game build a session runs: "build 323" with its label and commit in the tooltip.
function buildBadge(s) {
  if (s.build_id === undefined || s.build_id === null) return "";
  const tip = [s.build_label, s.build_sha].filter(Boolean).join(" · ");
  return `<span class="ai-build mono" title="${esc(tip)}">build ${esc(s.build_id)}</span>`;
}

// Gold carried now, from the session's live status.
function goldBadge(s) {
  if (!Number.isFinite(s.gold)) return "";
  return `<span class="ai-gold-pill mono" title="Gold carried now">${esc(s.gold.toLocaleString())} gold</span>`;
}

const VITALS = [["hp", "Health"], ["mp", "Magicka"], ["fatigue", "Stamina"]];

function vitalsHtml(values = {}) {
  return VITALS.map(([key, label]) => {
    const current = values[key], max = values["max_" + key];
    const known = Number.isFinite(current);
    const pct = known && Number.isFinite(max) && max > 0
      ? Math.round(Math.min(1, Math.max(0, current / max)) * 100) : null;
    const text = pct != null ? pct + "%" : known ? Math.round(current) + " pts" : "—";
    const estimate = key === "fatigue" && values.fatigue_estimated ? " · Maximum estimated from saved attributes" : "";
    const hint = pct != null ? Math.round(current) + " / " + Math.round(max) + estimate
      : known ? "Maximum unavailable" : "No reading";
    return `<div class="ai-vital ai-vital-${key}" title="${label} · ${hint}">
      <span>${label}</span><strong class="mono">${text}</strong>
      <div class="ai-meter" aria-hidden="true"><div style="width:${pct ?? 0}%"></div></div>
    </div>`;
  }).join("");
}

// Keep the meters outside the card body so a metadata refresh can't reset a newer sample.
function watchVitals(root) {
  let stream, query = "";
  const meters = new Map();
  function paint(sid, values) {
    const el = meters.get(sid);
    if (!el || (values?.revision || 0) < Number(el.dataset.revision || 0)) return;
    el.dataset.revision = values?.revision || 0;
    const html = vitalsHtml(values);
    if (el.dataset.html !== html) { el.innerHTML = html; el.dataset.html = html; }
  }
  function connect() {
    stream?.close();
    if (!query || !root.isConnected || document.hidden) return;
    stream = new EventSource("/api/ai/vitals?" + query);
    stream.onmessage = (event) => {
      for (const [sid, values] of Object.entries(JSON.parse(event.data))) paint(sid, values);
    };
  }
  const observer = new MutationObserver(() => {
    if (root.isConnected) return;
    observer.disconnect();
    document.removeEventListener("visibilitychange", connect);
    stream?.close();
  });
  observer.observe(root.parentNode, { childList: true });
  document.addEventListener("visibilitychange", connect);
  return (sessions) => {
    meters.clear();
    for (const el of root.querySelectorAll(".ai-vitals[data-vitals-id]")) meters.set(el.dataset.vitalsId, el);
    for (const s of sessions) paint(s.session_id, s.vitals ?? { hp: s.hp });
    const ids = sessions.filter(s => s.active && s.vitals).map(s => s.session_id).sort();
    const next = new URLSearchParams(ids.map(id => ["sid", id])).toString();
    if (query !== next) { query = next; connect(); }
  };
}

// ---- overview ----
function cardBody(s) {
  const title = s.label || s.session_id;
  const stats = [
    s.turn !== undefined && s.turn !== null ? `turn ${s.turn}${s.max_turns ? "/" + s.max_turns : ""}` : "",
    s.guide_step ? `guide ${s.guide_step}` : "",
    s.t_ms && !s.max_active_ms ? `game ${fmtMs(s.t_ms)}` : "",
    timeLimits(s),
    `Level ${s.level ?? "–"}`,
  ].filter(Boolean);
  const lastLine = s.waiting_reason && s.state === "waiting_slot"
    ? `<div class="ai-card-line is-warn">${esc(s.waiting_reason)}</div>`
    : s.last_action
      ? `<div class="ai-card-line mono">${esc(actionText(s.last_action))}${s.last_outcome ? ` → <b>${esc(s.last_outcome)}</b>` : ""}</div>`
      : "";
  return `
    <div class="live-card-title"><strong class="mono" title="${esc(s.session_id)}">${esc(title)}</strong>${goldBadge(s)}${buildBadge(s)}${stateBadge(s)}</div>
    ${s.location ? `<div class="ai-location">${esc(s.location)}</div>` : ""}
    ${s.priority ? `<div class="ai-priority"><span>Goal</span> ${esc(s.priority)}</div>` : ""}
    <div class="ai-card-line">${esc(s.goal || "")}${s.model ? ` · <span class="mono">${esc(s.model)}</span>` : ""}${s.driver ? ` / <span class="mono">${esc(s.driver)}</span>` : ""}</div>
    ${s.quest ? `<div class="ai-card-line">Quest <b>${esc(s.quest)}</b>${s.inventory ? ` · ${invText(s.inventory)}` : ""}</div>` : ""}
    ${!s.active && s.outcome_headline ? `<div class="ai-card-line">${esc(s.outcome_headline)}</div>` : lastLine}
    <div class="live-card-stats mono">${stats.map((x) => `<span>${esc(x)}</span>`).join("")}<span class="ai-age" data-at="${esc(s.updated_at || "")}">${esc(fmtRelative(s.updated_at))}</span></div>`;
}

function cardHtml(s) {
  return `
    <a class="live-card ai-card" href="#ai?s=${encodeURIComponent(s.session_id)}" data-sid="${esc(s.session_id)}">
      <div class="live-card-media">
        <img class="live-frame hidden" alt="Latest frame of ${esc(s.session_id)}">
        <div class="live-frame is-empty">No frame yet</div>
        <span class="live-chip hidden"><span class="pulse-dot"></span>LIVE</span>
        <span class="live-chip ai-rec-chip hidden"><span class="ai-rec-dot"></span>REC</span>
        <button type="button" class="btn btn-sm ai-watch hidden">Watch live</button>
      </div>
      <div class="ai-vitals" data-vitals-id="${esc(s.session_id)}"></div>
      <div class="live-card-body">${cardBody(s)}</div>
    </a>`;
}

function patchGrid(grid, sessions) {
  // The API is newest-update first. Keep existing previews in place as turns alternate.
  // Append newcomers in ID order so a batch also starts in a predictable order on reload.
  const want = new Set(sessions.map((s) => s.session_id));
  const have = new Map([...grid.querySelectorAll(".ai-card")].map((el) => [el.dataset.sid, el]));
  for (const [sid, el] of have) if (!want.has(sid)) el.remove();
  [...sessions].sort((a, b) => a.session_id.localeCompare(b.session_id)).forEach((s) => {
    let el = have.get(s.session_id);
    if (!el) {
      const t = document.createElement("template");
      t.innerHTML = cardHtml(s).trim();
      el = t.content.firstElementChild;
      grid.append(el);
    }
    const body = el.querySelector(".live-card-body");
    const html = cardBody(s);
    if (body && body.dataset.html !== html) { body.innerHTML = html; body.dataset.html = html; }
    const img = el.querySelector("img.live-frame");
    el.querySelector(".live-chip").classList.toggle("hidden", s.state !== "playing");
    el.querySelector(".ai-rec-chip").classList.toggle("hidden", !s.recording);
    el.querySelector(".ai-watch").classList.toggle("hidden", !s.video);
    el.querySelector(".is-empty").classList.toggle("hidden", !!s.frame);
    img.classList.toggle("hidden", !s.frame);
    if (s.frame) swapImage(img, thumb(s.frame, 320));
  });
}

function recentTable(rows) {
  if (!rows.length) return emptyState("No finished sessions yet");
  return `<div class="table-wrap"><table class="data-table"><thead><tr>
    <th>Session</th><th>Final vitals</th><th>Build</th><th>Location</th><th>Goal</th><th>Model</th><th>Outcome</th><th>What it did</th><th>Goal</th><th>Stop</th><th class="num">Turns</th><th class="num">Level</th><th>Finished</th>
  </tr></thead><tbody>${rows.map((s) => `<tr>
    <td><a class="mono" href="#ai?s=${encodeURIComponent(s.session_id)}">${esc(s.label || s.session_id)}</a></td>
    <td><div class="ai-vitals">${vitalsHtml(s.vitals)}</div></td>
    <td>${buildBadge(s) || "–"}</td>
    <td class="ai-recent-place">${esc(s.location || "–")}</td>
    <td>${esc(s.goal || "")}</td><td class="mono">${esc(s.model || "")}${s.driver ? ` / ${esc(s.driver)}` : ""}</td>
    <td>${stateBadge(s)}</td><td class="ai-recent-did">${esc(didText(s.outcome_headline))}</td>
    <td>${s.verdict ? badge(VERDICT_TONE[s.verdict] || "neutral", s.verdict) : ""}${s.gate ? ` <span class="mono">${esc(s.gate)}</span>` : ""}</td>
    <td class="mono">${esc(s.stop_reason || "")}</td>
    <td class="num mono">${esc(s.model_turns ?? s.turn ?? "")}</td>
    <td class="num mono">${esc(s.level ?? "–")}</td>
    <td>${esc(fmtRelative(s.finished_at || s.updated_at))}</td></tr>`).join("")}</tbody></table></div>`;
}

function headerHtml(data) {
  const sl = data?.slots || {};
  const active = data?.active?.length ?? 0;
  const sub = `Game slots ${sl.in_use ?? "?"} of ${sl.cap ?? 12} in use · ${sl.processes ?? "?"} Oblivion64 running · sweeps reserve ${sl.sweep_reserved ?? 0}`;
  return pageHeader({ title: "AI Sessions", eyebrow: `${active} active`, subtitle: esc(sub),
    actions: '<a class="btn btn-primary" href="#ai?start=1">Start run</a>' });
}

async function renderList(root) {
  root.innerHTML = `
    <div class="ai-head"></div>
    <section class="card"><div class="ai-active-head"></div><div class="live-grid ai-grid"></div></section>
    <section class="card">${cardHead("Recent sessions")}<div class="ai-recent"></div></section>`;
  const head = root.querySelector(".ai-head");
  const activeHead = root.querySelector(".ai-active-head");
  const grid = root.querySelector(".ai-grid");
  const updateVitals = watchVitals(root);
  grid.addEventListener("click", (event) => {
    if (!event.target.closest(".ai-watch")) return;
    event.preventDefault(); // the card itself links to the session without starting the video
    location.hash = `#ai?s=${encodeURIComponent(event.target.closest(".ai-card").dataset.sid)}&live=1`;
  });
  grid.addEventListener("pointerover", (event) => {
    if (event.target.closest(".ai-watch")) prepareVideo(event.target.closest(".ai-card").dataset.sid);
  });
  const recent = root.querySelector(".ai-recent");
  const url = "/api/ai/sessions?recent=24";
  let recentHtml = "";
  const apply = (data) => {
    head.innerHTML = headerHtml(data);
    const n = data.active.length;
    activeHead.innerHTML = cardHead("Active", { meta: `${n} session${n === 1 ? "" : "s"}` });
    if (!n) grid.innerHTML = emptyState("No AI sessions running", "Start a run above or continue from a saved session.");
    else { if (grid.querySelector(".empty-state")) grid.innerHTML = ""; patchGrid(grid, data.active); }
    updateVitals(data.active);
    const r = recentTable(data.recent);
    if (r !== recentHtml) { recent.innerHTML = r; recentHtml = r; }
  };
  const first = await getIfChanged(url);
  apply(first || lastBodies.get(url));
  poll(root, LIST_MS, async () => {
    const data = await getIfChanged(url);
    if (data) apply(data);
    root.querySelectorAll(".ai-age").forEach((el) => { el.textContent = fmtRelative(el.dataset.at); });
  });
}

// ---- one session ----
function sourceLink(source) {
  const label = source?.attribution || source?.file || "Walkthrough source";
  try {
    const url = new URL(source.url);
    if (["http:", "https:"].includes(url.protocol)) {
      return `<a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>`;
    }
  } catch { /* Older sessions may have no citation. */ }
  return source?.attribution || source?.file ? esc(label) : "";
}

function pageOrigin(hint, driver) {
  const origin = {start: "Session start", arrival: "Area entry", speech: "Dialogue or notification match", locked: "Locked door in current area", stuck: "Blocked route", requested: driver === "external" ? "Operator requested" : driver === "mock" ? "Script requested" : "AI requested"}[hint.reason] || "Reference";
  return esc(origin) + (hint.query ? " · “" + esc(hint.query) + "”" : "");
}

function guidancePanel(g, archived, source, previous) {
  const hint = g ? g.hint : archived;
  if (!hint && g?.reference) return `<div class="ai-guide">
    <div class="ai-guide-title"><strong>Walkthrough · on demand</strong><span>Turn ${esc(g.turn)}</span></div>
    <div>No passage sent this turn</div>
    ${previous ? `<div class="ai-cue">Last sent on turn ${esc(previous.turn)} · page ${esc(previous.hint.page)}</div>
    <div>${pageOrigin(previous.hint, previous.driver)}</div>
    <p>${esc(previous.hint.instruction)}</p>` : ""}
    <div class="ai-guide-source">${sourceLink(g.source)}</div>
  </div>`;
  if (!hint) return g ? '<div class="ai-guide">Walkthrough finished · no further hints</div>' : "";
  const timing = g ? `Sent for turn ${esc(g.turn)}` : "After last turn · archived";
  if (hint.page) return `<section class="ai-guide">
    <div class="ai-guide-title"><strong>Guide page ${esc(hint.page)} of ${esc(hint.total)}</strong><span>${timing}</span></div>
    <div class="ai-cue">${pageOrigin(hint, g?.driver)}</div>
    <p>${esc(hint.instruction)}</p>
    <div class="ai-guide-source">${sourceLink(g?.source || source)}</div>
  </section>`;
  const trigger = g?.trigger;
  const when = trigger ? `Observed at sample ${esc(trigger.seq)} · ${esc(trigger.evidence)}`
    : g?.restored ? "Resumed from the saved objective" : g ? "Initial objective" : "";
  return `<section class="ai-guide">
    <div class="ai-guide-title"><strong>Walkthrough · ${esc(hint.step)} of ${esc(hint.total)}</strong>
      <span>${timing}</span></div>
    <progress value="${Number(hint.step) - 1}" max="${Number(hint.total)}" aria-label="Steps passed or skipped"></progress>
    <p>${esc(hint.instruction)}</p>
    ${g?.until ? `<div><b>Advance when</b> ${esc(g.until)}</div>` : ""}
    ${when ? `<div class="ai-cue">${when}</div>` : ""}
    ${trigger?.skipped?.length ? `<div class="ai-skipped">Skipped checks · ${esc(trigger.skipped.join(", "))}</div>` : ""}
    <div class="ai-guide-source">${sourceLink(g?.source || source)}</div>
  </section>`;
}

function hintHistory(ev) {
  const g = ev.guidance;
  const hint = g ? g.hint : ev.after_hint;
  if (!hint) return "";
  if (hint.page) return `<details class="ai-turn-guide">
    <summary>${pageOrigin(hint, g?.driver || (ev.actor === "human" ? "external" : ""))} · page ${esc(hint.page)}/${esc(hint.total)}</summary>
    <div>${esc(hint.instruction)}</div>
    <div class="ai-guide-source">${sourceLink(g?.source)}</div>
  </details>`;
  const change = ev.guide_change;
  return `<details class="ai-turn-guide">
    <summary>${g ? "Hint sent" : "After turn"} · ${esc(hint.step)}/${esc(hint.total)}${change ? ` → ${ev.next_hint ? esc(ev.next_hint.step) : "end"}` : ""}</summary>
    <div>${esc(hint.instruction)}</div>
    ${g?.until ? `<div><b>Advance when</b> ${esc(g.until)}</div>` : ""}
    ${change ? `<div class="ai-cue">Observed at sample ${esc(change.seq)} · ${esc(change.evidence)}</div>` : ""}
    ${ev.next_hint ? `<div><b>Next hint</b> ${esc(ev.next_hint.instruction)}</div>` : ""}
  </details>`;
}

function confidence(value) {
  return Number.isFinite(value) ? `${Math.round(value * 1000) / 10}%` : "";
}

function breadcrumbDetails(hint) {
  const sid = hint.source?.session_id;
  const source = sid ? `<a class="mono" href="#ai?s=${encodeURIComponent(sid)}">${esc(sid)}</a>${
    hint.source.turn == null ? "" : ` · turn ${esc(hint.source.turn)}`}` : "";
  const level = confidence(hint.confidence);
  return `<div>${esc(hint.advice)}</div>
    ${hint.expected ? `<div><b>Expected</b> ${esc(hint.expected)}</div>` : ""}
    ${source ? `<div><b>Source</b> ${source}</div>` : ""}
    ${level ? `<div><b>Confidence</b> ${level}${hint.status ? ` · ${esc(hint.status)}` : ""}</div>` : ""}`;
}

function breadcrumbPanel(hint, review) {
  const changes = Array.isArray(review?.changes) ? review.changes : [];
  return `${hint?.advice ? `<section class="ai-guide ai-breadcrumb">
    <div class="ai-guide-title"><strong>Learned advice</strong><span>Turn ${esc(hint.turn)}</span></div>
    <div class="ai-breadcrumb-info">${breadcrumbDetails(hint)}</div>
  </section>` : ""}${changes.length ? `<details class="ai-guide ai-breadcrumb ai-breadcrumb-review">
    <summary>Breadcrumb review · ${changes.length} ${changes.length === 1 ? "update" : "updates"}</summary>
    ${review.batch_size ? `<div>Confidence across ${esc(review.batch_size)} runs. Evidence below is from this run.</div>` : ""}
    <ul>${changes.map((c) => `<li>${c.shown_turn == null ? "" : `<b>Turn ${esc(c.shown_turn)}</b> `}${c.advice ? `<div>${esc(c.advice)}</div>` : `<span class="mono">${esc(c.id)}</span> · `}${confidence(c.before) || "—"} → ${
      confidence(c.after) || "—"}${c.status ? ` · ${esc(c.status)}` : ""}${c.live_state && c.live_state !== c.outcome ? `<div>Live result was ${esc(c.live_state)}.</div>` : ""}${c.reason ? `<div>${esc(c.reason)}</div>` : ""}</li>`).join("")}</ul>
  </details>` : ""}`;
}

const BREADCRUMB_STATES = {
  followed: "Advice followed",
  verified: "Expected outcome verified",
  failed: "Expected outcome failed",
  ignored: "Advice ignored",
  inconclusive: "Outcome inconclusive",
};

function breadcrumbHistory(ev) {
  const updates = Array.isArray(ev.breadcrumb_events) ? ev.breadcrumb_events : [];
  return `${ev.breadcrumb?.advice ? `<details class="ai-turn-guide ai-turn-breadcrumb">
    <summary>Learned advice shown</summary>
    <div class="ai-breadcrumb-info">${breadcrumbDetails(ev.breadcrumb)}</div>
  </details>` : ""}${updates.map((event) => {
    const state = Object.hasOwn(BREADCRUMB_STATES, event.state) ? BREADCRUMB_STATES[event.state] : "Breadcrumb update";
    const reasonLabel = event.state === "verified" || event.state === "failed" ? "Evidence" : "Reason";
    return `<details class="ai-turn-guide ai-turn-breadcrumb">
      <summary>${state}${event.shown_turn == null ? "" : ` · shown on turn ${esc(event.shown_turn)}`}</summary>
      <div class="ai-breadcrumb-info">${breadcrumbDetails(event)}${event.reason ? `<div><b>${reasonLabel}</b> ${esc(event.reason)}</div>` : ""}</div>
    </details>`;
  }).join("")}`;
}

function goalRow(g) {
  const check = g.personal_check;
  const name = ({healing: "Healing potions", level: "Level", gold: "Gold"})[check?.need] || check?.need;
  const target = check && Number.isFinite(check.minimum)
    ? `<div class="ai-goal-target${check.met === true ? " reached" : ""}">Personal target · ${esc(name)}
         <strong>${esc(check.observed ?? "–")} / ${esc(check.minimum)}</strong>
         ${check.met === true ? " · target met" : ""}${check.source ? ` · ${esc(check.source)}` : ""}
       </div>` : "";
  return `<li><div class="ai-goal-line"><strong>${esc(g.goal)}</strong>
      <span class="ai-difficulty">${esc(g.difficulty)} difficulty</span></div>
    <p><span class="ai-why">When planned</span> ${esc(g.reason)}</p>${target}</li>`;
}

function trackedGoal(g) {
  const progress = Number.isFinite(g.target) ? `<span class="ai-difficulty">${esc(g.have ?? "–")} / ${esc(g.target)}</span>` : "";
  return `<li data-goal="${esc(g.id)}"><div class="ai-goal-line"><strong>${esc(g.goal)}</strong>${progress}</div>
    ${g.state === "done" ? "" : `<p>${esc(g.why || g.how)}</p>`}</li>`;
}

// A preparation campaign: the harness keeps these goals from game data (play/tracker.py).
function updateTrackedGoals(panel, plan) {
  const goals = plan.goals;
  const open = goals.filter(g => g.state !== "done").length;
  panel.querySelector("summary span").textContent = `${goals.length - open} of ${goals.length} done`;
  const groups = [["now", "Working on now"], ["open", "Can do next"], ["later", "Has to wait"], ["done", "Done"]];
  panel.querySelector(".ai-sheet-body").innerHTML = `${groups.map(([horizon, label]) => {
    const rows = goals.filter(g => g.horizon === horizon);
    return rows.length ? `<h4>${label}</h4><ul>${rows.map(trackedGoal).join("")}</ul>` : "";
  }).join("")}<footer>Progress is measured from the game and the last save.</footer>`;
}

function updateGoals(panel, plan, sid) {
  const goals = plan?.goals || [];
  panel.hidden = !goals.length;
  if (!goals.length) return;
  if (plan.tracked) return updateTrackedGoals(panel, plan);
  const from = plan.source_session;
  const origin = from && from !== sid
    ? `Inherited from <a href="#ai?s=${encodeURIComponent(from)}">${esc(from)}</a>`
    : "Set in this session";
  panel.querySelector("summary span").textContent = `${goals.length} goal${goals.length === 1 ? "" : "s"}`;
  const groups = [["short", "Short term"], ["long", "Long term"]].map(([horizon, label]) => {
    const rows = goals.filter(g => g.horizon === horizon);
    return rows.length ? `<h4>${label}</h4><ol>${rows.map(goalRow).join("")}</ol>` : "";
  });
  panel.querySelector(".ai-sheet-body").innerHTML = `${groups.join("")}
    <footer>${origin}${Number.isInteger(plan.model_turn) ? ` · turn ${esc(plan.model_turn)}` : ""}
    <span>Priorities, difficulty and targets are the AI’s estimates.</span></footer>`;
}

function characterSections() {
  return `<div class="ai-character">
    ${[["stats", "Character stats"], ["records", "Guilds & records"]].map(([key, label]) =>
      `<details class="ai-sheet" data-sheet="${key}">
        <summary><strong>${label}</strong><span></span></summary>
        <div class="ai-sheet-body"></div>
      </details>`).join("")}
  </div>`;
}

function sheetRows(title, entries, bonuses = {}) {
  if (!entries.length) return "";
  return `<h4>${esc(title)}</h4><dl class="ai-sheet-grid">${entries.map(([label, value]) =>
    `<div><dt>${esc(label)}</dt><dd>${Number.isFinite(bonuses[label]) ? `<span class="ai-bonus">+${esc(bonuses[label])}</span>` : ""}${esc(typeof value === "number" ? value.toLocaleString() : value)}</dd></div>`
  ).join("")}</dl>`;
}

function characterStats(c) {
  const majors = new Set(c.major_skills || []);
  const skills = Object.entries(c.skills || {});
  const identity = [c.name, c.race, c.class_name, c.specialization && `${c.specialization} specialization`].filter(Boolean);
  const progress = c.skill_advance_count;
  const bonuses = c.bonuses || {};
  return `${identity.length ? `<div class="ai-sheet-identity">${identity.map(esc).join(" · ")}</div>` : ""}
    ${progress != null ? `<div class="ai-level-progress">
      <span>${c.ready_to_level_up ? "Ready to level up" : "Major skill increases"}</span>
      <b>${esc(progress)} / 10</b><progress value="${esc(progress)}" max="10" aria-label="Major skill increases"></progress>
    </div>` : ""}
    ${c.gold != null ? `<div class="ai-gold">Gold <b>${esc(c.gold.toLocaleString())}</b></div>` : ""}
    ${sheetRows("Attributes", Object.entries(c.attributes || {}), bonuses)}
    ${Object.keys(bonuses).length ? `<p><span class="ai-bonus">+ bonus</span>Estimated gain if chosen at level-up</p>` : ""}
    ${majors.size ? sheetRows("Major skills", skills.filter(([name]) => majors.has(name))) : ""}
    ${sheetRows(majors.size ? "Minor skills" : "Skills", skills.filter(([name]) => !majors.has(name)))}`;
}

function characterRecords(c) {
  const guilds = c.guilds || [];
  const records = Object.entries(c.records || {});
  const combat = [], training = [], exploration = [];
  for (const entry of records) {
    if (/Killed|Bounty|Murder|Stolen|Pickpocket|Assault|Trespass|Jail|Fame|Infamy/i.test(entry[0])) combat.push(entry);
    else if (/Skill|Training|Potions|Ingredients|Books|Souls|Lock/i.test(entry[0])) training.push(entry);
    else exploration.push(entry);
  }
  return `<h4>Guild ranks</h4>
    ${guilds.length ? `<dl class="ai-guilds">${guilds.map(g =>
      `<div><dt>${esc(g.name)}</dt><dd>${esc(g.title || `Rank ${g.rank}`)}</dd></div>`
    ).join("")}</dl>` : "<p>No recorded guild ranks.</p>"}
    ${records.length ? sheetRows("Combat & crime", combat) + sheetRows("Training & crafts", training)
      + sheetRows("Exploration & daily life", exploration) : "<p>General records are unavailable for this save.</p>"}`;
}

function updateCharacter(container, c) {
  // Keep the native disclosure elements mounted. Polls and new saves must not steal focus or close them.
  const info = c ? [c.name, c.class_name].filter(Boolean).join(" · ") : "";
  const count = c?.guilds?.length ?? 0;
  const caption = c ? `<footer>Last save · ${esc(c.location || c.node_id)}
    <span class="mono">${esc(c.node_id)}</span></footer>` : "";
  for (const panel of container.querySelectorAll("details")) {
    const stats = panel.dataset.sheet === "stats";
    panel.querySelector("summary span").textContent = stats ? info : count ? `${count} membership${count === 1 ? "" : "s"}` : "";
    panel.querySelector(".ai-sheet-body").innerHTML = c
      ? (stats ? characterStats(c) : characterRecords(c)) + caption
      : "<p>No character save available for this session yet.</p>";
  }
}

function gearDurability(pct) {
  if (!Number.isFinite(pct)) return '<dd class="muted" title="No matching durability reading at the last save">—</dd>';
  const tone = pct < 25 ? "coral" : pct < 75 ? "amber" : "emerald";
  return `<dd class="ai-durability mono" style="--meter:var(--${tone})">
    ${pct}%<div class="ai-meter" aria-hidden="true"><div style="width:${Math.min(100, pct)}%"></div></div>
  </dd>`;
}

function obsPanel(o) {
  if (!o) return "";
  const rows = [];
  if (o.quest?.name) rows.push(["Quest", `<b>${esc(o.quest.name)}</b><div class="ai-journal">${esc(o.quest.journal || "")}</div>`]);
  if (o.target) rows.push(["Target", `${esc(o.target.name || "")}${o.target.dead === true ? " · dead" : o.target.dead === false ? " · alive" : ""} <span class="mono">${esc(o.target.ref || "")}</span>`]);
  if (o.recent_areas?.length) rows.push(["Route", esc(o.recent_areas.join(" → "))]);
  if (o.stalled) rows.push(["Stall", esc(o.stalled)]);
  if (o.hud?.length) rows.push(["HUD", esc(o.hud.join(" · "))]);
  if (o.compass?.length) rows.push(["Compass", o.compass.map((m) => `<span class="mono">#${m.marker} ${m.bearing_deg}°${m.through_door ? " door" : ""}</span>`).join(" ")]);
  if (o.carry_weight != null) rows.push(["Carry", `${esc(o.carry_weight)}${o.carry_capacity ? " / " + esc(o.carry_capacity) : ""}`]);
  if (o.body) rows.push(["Body", Object.entries(o.body).map(([k, v]) => `<span class="mono">${esc(k)}=${esc(v)}</span>`).join(" ")]);
  if (o.cell) rows.push(["Place", `${esc(o.place || "")} <span class="mono">${esc(o.cell)}${o.interior ? " interior" : ""} ${o.pos ? o.pos.map((x) => Math.round(x)).join(", ") : ""}</span>`]);
  if (o.menu) rows.push(["Menu", `<b>${esc(o.menu.kind)}</b>${(o.menu.options || []).map((op) => `<div class="mono">[${op.i}] ${esc(op.label)}${op.equipped ? " · equipped" : ""}</div>`).join("")}`]);
  return `<dl class="ai-obs">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>`;
}

function eventRow(ev) {
  return `<tr data-turn="${esc(ev.model_turn)}">
    <td class="num mono">${esc(ev.model_turn)}</td>
    <td>${ev.frame_url ? `<img class="ai-ev-thumb" loading="lazy" src="${esc(ev.frame_url)}" alt="">` : ""}</td>
    <td class="mono">${esc(actionText(ev.action))}</td>
    <td><b>${esc(ev.outcome || "")}</b></td>
    <td>${hintHistory(ev)}${breadcrumbHistory(ev)}${ev.care ? `<div class="ai-heard">Recovery · ${esc(ev.care.hp_before)} → ${esc(ev.care.hp_after)} HP · ${esc(ev.care.outcome)}</div>` : ""}${esc(ev.why || "")}${ev.heard ? `<div class="ai-heard">“${ev.heard.map(esc).join("” “")}”</div>` : ""}${ev.note ? `<div class="ai-note">note: ${esc(ev.note)}</div>` : ""}</td>
    <td class="num mono">${ev.hp !== undefined ? Math.round(ev.hp) : ""}</td>
    <td class="mono">${ev.inventory ? invText(ev.inventory) : ""}</td>
  </tr>`;
}

async function renderDetail(root, sid, autoplay) {
  root.innerHTML = `<div class="ai-detail-head"></div>
    <div class="ai-detail">
      <section class="card ai-view"><div class="ai-vitals" data-vitals-id="${esc(sid)}"></div><div class="ai-view-media"><img class="ai-live" alt="Latest frame"><video playsinline muted></video><span class="live-chip"><span class="pulse-dot"></span>LIVE</span></div><div class="ai-video-bar"></div><div class="ai-view-meta mono"></div></section>
      <section class="card ai-side"><div class="ai-stats"></div>
        <details class="ai-sheet ai-equipment" hidden open>
          <summary><strong>Equipped Gear</strong><span></span></summary>
          <div class="ai-sheet-body"></div>
        </details>${characterSections()}
        <details class="ai-sheet ai-goals" hidden open>
          <summary><strong>AI goals</strong><span></span></summary>
          <div class="ai-sheet-body"></div>
        </details>
        <details class="ai-sheet ai-situation" hidden open>
          <summary><strong>Situation Model</strong><span></span></summary>
          <div class="ai-sheet-body"></div>
        </details>
        <div class="ai-guidance" hidden></div><div class="ai-breadcrumbs" hidden></div><div class="ai-obs-wrap"></div></section>
    </div>
    <section class="card">${cardHead("Turns", { sub: "newest first" })}
      <div class="table-wrap"><table class="data-table ai-events"><thead><tr><th class="num">#</th><th></th><th>Action</th><th>Outcome</th><th>Why</th><th class="num">HP</th><th>Items</th></tr></thead><tbody></tbody></table></div>
    </section>`;
  const head = root.querySelector(".ai-detail-head");
  let stopping = false;
  head.addEventListener("click", async (event) => {
    const button = event.target.closest(".ai-stop");
    if (!button || stopping || !confirm(`Stop ${sid}? Saved checkpoints will be kept.`)) return;
    stopping = button.disabled = true;
    button.textContent = "Stopping…";
    try {
      const { playRequest } = await import("./ai_start.js");
      await playRequest(`/api/ai/sessions/${encodeURIComponent(sid)}/stop`, {});
    } catch (err) {
      stopping = button.disabled = false;
      button.textContent = "Stop run";
      showToast(err.message, "error");
    }
  });
  const img = root.querySelector(".ai-live");
  const video = videoControls(root, sid, autoplay); // connects before the first answer is in
  const updateVitals = watchVitals(root);
  const meta = root.querySelector(".ai-view-meta");
  const stats = root.querySelector(".ai-stats");
  const equipmentEl = root.querySelector(".ai-equipment");
  const character = root.querySelector(".ai-character");
  const goals = root.querySelector(".ai-goals");
  const situationEl = root.querySelector(".ai-situation");
  let planKey;
  let equipmentKey;
  let characterKey;
  let situationKey;
  const obs = root.querySelector(".ai-obs-wrap");
  const tbody = root.querySelector(".ai-events tbody");
  let since = -1;
  let headHtml = "";
  let obsHtml = "";
  let statsHtml = "";
  const guide = root.querySelector(".ai-guidance");
  const breadcrumbs = root.querySelector(".ai-breadcrumbs");
  let guideHtml = "";
  let breadcrumbHtml = "";
  let previousPassage;
  const apply = (d) => {
    const s = d.session;
    updateVitals([s]);
    const h = pageHeader({
      eyebrow: ["AI Sessions", s.location || d.observation?.place].filter(Boolean).join(" · "),
      title: s.label || s.session_id,
      subtitle: `${esc(d.goal_text || "")}`,
      actions: `${d.decision_mode && d.decision_mode !== "classic" ? badge("info", d.decision_mode) + " " : ""}${goldBadge(s)} ${buildBadge(s)} ${stateBadge(s)} <a class="btn" href="#ai">All sessions</a>
        ${d.timeline_url ? `<a class="btn" href="${esc(d.timeline_url)}" target="_blank" rel="noopener">Timeline</a>` : ""}
        ${s.active ? `<button class="btn btn-danger-ghost ai-stop" ${stopping ? "disabled" : ""}>${stopping ? "Stopping…" : "Stop run"}</button>` : ""}
        ${s.checkpoint_id && s.campaign ? `<a class="btn btn-primary" href="#ai?start=1&from=${encodeURIComponent(s.checkpoint_id)}">Continue from save</a>` : ""}`,
    });
    if (h !== headHtml) { head.innerHTML = h; headHtml = h; }
    video.sync(s, d.recordings);
    if (s.frame && !video.live()) swapImage(img, thumb(s.frame, 640)); // the video shows more than the stills
    meta.textContent = [s.mode, `turn ${s.turn ?? ""}`, s.max_active_ms ? "" : `game ${fmtMs(s.t_ms)}`,
      timeLimits(s), `updated ${fmtRelative(s.updated_at)}`].filter(Boolean).join(" · ");
    const sh = `<div class="stat-row">${[
      `<div class="ai-location ai-location-now"><span class="stat-label">Location</span><strong>${esc(s.location || d.observation?.place || "–")}</strong></div>`,
      statTile("Turn", esc(s.turn ?? "–"), s.max_turns ? `of ${esc(s.max_turns)}` : ""),
      statTile("Gold", Number.isFinite(s.gold) ? `<span class="ai-gold-value">${esc(s.gold.toLocaleString())}</span>` : "\u2013", "carried now"),
      statTile("Level", esc(s.level ?? "–"), d.character?.ready_to_level_up ? "Ready to level up" : ""),
      statTile("Model", `<span style="font-size:13px">${esc(s.model || "")}</span>`, esc(s.driver || "")),
      statTile("Build", esc(s.build_id ?? "–"), esc([s.build_label, s.build_sha].filter(Boolean).join(" · "))),
    ].join("")}</div>${s.inventory ? `<div class="ai-card-line">${invText(s.inventory)}</div>` : ""}${
      d.verdict ? `<div class="ai-card-line">Outcome ${stateBadge(s)} ${esc(didText(s.outcome_headline) || d.verdict.stop_reason || "")}</div><div class="ai-card-line">Goal ${s.verdict ? badge(VERDICT_TONE[s.verdict] || "neutral", s.verdict) : "–"} ${esc(d.verdict.stop_reason || "")}${s.gate ? ` · gate ${esc(s.gate)}` : ""}</div>` : ""}${
      d.breadcrumb_batch ? `<div class="ai-card-line">Breadcrumbs · ${esc(d.breadcrumb_batch.available)} available · batch <span class="mono">${esc(String(d.breadcrumb_batch.sha256).slice(0, 8))}</span></div>` : ""}${
      s.waiting_reason ? `<div class="ai-card-line is-warn">${esc(s.waiting_reason)}</div>` : ""}`;
    if (sh !== statsHtml) { stats.innerHTML = sh; statsHtml = sh; }
    const eqJson = JSON.stringify([d.equipment, d.character?.node_id]);
    if (eqJson !== equipmentKey) {
      equipmentKey = eqJson;
      if (!d.equipment) {
        equipmentEl.hidden = true;
      } else {
        equipmentEl.hidden = false;
        const eq = d.equipment;
        const wNames = (eq.weapons || []).map((w) => w.name).join(", ") || "Unarmed";
        equipmentEl.querySelector("summary span").textContent = [
          wNames,
          `${eq.heavy_count ?? 0}\u00a0Heavy\u00a0/\u00a0${eq.light_count ?? 0}\u00a0Light`,
          `${eq.base_armor_total ?? 0}\u00a0base\u00a0AR`,
          eq.turn != null ? `live\u00a0T${eq.turn}` : "live",
        ].join(" · ");
        const wRows = (eq.weapons || []).map((w) =>
          `<div><dt><strong>${esc(w.name)}</strong> <span class="mono">${esc(w.skill)} · dmg ${esc(w.damage)} · spd ${esc(w.speed)}${w.two_handed ? " · 2H" : ""}</span></dt>${gearDurability(w.durability_pct)}</div>`
        ).join("");
        const aRows = (eq.armor || []).map((a) => {
          const kindTone = a.kind === "Heavy" ? "info" : "warn";
          const slotStr = (a.slots || []).join("/");
          return `<div><dt>${badge(kindTone, a.kind)} <strong>${esc(a.name)}</strong> <span class="mono">${esc(slotStr)} · AR ${esc(a.base_armor)}</span></dt>${gearDurability(a.durability_pct)}</div>`;
        }).join("");
        const oRows = (eq.other || []).length
          ? `<p>Other · ${eq.other.map((o) => esc(o.name)).join(", ")}</p>`
          : "";
        const saved = d.character?.turn != null ? `save T${esc(d.character.turn)}` : "unavailable";
        equipmentEl.querySelector(".ai-sheet-body").innerHTML = `
          <h4>Weapons ${wRows || aRows ? `<span title="${esc(d.character?.node_id || "")}">Durability · ${saved}</span>` : ""}</h4>
          ${wRows ? `<dl>${wRows}</dl>` : "<p>Unarmed</p>"}
          <h4>Armor</h4>
          ${aRows ? `<dl>${aRows}</dl>` : "<p>No armor equipped</p>"}
          ${oRows}`;
      }
    }
    const plan = JSON.stringify(d.plan || null);
    if (plan !== planKey) {
      updateGoals(goals, d.plan, s.session_id);
      planKey = plan;
    }
    const checkpoint = d.character?.node_id ?? null;
    if (checkpoint !== characterKey) {
      updateCharacter(character, d.character);
      characterKey = checkpoint;
    }
    // Older servers pass the event fields through even before they expose live status hints.
    const latest = d.events?.at(-1);
    if (d.guidance || latest || d.observation?.walkthrough) {
      const current = d.guidance || latest?.guidance;
      for (const ev of d.events || []) {
        if (ev.guidance?.hint?.page) previousPassage = {driver: s.driver, ...ev.guidance};
      }
      if (current?.hint?.page) previousPassage = {driver: s.driver, ...current};
      const html = guidancePanel(current && {driver: s.driver, ...current}, d.observation?.walkthrough || latest?.after_hint, d.guide_source, previousPassage);
      if (html !== guideHtml) { guide.innerHTML = html; guide.hidden = !html; guideHtml = html; }
    }
    const bh = breadcrumbPanel(d.breadcrumb, d.breadcrumbs_review);
    if (bh !== breadcrumbHtml) { breadcrumbs.innerHTML = bh; breadcrumbs.hidden = !bh; breadcrumbHtml = bh; }
    const sitJson = JSON.stringify(d.situation || null);
    if (sitJson !== situationKey) {
      situationKey = sitJson;
      if (!d.situation) {
        situationEl.hidden = true;
      } else {
        situationEl.hidden = false;
        const sit = d.situation;
        const b = sit.belief || {};
        const f = sit.forecast || {};
        const ex = f.exchange || {};
        const geom = b.combat_geometry || {};
        const sumSpan = situationEl.querySelector("summary span");
        sumSpan.textContent = [
          ex.recommendation ? `rec: ${ex.recommendation}` : "",
          b.revision != null ? `rev ${b.revision}` : "",
          sit.anomaly_count ? `${sit.anomaly_count} anomalies` : "0 anomalies",
        ].filter(Boolean).join(" · ");
        const hostiles = (b.hostiles || []).map(h =>
          `<li><strong>${esc(h.name)}</strong> (${esc(h.dist)}u, ${esc(h.bearing_deg)}°, dz ${esc(h.dz)}) · ${esc(h.intent)}${h.closing_ups ? ` · closing ${esc(h.closing_ups)} u/s` : ""}${h.threat ? ` · DPS ${esc(h.threat.expected_dps)}` : ""}</li>`
        ).join("");
        const spots = (b.tactical_spots || []).map(p =>
          `<li><span class="mono">${esc(p.id)}</span> ${esc(p.label)} · funnel≤${esc(p.funnel_cap)} · LOS ${p.los_broken ? "broken" : "open"} · score ${esc(p.score)}</li>`
        ).join("");
        const cards = (f.cards || []).map(c => `<span class="mono">${esc(c)}</span>`).join(", ");
        const anoms = (sit.anomalies || []).map(a =>
          `<li class="text-danger"><strong>${esc(a.kind)}</strong>: ${esc(a.detail)}</li>`
        ).join("");
        const reflexLine = sit.reflex ? `<div class="ai-card-line">Reflex · ${sit.reflex.continue_reflex ? "continued" : "aborted"} (<span class="mono">${esc(sit.reflex.reason)}</span>)</div>` : "";
        situationEl.querySelector(".ai-sheet-body").innerHTML = `
          <div class="ai-card-line">Exchange · <strong>${esc(ex.recommendation || "–")}</strong> · margin ${esc(ex.survival_margin ?? "–")} · TTK ${esc(ex.ttk_p50_s ?? "–")}s · TTD<sub>p10</sub> ${esc(ex.ttd_p10_s ?? "–")}s · P(death 10s) ${esc(ex.p_death_10s ?? "–")}</div>
          <div class="ai-card-line">Geometry · ${esc(geom.live_hostiles ?? 0)} live hostiles (${esc(geom.in_reach_now ?? 0)} in reach, ${esc(geom.in_reach_2s ?? 0)} in 2s) · spread ${esc(geom.surround_spread_deg ?? 0)}°</div>
          ${cards ? `<div class="ai-card-line">Active cards · ${cards}</div>` : ""}
          ${reflexLine}
          ${hostiles ? `<div class="ai-card-line"><strong>Tracked hostiles</strong><ul>${hostiles}</ul></div>` : ""}
          ${spots ? `<div class="ai-card-line"><strong>Tactical spots</strong><ul>${spots}</ul></div>` : ""}
          ${anoms ? `<div class="ai-card-line"><strong>QA Anomalies</strong><ul>${anoms}</ul></div>` : ""}`;
      }
    }
    const oh = obsPanel(d.observation);
    if (oh !== obsHtml) { obs.innerHTML = oh; obsHtml = oh; }
    if (since < 0 && !d.events?.length && !tbody.rows.length) {
      tbody.innerHTML = `<tr class="ai-empty"><td colspan="7" class="muted">${
        s.active ? "Waiting for the first model turn…" : "No turn log for this session (it predates events.jsonl)."}</td></tr>`;
    }
    if (d.events?.length) {
      const fresh = d.events.filter((e) => Number(e.model_turn) > since);
      if (fresh.length) {
        tbody.querySelector(".ai-empty")?.remove();
        tbody.insertAdjacentHTML("afterbegin", fresh.slice().reverse().map(eventRow).join(""));
        since = Math.max(since, ...fresh.map((e) => Number(e.model_turn)));
        while (tbody.rows.length > 300) tbody.deleteRow(tbody.rows.length - 1);
      }
    }
  };
  const url = () => `/api/ai/sessions/${encodeURIComponent(sid)}?since=${since}&limit=${since < 0 ? 120 : 40}`;
  const first = (await getIfChanged(url())) || lastBodies.get(url());
  if (first) apply(first);
  // A finished session no longer changes: check it rarely (it could only be re-run under the same id).
  let live = first?.session?.active !== false;
  poll(root, () => (live ? DETAIL_MS : FINISHED_MS), async () => {
    const d = await getIfChanged(url());
    if (d) { apply(d); live = d.session?.active !== false; }
  });
}

// ---- polling: one request at a time, only while mounted and visible ----
function poll(root, everyMs, tick) {
  const loop = async () => {
    if (!root.isConnected) return;
    if (document.hidden) { setTimeout(loop, HIDDEN_RETRY_MS); return; }
    const t0 = performance.now();
    try { await tick(); } catch { /* server restarting: try again next tick */ }
    if (!root.isConnected) return;
    const ms = typeof everyMs === "function" ? everyMs() : everyMs;
    setTimeout(loop, Math.max(50, ms - (performance.now() - t0)));
  };
  setTimeout(loop, typeof everyMs === "function" ? everyMs() : everyMs);
}

export async function renderAi(root) {
  const { params } = parseHash();
  if (params.get("start")) {
    const { renderStart } = await import("./ai_start.js");
    return renderStart(root, params.get("from"));
  }
  const sid = params?.s || params?.get?.("s");
  if (sid) return renderDetail(root, sid, params.get("live") === "1");
  return renderList(root);
}
