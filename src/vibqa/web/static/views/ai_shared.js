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
  return url ? `${url}${url.includes("?") ? "&" : "?"}w=${w}` : "";
}

/** A newer picture simply supersedes one still loading. The shown one stays until its successor is in. */
export function swapImage(img, url) {
  if (!img || !url || img.dataset.want === url) return;
  img.dataset.want = url;
  const pre = new Image();
  pre.onload = () => { if (img.dataset.want === url) img.src = pre.getAttribute("src"); };
  pre.onerror = () => { if (img.dataset.want === url) askAgain(pre); };
  pre.src = url;
}

/** A picture that did not come is asked for again a few times: it may still be in the making (AI-640). */
export function askAgain(img) {
  const n = Number(img.dataset.again || 0) + 1;
  if (n > 5) return;
  img.dataset.again = n;
  const url = new URL(img.src);
  url.searchParams.set("again", n);
  setTimeout(() => { img.src = url.pathname + url.search; }, 500 * 2 ** n);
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

// ---- calls of the decision model ----
export const PURPOSES = {
  choice: "Choosing the next move", picture: "Checking the picture for faults", dropped: "Answers that came too late",
  soak: "Old rt-play mode", test: "Tests outside a session",
};
export const count = (n) => Number(n || 0).toLocaleString();
/** Decision calls cost hundredths of a cent. */
export const money = (usd) => (usd ? `$${usd < 0.1 ? usd.toFixed(3) : usd.toFixed(2)}` : "$0");
export const pace = (c) => (c?.per_minute == null ? "" : `${c.per_minute < 10 ? c.per_minute : Math.round(c.per_minute)} a minute`);

export function sessionPages(current) {
  const pages = [["", "Live sessions"], ["all", "All sessions"], ["recordings", "Recordings"], ["hall", "Hall of Fame"], ["soak", "Engine stability"]];
  return `<nav class="ai-pages" aria-label="AI sessions">${pages.map(([key, label]) =>
    `<a href="#ai${key ? `?${key}=1` : ""}"${key === current ? ' aria-current="page"' : ""}>${label}</a>`
  ).join("")}</nav>`;
}

export const recordingHref = name => `#ai?recordings=1&clip=${encodeURIComponent(name)}`;

export const sessionHref = (sid) => `#ai?s=${encodeURIComponent(sid)}`;
/** Which way of playing it is: with a character, `rt-play` looks like the other modes. */
export const playingWords = (s) => (s.soak ? "60 Hz Live" : s.decision_mode === "rt-play" ? "Playing in rt-play" : "Playing");
export const runName = (s) => s.label || s.session_id;
export const sessionName = (s) => s.character_name?.trim() || runName(s);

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

/** The level in gold, and the name to the right of it. Neither is known before the first save. */
export function characterHtml(level, name, words = `Level ${level}`) {
  return `${Number.isFinite(level) ? `<i class="tone-text-gold ai-level" title="${esc(words)}" aria-label="${esc(words)}">${esc(level)}</i> ` : ""}${
    name ? `<b>${esc(name)}</b>` : ""}`;
}

export const titled = (key) => key.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());

/** The character's alignment, which it keeps for life. Older sessions have none. */
export function compassHtml(key) {
  return key ? ` <em class="ai-compass" title="Moral compass: it decides which quests the character takes and when it may steal">${esc(titled(key))}</em>` : "";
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
