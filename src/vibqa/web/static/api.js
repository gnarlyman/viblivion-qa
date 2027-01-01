/** Shared HTTP, SSE, formatting, run-settings and UI component helpers for the viblivion-qa WebUI. */

import { recordApiMetric } from "./perf_telemetry.js";

// ---------------------------------------------------------------------------
// HTTP
// ---------------------------------------------------------------------------

export function esc(value) {
  const s = value === null || value === undefined ? "" : String(value);
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

// Identical GETs issued while one is still in flight share that request (the status bar, the
// page and SSE-triggered refreshes often ask for the same URL at once). Each caller still gets
// its own parsed object, so callers may mutate what they receive.
const inflightGets = new Map();

async function requestJson(url, options) {
  const start = performance.now();
  let status = 0, bytes = 0, headers_ms = null, server_ms = null, parseStart;
  try {
    const res = await fetch(url, options);
    headers_ms = performance.now() - start;
    status = res.status;
    const match = res.headers.get("Server-Timing")?.match(/\bapp;dur=([\d.]+)/);
    if (match) server_ms = Number(match[1]);
    const data = await res.arrayBuffer();
    bytes = data.byteLength;
    const text = new TextDecoder().decode(data);
    if (!res.ok) throw new Error(`${status} ${res.statusText}: ${text}`);
    parseStart = performance.now();
    return { text, value: JSON.parse(text) };
  } finally {
    const end = performance.now();
    recordApiMetric({ url, method: options.method || "GET", status, bytes, headers_ms, server_ms,
      total_ms: end - start, json_parse_ms: parseStart == null ? 0 : end - parseStart });
  }
}

export async function apiGet(url) {
  const pending = inflightGets.get(url);
  if (pending) return JSON.parse((await pending).text);
  const request = requestJson(url, { cache: "no-store" }).finally(() => inflightGets.delete(url));
  inflightGets.set(url, request);
  return (await request).value;
}

export async function apiPost(url, body = {}) {
  const result = await requestJson(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return result.value;
}

// ---------------------------------------------------------------------------
// Status vocabulary: one label + one tone per status, used by every badge.
// ---------------------------------------------------------------------------

const HUMAN_LABELS = {
  CLEAN_MATCH: "Clean match",
  NEAR_MATCH: "Near match",
  PARTIAL_MATCH: "Partial match",
  DIVERGED: "Diverged",
  "STATE/SYSTEM FAILURE": "State / system fail",
  LOCALIZED_DIFF: "Localized diff",
  TIMING_DRIFT: "Timing drift",
  VISUAL_REGRESSION: "Visual regression",
  MATCH: "Match",
  INTENTIONAL: "Intentional",
  KNOWN_BUG: "Known bug",
  NEW_DIFF: "Unclassified",
  REGRESSION: "Regression",
  UNDIFFED: "Pending diff",
  LEGACY: "Legacy",
  IDENTICAL: "Identical",
  IMPROVED_VS_RETAIL: "Improved vs Retail",
  REGRESSED_VS_RETAIL: "Regressed vs Retail",
  CRASH_FIXED: "Crash fixed",
  NEW_CRASH: "New crash",
  BOTH_FAILED: "Both failed",
  MISSING_RUNS: "Missing runs",
  CHANGED: "Changed",
  confirmed: "Confirmed",
  unconfirmed: "Unconfirmed",
  needs_work: "Needs work",
  invalid: "Invalid",
  ok: "OK",
  pass: "Pass",
  fail: "Fail",
  warn: "Warn",
  running: "Running",
  queued: "Queued",
  done: "Done",
  failed: "Failed",
  cancelled: "Cancelled",
  ready: "Ready",
};

const TONES = {
  success: [
    "ok", "pass", "match", "clean_match", "confirmed", "done", "ready", "success", "completed", "healthy",
    "identical", "improved_vs_retail", "crash_fixed",
  ],
  info: ["near_match", "intentional", "info", "legacy", "changed"],
  warning: [
    "partial_match", "localized_diff", "timing_drift", "known_bug", "warn", "warning", "needs_work",
    "unconfirmed", "stale", "building", "moved", "extra", "missing_runs",
  ],
  review: ["new_diff", "diff"],
  danger: [
    "diverged", "state_system_failure", "visual_regression", "regression", "fail", "failed", "error",
    "invalid", "missing", "uncomparable", "regressed_vs_retail", "new_crash", "both_failed",
  ],
  live: ["running", "queued", "undiffed", "pending", "live"],
};
const TONE_BY_STATUS = new Map();
for (const [tone, keys] of Object.entries(TONES)) {
  for (const k of keys) TONE_BY_STATUS.set(k, tone);
}

function normStatus(status) {
  return String(status || "")
    .toLowerCase()
    .replaceAll("/", "_")
    .replaceAll(" ", "_");
}

export function toneFor(status) {
  return TONE_BY_STATUS.get(normStatus(status)) || "neutral";
}

export function humanizeStatus(status) {
  if (!status) return "—";
  const s = String(status);
  if (HUMAN_LABELS[s]) return HUMAN_LABELS[s];
  const lower = s.replaceAll("_", " ").toLowerCase();
  return lower.charAt(0).toUpperCase() + lower.slice(1);
}

/** Status badge. Tone comes from the status; label defaults to its human form. */
export function badge(status, label = null, extraClass = "") {
  const text = label !== null && label !== undefined ? String(label) : humanizeStatus(status);
  return `<span class="badge tone-${toneFor(status)} ${esc(extraClass)}">${esc(text)}</span>`;
}

/** Neutral metadata tag (subsystem, profile, counts). */
export function tag(text, { title = "", tone = "neutral" } = {}) {
  return `<span class="tag tone-${esc(tone)}"${title ? ` title="${esc(title)}"` : ""}>${esc(text)}</span>`;
}

/** H-136: a run whose console log shows failed references ("Invalid reference 'ff0008ff'" etc.). */
export function refErrorBadge(summary) {
  const scan = (summary || {}).console_errors;
  const n = scan && scan.scanned ? Number(scan.ref_error_count || 0) : 0;
  if (!n) return "";
  const lines = (scan.ref_errors || []).join("\n");
  const title = `H-136: ${n} failed console reference(s)${(scan.refs || []).length ? ` (${scan.refs.join(", ")})` : ""}. Commands on these refs did nothing; the run may not test what its script intends.\n${lines}`;
  return tag(`ref errors ×${n}`, { tone: "danger", title });
}

/** H-136: badge for a comparison whose Retail or viblivion run has failed console references. */
export function cmpRefErrorBadge(c) {
  const re = (c && c.ref_errors) || {};
  const parts = [];
  if (Number(re.retail) > 0) parts.push(`Retail ${re.retail}`);
  if (Number(re.viblivion) > 0) parts.push(`viblivion ${re.viblivion}`);
  if (!parts.length) return "";
  const title = `H-136: failed console references (${parts.join(", ")}). Commands on these refs did nothing, so this comparison may not measure what the scenario intends. Retail runs have no console log and are not scanned.`;
  return tag("ref errors", { tone: "danger", title });
}

export function engineTag(kind, id = null, extra = "") {
  const isRetail = kind === "retail";
  const name = isRetail ? "Retail" : "viblivion";
  const idTxt = id !== null && id !== undefined ? ` #${id}` : "";
  return `<span class="engine-tag ${isRetail ? "is-retail" : "is-vib"}">${esc(name)}${esc(idTxt)}${
    extra ? `<span class="engine-tag-extra">${esc(extra)}</span>` : ""
  }</span>`;
}

/** Retail #a ↔ viblivion #b (build) pair; Retail is always left. */
export function enginePair(retailId, vibId, buildLabel = "") {
  return `<span class="engine-pair">${engineTag("retail", retailId)}<span class="engine-vs">vs</span>${engineTag(
    "viblivion",
    vibId,
    buildLabel
  )}</span>`;
}

// ---------------------------------------------------------------------------
// Number formatting
// ---------------------------------------------------------------------------

function isNum(val) {
  return val !== null && val !== undefined && val !== "" && !Number.isNaN(Number(val));
}

export function fmtPct(val, digits = 1) {
  if (!isNum(val)) return "—";
  return `${Number(val).toFixed(digits)}%`;
}

export function fmtNum(val, digits = 2) {
  if (!isNum(val)) return "—";
  return Number(val).toFixed(digits);
}

export function fmtSigned(val, digits = 2, unit = "") {
  if (!isNum(val)) return "—";
  const n = Number(val);
  return `${n > 0 ? "+" : n < 0 ? "−" : "±"}${Math.abs(n).toFixed(digits)}${unit}`;
}

export function pctColorVar(val) {
  if (!isNum(val)) return "var(--text-3)";
  const n = Number(val);
  if (n >= 98.0) return "var(--emerald)";
  if (n >= 92.0) return "var(--cyan)";
  if (n >= 80.0) return "var(--amber)";
  return "var(--coral)";
}

/** Colored percentage span. */
export function pctSpan(val, { digits = 1, cls = "" } = {}) {
  if (!isNum(val)) return `<span class="pct mono is-empty ${esc(cls)}">—</span>`;
  return `<span class="pct mono ${esc(cls)}" style="color:${pctColorVar(val)};">${Number(val).toFixed(digits)}%</span>`;
}

/** Signed change between two parity values (newer minus older). */
export function deltaSpan(newer, older, digits = 1) {
  if (!isNum(newer) || !isNum(older)) return "";
  const d = Number(newer) - Number(older);
  if (Math.abs(d) < 0.05) return `<span class="delta is-flat mono" title="No change vs previous run">±0.0</span>`;
  return `<span class="delta ${d > 0 ? "is-up" : "is-down"} mono" title="Change vs previous run">${
    d > 0 ? "▲" : "▼"
  }${Math.abs(d).toFixed(digits)}</span>`;
}

export function fmtTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return esc(iso);
  return d.toLocaleString();
}

export function fmtRelative(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return esc(iso);
  const diffSec = Math.round((Date.now() - d.getTime()) / 1000);
  if (diffSec < 10) return "just now";
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 14) return `${diffDay}d ago`;
  return d.toLocaleDateString();
}

export function fmtDuration(startIso, endIso = null) {
  if (!startIso) return "—";
  const a = new Date(startIso).getTime();
  const b = endIso ? new Date(endIso).getTime() : Date.now();
  if (Number.isNaN(a) || Number.isNaN(b)) return "—";
  const s = Math.max(0, Math.round((b - a) / 1000));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, "0")}s`;
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
}

export function thumbUrl(sha) {
  if (!sha) return "";
  return `/api/artifacts/${encodeURIComponent(sha)}/thumb`;
}

export function artifactUrl(sha) {
  if (!sha) return "";
  return `/api/artifacts/${encodeURIComponent(sha)}`;
}

export function cmpHref(baseId, candId, extra = {}) {
  const sp = new URLSearchParams({ baseline: String(baseId), candidate: String(candId) });
  for (const [k, v] of Object.entries(extra)) if (v !== null && v !== undefined && v !== "") sp.set(k, String(v));
  return `#compare?${sp.toString()}`;
}

// ---------------------------------------------------------------------------
// Comparison helpers shared by Board, Scenarios and Compare
// ---------------------------------------------------------------------------

export function verdictOf(c) {
  if (!c) return "";
  return c.undiffed ? "UNDIFFED" : c.verdict_label || c.overall_status || "";
}

export function verdictBadge(c) {
  if (!c) return "";
  return badge(verdictOf(c));
}

/** A comparison that is not a clean pass (low parity, gate failure, unclassified diffs, pending diff). */
export function isAttention(c) {
  if (!c) return false;
  return Boolean(
    c.needs_triage_count > 0 ||
      c.hard_gate_failed ||
      c.undiffed ||
      (isNum(c.headline_pct) && Number(c.headline_pct) < 95.0)
  );
}

export function statusDotClass(c) {
  if (!c) return "is-none";
  const pct = c.headline_pct;
  if (c.hard_gate_failed || (isNum(pct) && Number(pct) < 80)) return "is-fail";
  if (c.needs_triage_count > 0 || (isNum(pct) && Number(pct) < 95)) return "is-warn";
  return "is-ok";
}

/** Harness profile tags (Shim 60Hz / 60 FPS / custom INI) for a comparison or run. */
export function profileTags(src) {
  if (!src) return "";
  const run = src.viblivion_run || src.summary || src;
  const profile = src.parity_profile || run.parity_profile || "";
  const isShim = profile === "shim_60hz" || profile.startsWith?.("shim_") || run.harness_mode === "shim";
  const is60 = !isShim && (profile === "60hz_parity" || run.parity_fps === 60);
  const isWeatherSync = Boolean(run.weather_sync || src.weather_sync);
  const ini = run.ini_overrides || {};
  const iniCnt = Object.keys(ini).length;
  return [
    isShim ? tag("Shim 60Hz", { tone: "info", title: "Tier-2 SDL2 proxy shim: virtual 60 Hz clock + raw input replay" }) : "",
    isShim && run.headless_active === true ? tag("Headless", { title: "Hidden SDL window confirmed by the shim" }) : "",
    is60 ? tag("60 FPS", { tone: "info", title: "viblivion Display:iMaxFPS=60" }) : "",
    isWeatherSync ? tag("Weather sync", { tone: "info", title: "Deterministic Clear weather + noon GameHour" }) : "",
    iniCnt ? tag(`${iniCnt} INI`, { title: JSON.stringify(ini) }) : "",
  ].join("");
}

/** Track numbers row: Visual · State+Save · Audio+Cfg · Stability. */
export function trackNumbers(c, { compact = false } = {}) {
  const items = [
    ["Visual", c.visual_pct],
    ["State/Save", c.state_memory_pct],
    ["Audio/Cfg", c.audio_config_pct],
    ["Stability", c.stability_rhi_pct],
  ];
  return `<div class="track-nums ${compact ? "is-compact" : ""}">${items
    .map(
      ([k, v]) =>
        `<span class="track-num"><span class="track-num-k">${k}</span>${pctSpan(v)}</span>`
    )
    .join("")}</div>`;
}

/** Five-segment ledger status bar (match / intentional / known bug / unclassified / regression). */
export function statusBar(counts, total = null) {
  const keys = [
    ["MATCH", "var(--emerald)"],
    ["INTENTIONAL", "var(--cyan)"],
    ["KNOWN_BUG", "var(--amber)"],
    ["NEW_DIFF", "var(--coral)"],
    ["REGRESSION", "var(--crimson)"],
  ];
  const sum = total ?? keys.reduce((acc, [k]) => acc + Number(counts?.[k] || 0), 0);
  const segs = keys
    .map(([k, col]) => {
      const n = Number(counts?.[k] || 0);
      if (!n || !sum) return "";
      return `<span style="width:${((100 * n) / sum).toFixed(2)}%;background:${col};" title="${esc(
        humanizeStatus(k)
      )}: ${n}"></span>`;
    })
    .join("");
  return `<div class="stacked-bar">${segs}</div>`;
}

// ---------------------------------------------------------------------------
// Layout components
// ---------------------------------------------------------------------------

export function pageHeader({ title, subtitle = "", actions = "", eyebrow = "" }) {
  return `
    <header class="page-header">
      <div class="page-header-text">
        ${eyebrow ? `<div class="page-eyebrow">${esc(eyebrow)}</div>` : ""}
        <h1 class="page-title">${esc(title)}</h1>
        ${subtitle ? `<p class="page-sub">${subtitle}</p>` : ""}
      </div>
      ${actions ? `<div class="page-actions">${actions}</div>` : ""}
    </header>`;
}

export function cardHead(title, { meta = "", actions = "", sub = "" } = {}) {
  return `
    <div class="card-head">
      <div class="card-head-text">
        <h2 class="card-title">${title}</h2>
        ${sub ? `<div class="card-sub">${sub}</div>` : ""}
      </div>
      ${meta ? `<div class="card-meta">${meta}</div>` : ""}
      ${actions ? `<div class="card-actions">${actions}</div>` : ""}
    </div>`;
}

export function emptyState(title, body = "", action = "") {
  return `
    <div class="empty-state">
      <div class="empty-title">${title}</div>
      ${body ? `<div class="empty-body">${body}</div>` : ""}
      ${action ? `<div class="empty-action">${action}</div>` : ""}
    </div>`;
}

export function statTile(label, value, sub = "", { href = "", color = "" } = {}) {
  const inner = `
    <div class="stat-label">${esc(label)}</div>
    <div class="stat-value mono"${color ? ` style="color:${color};"` : ""}>${value}</div>
    ${sub ? `<div class="stat-sub">${sub}</div>` : ""}`;
  return href ? `<a class="stat-tile is-link" href="${esc(href)}">${inner}</a>` : `<div class="stat-tile">${inner}</div>`;
}

export function progressBar(pct, { live = false } = {}) {
  const w = Math.max(0, Math.min(100, Number(pct) || 0));
  return `<div class="progress-track ${live ? "is-live" : ""}"><div class="progress-fill" style="width:${w}%;"></div></div>`;
}

export function workerBadge(worker) {
  if (!worker || !worker.online) return badge("fail", "Worker offline");
  if (worker.state === "running") {
    const phase = worker.phase ? ` · ${worker.phase}` : "";
    const job = worker.current_job_id ? ` #${worker.current_job_id}` : "";
    return badge("running", `Worker running${job}${phase}`);
  }
  return badge("ok", "Worker idle");
}

// ---------------------------------------------------------------------------
// Live run cards (Board + Queue): server-rendered then patched from SSE run_progress
// ---------------------------------------------------------------------------

function runPct(frames, target) {
  const t = Number(target) || 0;
  if (!t) return 0;
  return Math.min(99.0, Math.round((1000 * (Number(frames) || 0)) / t) / 10);
}

/**
 * Progress for a live run. Shim viblivion runs report no frame counter while running (frame stays 0),
 * so fall back to captured/expected screenshots rather than showing a stuck "frame 0 · 0%".
 */
function liveProgress(frame, target, shotsCap, shotsExp) {
  if (Number(frame) > 0 || !(Number(shotsExp) > 0)) {
    return { pct: runPct(frame, target), frameText: `frame ${frame || 0} / ${target || "?"}` };
  }
  return {
    pct: Math.min(100, Math.round((100 * Number(shotsCap || 0)) / Number(shotsExp))),
    frameText: `${target ? `${target} frames` : "frames ?"} · progress by shots`,
  };
}

/** Live real frame rate (H-42): frames presented per wall-clock second over the last ~5 s. */
export function fpsText(fps) {
  const n = Number(fps);
  return Number.isFinite(n) && n > 0 ? `${n >= 100 ? Math.round(n) : n.toFixed(1)} fps` : "";
}

/** Real fps of a finished run: recorded throughput, else frames / wall seconds (older runs). */
export function runRealFps(r) {
  const sm = r?.summary || {};
  if (sm.throughput?.real_fps) return Number(sm.throughput.real_fps);
  const wall = Number(sm.wall_seconds);
  return wall > 0 && Number(r?.frames_run) > 0 ? Number(r.frames_run) / wall : null;
}

export function liveRunCardHtml(r, prefix) {
  const target = r.target_exit_frame || 0;
  const shotsExp = r.summary?.shots_expected ?? r.expected_shots ?? "?";
  const shotsCap = r.shots_captured ?? r.summary?.shots_captured ?? 0;
  const { pct, frameText } = liveProgress(r.frames_run, target, shotsCap, shotsExp);
  const elapsed = r.summary?.elapsed_s;
  const media = r.latest_shot_sha
    ? `<img id="${prefix}-run-img-${r.id}" class="live-frame" src="${esc(artifactUrl(r.latest_shot_sha))}" alt="Latest captured frame">`
    : `<div class="live-frame is-empty">Waiting for first screenshot…</div>`;
  return `
    <article class="live-card" id="${prefix}-run-card-${r.id}">
      <div class="live-card-media" id="${prefix}-run-media-${r.id}">${media}<span class="live-chip"><span class="pulse-dot"></span>LIVE</span></div>
      <div class="live-card-body">
        <div class="live-card-title">
          <strong class="mono">${esc(r.scenario_name)}</strong>
          ${engineTag(r.engine_kind, r.id)}
        </div>
        ${progressBar(pct, { live: true }).replace('class="progress-fill"', `class="progress-fill" id="${prefix}-run-bar-${r.id}"`)}
        <div class="live-card-stats mono" id="${prefix}-run-stats-${r.id}">
          <span>${esc(frameText)}</span><span>${pct}%</span><span>shots ${shotsCap}/${shotsExp}</span>${
            elapsed !== undefined && elapsed !== null ? `<span>${esc(elapsed)}s</span>` : ""
          }${fpsText(r.summary?.fps) ? `<span class="live-fps">${esc(fpsText(r.summary?.fps))}</span>` : ""}
        </div>
      </div>
    </article>`;
}

export function patchLiveRunCard(prefix, p) {
  if (!p?.run_id) return false;
  const card = document.getElementById(`${prefix}-run-card-${p.run_id}`);
  if (!card) return false;
  const bar = document.getElementById(`${prefix}-run-bar-${p.run_id}`);
  const stats = document.getElementById(`${prefix}-run-stats-${p.run_id}`);
  const media = document.getElementById(`${prefix}-run-media-${p.run_id}`);
  const lp = Number(p.frame) > 0 ? { pct: p.pct ?? 0, frameText: `frame ${p.frame} / ${p.exit_frame ?? "?"}` } : liveProgress(p.frame, p.exit_frame, p.shots_captured, p.shots_expected);
  if (bar) bar.style.width = `${lp.pct}%`;
  if (stats) {
    stats.innerHTML = `<span>${esc(lp.frameText)}</span><span>${esc(
      lp.pct
    )}%</span><span>shots ${p.shots_captured ?? 0}/${esc(p.shots_expected ?? "?")}</span><span>${esc(
      p.elapsed_s ?? 0
    )}s</span>${fpsText(p.fps) ? `<span class="live-fps">${esc(fpsText(p.fps))}</span>` : ""}`;
  }
  if (media && p.latest_shot_sha) {
    const img = document.getElementById(`${prefix}-run-img-${p.run_id}`);
    const nextSrc = artifactUrl(p.latest_shot_sha);
    if (!img) {
      media.innerHTML = `<img id="${prefix}-run-img-${p.run_id}" class="live-frame" src="${esc(
        nextSrc
      )}" alt="Latest captured frame"><span class="live-chip"><span class="pulse-dot"></span>LIVE</span>`;
    } else if (!img.src.endsWith(nextSrc)) {
      img.src = nextSrc;
    }
  }
  return true;
}

/** Short human description of a job payload. */
/**
 * Runs launched outside the job queue (CLI `vibqa run-*` / `sweep`, other agents) have no job row.
 * A run is attributed to a job when the scenario matches (or the job has none) and the run started
 * inside the job's [started_at, finished_at] window; everything else is a "direct" run.
 */
export function directRuns(runs, jobs) {
  const t = (s) => (s ? Date.parse(s) : NaN);
  const windows = (jobs || [])
    .filter((j) => j.started_at)
    .map((j) => ({
      sc: j.payload?.scenario || "",
      a: t(j.started_at) - 2000,
      b: j.finished_at ? t(j.finished_at) + 2000 : Infinity,
    }));
  return (runs || []).filter((r) => {
    const s = t(r.started_at);
    if (Number.isNaN(s)) return true;
    return !windows.some((w) => (!w.sc || w.sc === r.scenario_name) && s >= w.a && s <= w.b);
  });
}

/** Finished jobs + finished direct runs, newest first, as uniform timeline entries. */
export function activityHistory(jobs, runs) {
  const doneJobs = (jobs || [])
    .filter((j) => ["done", "failed", "cancelled"].includes(j.status))
    .map((j) => ({ type: "job", job: j, status: j.status, scenario: j.payload?.scenario || "", started: j.started_at, finished: j.finished_at }));
  const doneRuns = directRuns(runs, jobs)
    .filter((r) => r.status !== "running" && r.status !== "queued")
    .map((r) => ({ type: "run", run: r, status: r.status === "ok" ? "done" : r.status, scenario: r.scenario_name, started: r.started_at, finished: r.finished_at }));
  return [...doneJobs, ...doneRuns].sort((a, b) => String(b.finished || b.started || "").localeCompare(String(a.finished || a.started || "")));
}

export function jobSummary(j) {
  const p = j.payload || {};
  const parts = [];
  if (p.scenario) parts.push(p.scenario);
  if (p.baseline_run_id && p.candidate_run_id) parts.push(`Retail #${p.baseline_run_id} vs vib #${p.candidate_run_id}`);
  if (p.tag) parts.push(p.tag);
  if (p.ref) parts.push(p.ref);
  if (p.build_id) parts.push(`build #${p.build_id}`);
  if (p.refresh_retail) parts.push("fresh Retail");
  if (p.harness_mode === "shim") parts.push("Shim 60Hz");
  else if (p.parity_fps === 60) parts.push("60 FPS");
  if (p.weather_sync) parts.push("Weather sync");
  if (p.ini_overrides && Object.keys(p.ini_overrides).length) parts.push(`${Object.keys(p.ini_overrides).length} INI`);
  return parts.join(" · ");
}

export const JOB_KIND_LABELS = {
  scenario_ab_test: "A/B test",
  viblivion_run: "viblivion run",
  retail_capture: "Retail capture",
  compare_runs: "Re-diff",
  viblivion_build: "Build",
  fetch_release: "Fetch release",
  mod_fetch: "Mod download",
  doctor: "Doctor",
};

export function jobKindLabel(kind) {
  return JOB_KIND_LABELS[kind] || String(kind || "").replaceAll("_", " ");
}

// ---------------------------------------------------------------------------
// Toasts and modal
// ---------------------------------------------------------------------------

export function showToast(message, kind = "info", action = null) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = `toast tone-${toneFor(kind)}`;
  const actionHtml = action?.href
    ? `<a class="toast-action" href="${esc(action.href)}">${esc(action.label || "Open")}</a>`
    : "";
  el.innerHTML = `<span class="toast-dot"></span><span class="toast-msg">${esc(message)}</span>${actionHtml}`;
  root.appendChild(el);
  requestAnimationFrame(() => el.classList.add("is-in"));
  setTimeout(() => {
    el.classList.remove("is-in");
    setTimeout(() => el.remove(), 250);
  }, action?.href ? 6500 : 3800);
}

let modalKeyHandler = null;

/**
 * Open the shared modal. Accepts either raw HTML or { title, body, footer, wide }.
 * Elements with [data-close] close it.
 */
export function openModal(content) {
  const root = document.getElementById("modal-root");
  if (!root) return;
  const html =
    typeof content === "string"
      ? content
      : `
        <div class="modal-head">
          <h2 class="modal-title">${content.title || ""}</h2>
          <button type="button" class="icon-btn" data-close aria-label="Close">&times;</button>
        </div>
        <div class="modal-body">${content.body || ""}</div>
        ${content.footer ? `<div class="modal-foot">${content.footer}</div>` : ""}`;
  const wide = typeof content === "object" && content.wide;
  root.innerHTML = `<div class="modal-card ${wide ? "is-wide" : ""}">${html}</div>`;
  root.classList.remove("hidden");
  root.onclick = (e) => {
    if (e.target === root) closeModal();
  };
  root.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", closeModal));
  modalKeyHandler = (e) => {
    if (e.key === "Escape") closeModal();
  };
  window.addEventListener("keydown", modalKeyHandler);
  root.querySelector("select, input, textarea")?.focus();
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (!root) return;
  root.classList.add("hidden");
  root.innerHTML = "";
  if (modalKeyHandler) {
    window.removeEventListener("keydown", modalKeyHandler);
    modalKeyHandler = null;
  }
}

/**
 * Lightweight comment / classification dialog for one ledger signature.
 * Used by Compare and Annotations; kept deliberately small.
 */
export function openCommentModal({ signatureId, label, status = "", maxDelta = "", note = "", prUrl = "", onSaved = null }) {
  if (!signatureId) return;
  // Preselect the check's current status so saving a note never silently re-classifies it.
  const current = status || "NEW_DIFF";
  const statuses = [
    ["INTENTIONAL", "Intentional (expected engine difference)"],
    ["KNOWN_BUG", "Known bug (tracked)"],
    ["MATCH", "Match (within parity)"],
    ["NEW_DIFF", "Unclassified"],
    ["REGRESSION", "Regression"],
  ];
  openModal({
    title: `Comment · <span class="mono">${esc(label)}</span>`,
    body: `
      <div class="form-stack">
        <label class="field">
          <span class="field-label">Note</span>
          <textarea id="cm-note" class="textarea" rows="4" placeholder="What is this difference?">${esc(note)}</textarea>
        </label>
        <details class="disclosure">
          <summary>Classification &amp; waiver <span class="muted">· ${esc(humanizeStatus(current))}</span></summary>
          <div class="form-stack" style="margin-top:10px;">
            <label class="field">
              <span class="field-label">Status</span>
              <select id="cm-status" class="select">
                ${statuses
                  .map(([v, d]) => `<option value="${v}" ${v === current ? "selected" : ""}>${esc(d)}</option>`)
                  .join("")}
              </select>
            </label>
            <label class="field">
              <span class="field-label">Scoped waiver threshold (max_delta)</span>
              <input id="cm-delta" class="input mono" type="number" step="any" value="${esc(maxDelta ?? "")}" placeholder="none">
            </label>
            <label class="field">
              <span class="field-label">PR / issue URL</span>
              <input id="cm-pr" class="input mono" type="url" value="${esc(prUrl)}" placeholder="https://github.com/…">
            </label>
          </div>
        </details>
      </div>`,
    footer: `<button type="button" class="btn btn-ghost" data-close>Cancel</button><button type="button" class="btn btn-primary" id="cm-save">Save</button>`,
  });
  document.getElementById("cm-save")?.addEventListener("click", async () => {
    const chosen = document.getElementById("cm-status")?.value || current;
    const dStr = document.getElementById("cm-delta")?.value?.trim() || "";
    try {
      await apiPost(`/api/ledger/${signatureId}/classify`, {
        status: chosen,
        max_delta: dStr === "" ? null : Number(dStr),
        note: document.getElementById("cm-note")?.value?.trim() || "",
        pr_url: document.getElementById("cm-pr")?.value?.trim() || "",
      });
      closeModal();
      showToast("Saved", "ok");
      if (onSaved) await onSaved();
    } catch (err) {
      showToast(err.message || "Failed to save", "fail");
    }
  });
}

// ---------------------------------------------------------------------------
// Routing
// ---------------------------------------------------------------------------

export function parseHash() {
  const raw = (location.hash || "#overview").slice(1);
  const [routePart, queryPart] = raw.split("?", 2);
  const tab = (routePart || "overview").split("/")[0] || "overview";
  const params = new URLSearchParams(queryPart || "");
  return { tab, params };
}

function buildHash(tab, paramsObj) {
  if (!paramsObj) return `#${tab}`;
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(paramsObj)) {
    if (v !== null && v !== undefined && v !== "") sp.set(k, String(v));
  }
  const q = sp.toString();
  return q ? `#${tab}?${q}` : `#${tab}`;
}

export function replaceHashQuiet(tab, paramsObj = null) {
  const next = buildHash(tab, paramsObj);
  if (location.hash !== next) history.replaceState(null, "", next);
}

// ---------------------------------------------------------------------------
// SSE
// ---------------------------------------------------------------------------

export function startSse(onEvent, onStatus) {
  let es = null;
  let retryMs = 1000;
  let retryTimer = 0;
  let hiddenTimer = 0;
  let lastEventId = null;
  let closed = false;

  const closeStream = () => {
    clearTimeout(retryTimer);
    retryTimer = 0;
    if (es) {
      es.close();
      es = null;
    }
  };

  const connect = () => {
    if (closed || es) return;
    const url =
      lastEventId !== null && lastEventId !== ""
        ? `/api/events?since_id=${encodeURIComponent(lastEventId)}`
        : "/api/events";
    const stream = new EventSource(url);
    es = stream;
    stream.onopen = () => {
      if (es !== stream) return;
      retryMs = 1000;
      onStatus("live", "Live");
    };
    stream.onerror = () => {
      if (es !== stream) return;
      onStatus("offline", "Reconnecting");
      closeStream();
      if (!closed && !document.hidden) {
        retryTimer = setTimeout(connect, retryMs);
        retryMs = Math.min(15000, retryMs * 1.8);
      }
    };
    for (const topic of [
      "ready",
      "scenario_status",
      "ledger_classified",
      "job_queued",
      "job_started",
      "job_stage",
      "job_finished",
      "job_cancelled",
      "run_progress",
      "run_finished",
      "compare_finished",
      "build_finished",
      "doctor_refreshed",
      "ops_chat_message",
      "ops_chat_delta",
      "ops_lead_updated",
    ]) {
      stream.addEventListener(topic, (ev) => {
        if (ev.lastEventId) lastEventId = ev.lastEventId;
        try {
          const parsed = JSON.parse(ev.data);
          if (topic === "ready" && parsed?.last_id !== undefined && parsed?.last_id !== null) {
            if (lastEventId === null) lastEventId = parsed.last_id;
          } else if (parsed?.id !== undefined && parsed?.id !== null && parsed?.id !== "") {
            lastEventId = parsed.id;
          }
          onEvent(topic, parsed);
        } catch {
          onEvent(topic, {});
        }
      });
    }
  };

  const onVisibility = () => {
    if (closed) return;
    clearTimeout(hiddenTimer);
    hiddenTimer = 0;
    if (document.hidden) {
      hiddenTimer = setTimeout(() => {
        if (document.hidden && !closed) {
          closeStream();
          onStatus("offline", "Paused");
        }
      }, 20000);
    } else if (!es) {
      retryMs = 1000;
      connect();
    }
  };

  document.addEventListener("visibilitychange", onVisibility);
  connect();
  return () => {
    closed = true;
    clearTimeout(hiddenTimer);
    document.removeEventListener("visibilitychange", onVisibility);
    closeStream();
  };
}

// ---------------------------------------------------------------------------
// Run settings: ONE shared, persisted set of launch options used by every launcher
// (Scenarios, Queue, Compare). Target build, 60 FPS lock, Shim, INI overrides.
// ---------------------------------------------------------------------------

export function parseIniOverridesText(text) {
  const raw = String(text || "");
  if (!raw.trim()) {
    return { overrides: {}, count: 0, error: null };
  }
  const byKey = new Map();
  const lines = raw.split(/\r?\n/);
  for (let idx = 0; idx < lines.length; idx++) {
    const line = lines[idx].trim();
    if (!line || line.startsWith("#") || line.startsWith(";")) continue;
    const eqPos = line.indexOf("=");
    if (eqPos <= 0) {
      return { overrides: {}, count: 0, error: `Line ${idx + 1}: expected Section:Key=Value` };
    }
    const lhs = line.slice(0, eqPos).trim();
    const val = line.slice(eqPos + 1).trim();
    const colonPos = lhs.indexOf(":");
    if (colonPos <= 0 || colonPos === lhs.length - 1) {
      return { overrides: {}, count: 0, error: `Line ${idx + 1}: expected Section:Key=Value` };
    }
    const sec = lhs.slice(0, colonPos).trim();
    const key = lhs.slice(colonPos + 1).trim();
    if (!sec || !key || sec.includes("[") || sec.includes("]") || key.includes(":")) {
      return { overrides: {}, count: 0, error: `Line ${idx + 1}: malformed section/key` };
    }
    if (sec.toLowerCase() === "general" && key.toLowerCase() === "busemygamesdirectory") {
      return {
        overrides: {},
        count: 0,
        error: `Line ${idx + 1}: General:bUseMyGamesDirectory is not allowed`,
      };
    }
    byKey.set(`${sec.toLowerCase()}:${key.toLowerCase()}`, [`${sec}:${key}`, val]);
  }
  const overrides = {};
  for (const [k, v] of byKey.values()) {
    overrides[k] = v;
  }
  return { overrides, count: Object.keys(overrides).length, error: null };
}

export function buildRunSettingsPayload({
  lock60 = false,
  useShim = false,
  weatherSync = false,
  iniText = "",
  includeFps = true,
} = {}) {
  const parsed = parseIniOverridesText(iniText);
  if (parsed.error) {
    return { patch: null, error: parsed.error, count: 0 };
  }
  const patch = {};
  if (includeFps && useShim) {
    patch.harness_mode = "shim";
  } else if (includeFps && lock60) {
    patch.parity_fps = 60;
  }
  if (weatherSync) {
    patch.weather_sync = true;
  }
  if (parsed.count > 0) {
    patch.ini_overrides = parsed.overrides;
  }
  return { patch, error: null, count: parsed.count };
}

const RUN_SETTINGS_KEY = "vibqa.runSettings.v1";

function loadRunSettings() {
  try {
    const raw = JSON.parse(localStorage.getItem(RUN_SETTINGS_KEY) || "{}");
    return {
      buildId: String(raw.buildId || ""),
      lock60: Boolean(raw.lock60),
      useShim: Boolean(raw.useShim),
      weatherSync: Boolean(raw.weatherSync),
      iniText: String(raw.iniText || ""),
    };
  } catch {
    return { buildId: "", lock60: false, useShim: false, weatherSync: false, iniText: "" };
  }
}

export const runSettings = loadRunSettings();

function saveRunSettings() {
  try {
    localStorage.setItem(RUN_SETTINGS_KEY, JSON.stringify(runSettings));
  } catch {
    // Storage unavailable (private mode); settings stay in memory.
  }
}

/** Drop a pinned build that no longer exists / is not ready. */
export function reconcileRunBuild(readyBuilds) {
  if (runSettings.buildId && !readyBuilds.some((b) => String(b.id) === String(runSettings.buildId))) {
    runSettings.buildId = "";
    saveRunSettings();
  }
}

/** Payload patch from shared run settings. Shows a toast and returns null on invalid INI. */
export function runSettingsPatch({ includeFps = true, includeBuild = true } = {}) {
  const built = buildRunSettingsPayload({
    lock60: runSettings.lock60,
    useShim: runSettings.useShim,
    weatherSync: runSettings.weatherSync,
    iniText: runSettings.iniText,
    includeFps,
  });
  if (built.error) {
    showToast(`Invalid INI override: ${built.error}`, "fail");
    return null;
  }
  const patch = { ...built.patch };
  if (includeBuild) patch.build_id = runSettings.buildId ? Number(runSettings.buildId) : null;
  return patch;
}

export function runSettingsSummary() {
  const parts = [];
  if (runSettings.useShim) parts.push("Shim 60Hz");
  else if (runSettings.lock60) parts.push("60 FPS");
  if (runSettings.weatherSync) parts.push("Weather sync");
  const p = parseIniOverridesText(runSettings.iniText);
  if (p.error) parts.push("INI invalid");
  else if (p.count) parts.push(`${p.count} INI`);
  return parts.join(" · ");
}

function iniStatusText(p) {
  if (p.error) return p.error;
  return p.count > 0 ? `${p.count} override(s) applied to the next run` : "Pinned sandbox defaults";
}

/**
 * Render the shared run-settings bar.
 * ids: { build?, lock60, shim, weather?, iniToggle, iniPanel, iniText, iniStatus, iniReset }
 * opts: { builds?: readyBuilds[] (renders build picker), compact?: bool, disabledFps?: bool }
 */
export function runSettingsHtml(ids, { builds = null, compact = false, disabledFps = false } = {}) {
  const p = parseIniOverridesText(runSettings.iniText);
  const weatherId = ids.weather || `${ids.shim}-weather`;
  // H-120: the server's implicit default skips instrumented builds; label it the same way.
  const defaultBuild = (builds || []).find((b) => !String(b.label || "").toUpperCase().includes("INSTRUMENTED"));
  const buildSel =
    builds && ids.build
      ? `<label class="rs-field" title="viblivion build used by launches">
           <span class="rs-label">Build</span>
           <select id="${ids.build}" class="select select-sm mono">
             <option value="">Latest ready${defaultBuild ? ` (#${defaultBuild.id} ${esc(defaultBuild.label || "")})` : ""}</option>
             ${builds
               .map(
                 (b) =>
                   `<option value="${b.id}" ${String(runSettings.buildId) === String(b.id) ? "selected" : ""}>#${b.id} · ${esc(
                     b.label || b.branch || "viblivion"
                   )}</option>`
               )
               .join("")}
           </select>
         </label>`
      : "";
  return `
    <div class="run-settings ${compact ? "is-compact" : ""}">
      <div class="rs-bar">
        ${buildSel}
        <label class="toggle-pill" title="Cap viblivion Display:iMaxFPS to 60 (off = unlocked FPS)">
          <input id="${ids.lock60}" type="checkbox" ${runSettings.lock60 ? "checked" : ""} ${
            runSettings.useShim || disabledFps ? "disabled" : ""
          }>
          <span>60 FPS</span>
        </label>
        <label class="toggle-pill" title="Run headless by default with the SDL2 shim, a virtual 60 Hz clock and raw input replay">
          <input id="${ids.shim}" type="checkbox" ${runSettings.useShim ? "checked" : ""} ${disabledFps ? "disabled" : ""}>
          <span>Shim 60Hz</span>
        </label>
        <label class="toggle-pill" title="Pin Clear weather and noon GameHour (12.0) on both engines to eliminate stochastic sky/lighting drift">
          <input id="${weatherId}" type="checkbox" ${runSettings.weatherSync ? "checked" : ""}>
          <span>Weather sync</span>
        </label>
        <button id="${ids.iniToggle}" type="button" class="toggle-pill ini-toggle ${p.count || p.error ? "is-on" : ""} ${
          p.error ? "is-error" : ""
        }" title="Per-run INI overrides">INI${p.error ? " !" : p.count ? ` · ${p.count}` : ""}</button>
      </div>
      <div id="${ids.iniPanel}" class="ini-override-panel hidden">
        <div class="ini-panel-head">
          <strong>INI overrides</strong>
          <span id="${ids.iniStatus}" class="mono ${p.error ? "text-danger" : "muted"}">${esc(iniStatusText(p))}</span>
        </div>
        <textarea id="${ids.iniText}" class="textarea mono" rows="3" spellcheck="false"
          placeholder="Section:Key=Value, one per line (e.g. BlurShaderHDR:bDoHighDynamicRange=0)">${esc(runSettings.iniText)}</textarea>
        <div class="ini-panel-foot">
          <button id="${ids.iniReset}" type="button" class="btn btn-sm btn-ghost">Reset all run settings</button>
          <button type="button" class="btn btn-sm" data-ini-close>Done</button>
        </div>
      </div>
    </div>`;
}

export function bindRunSettings(ids) {
  const $ = (id) => (id ? document.getElementById(id) : null);
  const weatherId = ids.weather || `${ids.shim}-weather`;
  const cb60 = $(ids.lock60);
  const cbShim = $(ids.shim);
  const cbWeather = $(weatherId);
  const panel = $(ids.iniPanel);
  const toggle = $(ids.iniToggle);

  const syncIni = () => {
    const p = parseIniOverridesText(runSettings.iniText);
    if (toggle) {
      toggle.textContent = `INI${p.error ? " !" : p.count ? ` · ${p.count}` : ""}`;
      toggle.classList.toggle("is-on", Boolean(p.count || p.error));
      toggle.classList.toggle("is-error", Boolean(p.error));
    }
    const st = $(ids.iniStatus);
    if (st) {
      st.textContent = iniStatusText(p);
      st.classList.toggle("text-danger", Boolean(p.error));
      st.classList.toggle("muted", !p.error);
    }
  };

  $(ids.build)?.addEventListener("change", (e) => {
    runSettings.buildId = e.target.value;
    saveRunSettings();
  });
  cb60?.addEventListener("change", (e) => {
    runSettings.lock60 = Boolean(e.target.checked);
    saveRunSettings();
  });
  cbShim?.addEventListener("change", (e) => {
    runSettings.useShim = Boolean(e.target.checked);
    if (runSettings.useShim) {
      runSettings.lock60 = false;
      if (cb60) cb60.checked = false;
    }
    if (cb60) cb60.disabled = runSettings.useShim;
    saveRunSettings();
  });
  cbWeather?.addEventListener("change", (e) => {
    runSettings.weatherSync = Boolean(e.target.checked);
    saveRunSettings();
  });
  toggle?.addEventListener("click", () => {
    panel?.classList.toggle("hidden");
    if (panel && !panel.classList.contains("hidden")) $(ids.iniText)?.focus();
  });
  panel?.querySelector("[data-ini-close]")?.addEventListener("click", () => panel.classList.add("hidden"));
  $(ids.iniText)?.addEventListener("input", (e) => {
    runSettings.iniText = e.target.value;
    saveRunSettings();
    syncIni();
  });
  $(ids.iniReset)?.addEventListener("click", () => {
    runSettings.lock60 = false;
    runSettings.useShim = false;
    runSettings.weatherSync = false;
    runSettings.iniText = "";
    runSettings.buildId = "";
    saveRunSettings();
    if (cb60) {
      cb60.checked = false;
      cb60.disabled = false;
    }
    if (cbShim) cbShim.checked = false;
    if (cbWeather) cbWeather.checked = false;
    const ta = $(ids.iniText);
    if (ta) ta.value = "";
    const bs = $(ids.build);
    if (bs) bs.value = "";
    syncIni();
  });
}

/** Enable/disable the FPS toggles (e.g. Retail-only launches ignore them). */
export function setRunSettingsFpsDisabled(ids, disabled) {
  const cb60 = document.getElementById(ids.lock60);
  const cbShim = document.getElementById(ids.shim);
  if (cbShim) cbShim.disabled = disabled;
  if (cb60) cb60.disabled = disabled || runSettings.useShim;
}

// ---------------------------------------------------------------------------
// Job launch helper
// ---------------------------------------------------------------------------

export async function enqueueJob(kind, payload, { priority = 60, label = "" } = {}) {
  try {
    const res = await apiPost("/api/jobs", { kind, payload, priority });
    showToast(`Queued ${label || jobKindLabel(kind)} · job #${res.job_id}`, "ok", { label: "Queue →", href: "#live" });
    return res;
  } catch (err) {
    showToast(err.message || "Failed to queue job", "fail");
    return null;
  }
}

/** Launch an A/B test (optionally forcing a fresh Retail golden) with shared run settings. */
export async function launchAbTest(scenario, { freshRetail = false } = {}) {
  const patch = runSettingsPatch();
  if (patch === null) return null;
  const extra = runSettingsSummary();
  return enqueueJob(
    "scenario_ab_test",
    { scenario, refresh_retail: Boolean(freshRetail), ...patch },
    { priority: 75, label: `${freshRetail ? "fresh A/B" : "A/B"} ${scenario}${extra ? ` (${extra})` : ""}` }
  );
}

/** Briefly disable a button after a click to prevent double-queueing. */
export function briefLock(btn, label = "Queued") {
  if (!btn) return;
  const orig = btn.innerHTML;
  btn.disabled = true;
  btn.textContent = label;
  setTimeout(() => {
    btn.disabled = false;
    btn.innerHTML = orig;
  }, 1500);
}
