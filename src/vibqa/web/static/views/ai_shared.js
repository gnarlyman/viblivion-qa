/** What the AI Sessions views share: conditional polling, pictures that swap without flicker, and vitals. */

import { esc } from "../api.js";

export const RECENT_URL = "/api/ai/sessions?recent=24";
export const ACTIVE_URL = "/api/ai/sessions?recent=0";
const HIDDEN_RETRY_MS = 1500;

// Conditional GET: returns the parsed body, or null when the server answers 304 (nothing new).
const etags = new Map();
export const lastBodies = new Map();
export async function getIfChanged(url) {
  const headers = {};
  const tag = etags.get(url);
  if (tag) headers["If-None-Match"] = tag;
  const res = await fetch(url, { cache: "no-store", headers });
  if (res.status === 304) return null;
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  const body = await res.json();
  const et = res.headers.get("etag");
  if (etags.size > 64) { etags.clear(); lastBodies.clear(); }
  if (et) etags.set(url, et);
  lastBodies.set(url, body);
  return body;
}

/** One request at a time, only while mounted and visible. */
export function poll(root, everyMs, tick) {
  const every = typeof everyMs === "function" ? everyMs : () => everyMs;
  const loop = async () => {
    if (!root.isConnected) return;
    if (document.hidden) { setTimeout(loop, HIDDEN_RETRY_MS); return; }
    const t0 = performance.now();
    try { await tick(); } catch { /* server restarting: try again next tick */ }
    if (!root.isConnected) return;
    setTimeout(loop, Math.max(50, every() - (performance.now() - t0)));
  };
  setTimeout(loop, every());
}

/** Runs `then` once, when `root` leaves the page. */
export function whenGone(root, then) {
  const observer = new MutationObserver(() => {
    if (root.isConnected) return;
    observer.disconnect();
    then();
  });
  observer.observe(root.parentNode, { childList: true });
}

export function thumb(url, w) {
  return url ? `${url}?w=${w}` : "";
}

/** A newer picture simply supersedes one still loading. The shown one stays until its successor is in. */
export function swapImage(img, url) {
  if (!img || !url || img.dataset.want === url) return;
  img.dataset.want = url;
  const pre = new Image();
  pre.onload = () => { if (img.dataset.want === url) img.src = url; };
  pre.src = url;
}

/** Replace only what changed: focus, scrolling and playing pictures elsewhere stay as they are. */
export function setHtml(el, html) {
  if (!el || el.dataset.html === html) return false;
  const open = [...el.querySelectorAll("details[data-key]")].filter((d) => d.open).map((d) => d.dataset.key);
  el.innerHTML = html;
  el.dataset.html = html;
  for (const d of el.querySelectorAll("details[data-key]")) if (open.includes(d.dataset.key)) d.open = true;
  return true;
}

export function setText(el, text) {
  if (el && el.textContent !== text) el.textContent = text;
}

export function duration(ms) {
  if (ms === null || ms === undefined) return "";
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, "0")}s`;
  return m % 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m / 60}h`;
}

export function ago(iso) {
  const at = Date.parse(iso || "");
  if (!Number.isFinite(at)) return "";
  const m = Math.floor((Date.now() - at) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  if (m < 1440) return `${Math.floor(m / 60)} h ago`;
  const d = Math.floor(m / 1440);
  return d === 1 ? "yesterday" : `${d} days ago`;
}

export const sessionHref = (sid) => `#ai?s=${encodeURIComponent(sid)}`;
export const sessionName = (s) => s.label || s.session_id;

// ---- vitals ----
const VITALS = [["hp", "Health"], ["mp", "Magicka"], ["fatigue", "Stamina"]];

export function vitalsHtml(values = {}) {
  return VITALS.map(([key, label]) => {
    const current = values[key], max = values["max_" + key];
    const known = Number.isFinite(current);
    const share = known && Number.isFinite(max) && max > 0 ? Math.min(1, Math.max(0, current / max)) : null;
    const estimate = key === "fatigue" && values.fatigue_estimated ? ". The maximum is estimated from the saved attributes" : "";
    const hint = !known ? "no reading" : share === null ? `${Math.round(current)}, maximum unknown`
      : `${Math.round(current)} of ${Math.round(max)}${estimate}`;
    return `<div class="ai-vital ai-vital-${key}" title="${label} ${hint}">
      <span>${label}</span><strong>${known ? Math.round(current).toLocaleString() : "–"}</strong>
      <div class="ai-meter" aria-hidden="true"><div style="width:${Math.round((share ?? 0) * 100)}%"></div></div>
    </div>`;
  }).join("");
}

/** One stream per visible view feeds every `.ai-vitals[data-vitals-id]` below root, between the polls. */
export function watchVitals(root) {
  let stream, query = "";
  const meters = new Map();
  function paint(sid, values) {
    const el = meters.get(sid);
    if (!el || (values?.revision || 0) < Number(el.dataset.revision || 0)) return;
    el.dataset.revision = values?.revision || 0;
    setHtml(el, vitalsHtml(values));
  }
  function connect() {
    stream?.close();
    if (!query || !root.isConnected || document.hidden) return;
    stream = new EventSource("/api/ai/vitals?" + query);
    stream.onmessage = (event) => {
      for (const [sid, values] of Object.entries(JSON.parse(event.data))) paint(sid, values);
    };
  }
  whenGone(root, () => {
    document.removeEventListener("visibilitychange", connect);
    stream?.close();
  });
  document.addEventListener("visibilitychange", connect);
  return (sessions) => {
    meters.clear();
    for (const el of root.querySelectorAll(".ai-vitals[data-vitals-id]")) meters.set(el.dataset.vitalsId, el);
    for (const s of sessions) paint(s.session_id, s.vitals ?? { hp: s.hp });
    const ids = sessions.filter((s) => s.active && s.vitals).map((s) => s.session_id).sort();
    const next = new URLSearchParams(ids.map((id) => ["sid", id])).toString();
    if (query !== next) { query = next; connect(); }
  };
}

/** The label on a picture: what it shows, and whether it moves. `tone` colours the dot. */
export function chipHtml(text, tone) {
  return `<i class="is-${tone}"></i>${esc(text)}`;
}

/** What a live picture's label says. */
export function liveWords(view) {
  const { state, game } = view;
  if (state === "paused") return ["Paused", "dim"];
  if (state === "live") {
    if (game?.held) return ["Live, AI is thinking", "warn"];
    return [game?.speed > 1 ? `Live, ${game.speed}× speed` : "Live", "live"];
  }
  return state === "connecting" ? ["Connecting", "dim"] : ["Latest picture", "dim"];
}
