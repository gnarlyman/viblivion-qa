/** How a character decides, and how smoothly its loop runs ("decision-stats/1", docs/issues/H-531/README.md).
 *
 * `health` is the short form: a strip on each card of "All sessions", and a line beside the watched picture.
 * `stats` is the long form: the panel "Decisions". Both come with bodies the views fetch anyway: nothing here asks
 * the server or runs on a timer. Old sessions have neither, and any single value may be missing: then a dash. */

import { esc } from "../api.js";

import { count, duration, money } from "./ai_shared.js";
import { actionWords, capital, outcomeWords, plain } from "./ai_words.js";

export const DECISIONS_TITLE = "Decision & Loop Telemetry";
const DASH = "–";
const MOST_DECISIONS = 30;
const LONG_GAP = 6; // frames: after so many without orders the game lets go of the held keys

// ---- values that may be missing ----
const known = (v) => typeof v === "number" && Number.isFinite(v);
const whole = (v) => (known(v) ? count(Math.round(v)) : DASH);
const percent = (v) => (known(v) ? `${v > 0 && v < 9.95 ? Number(v.toFixed(1)) : Math.round(v)}%` : DASH);
const cost = (v) => (known(v) ? money(v) : DASH);

function time(ms) {
  if (!known(ms)) return DASH;
  if (ms >= 59950) return duration(ms);
  if (ms >= 999.5) return `${(ms / 1000).toFixed(1)} s`;
  return `${ms > 0 && ms < 9.95 ? Number(ms.toFixed(1)) : Math.round(ms)} ms`;
}

/** The time of day. A session without it has the time in game. */
function moment(at, gameMs) {
  const when = new Date(typeof at === "number" ? at * 1000 : at || NaN);
  if (!Number.isNaN(when.getTime())) return when.toLocaleTimeString([], { hour12: false });
  return known(gameMs) ? `${duration(gameMs)} in` : "";
}

/** `good` and `poor` are the limits of green and red. A share that is better when small has good < poor. */
function toneOf(v, good, poor) {
  if (!known(v)) return "";
  if (good > poor) return v >= good ? "ok" : v < poor ? "bad" : "warn";
  return v <= good ? "ok" : v > poor ? "bad" : "warn";
}

// ---- who decided ----
const LAYERS = {
  plan: ["PLAN", "The planner: the slow model that sets the steps to follow"],
  decision: ["DECISION", "The decision model: it chose among the moves that were possible"],
  arbiter: ["ARBITER", "A rule of our code: the choice was clear or could not wait, so no model was asked"],
  reflex: ["REFLEX", "A quick reaction in the middle of a move, without asking a model"],
  skill: ["SKILL", "Our code carries out what was decided earlier"],
  think: ["THINK", "The character stands and waits for an answer"],
};
/** The names in the logs (`source`), by the badge they get. */
const SAME = {
  planner: "plan", vision: "plan", model: "decision", llm: "decision", situation: "decision", arbiter_situation: "decision",
  obvious: "arbiter", fallback: "arbiter", override: "reflex", overrides: "reflex", onward: "skill",
  thinking: "think", stand_by: "think", stood_by: "think", idle: "think",
};

function badge(layer) {
  if (!layer) return `<span class="aid-badge" title="Not known">${DASH}</span>`;
  const name = String(layer).toLowerCase();
  const key = Object.hasOwn(SAME, name) ? SAME[name] : name;
  const found = Object.hasOwn(LAYERS, key) ? LAYERS[key] : [plain(name).toUpperCase(), "A layer this page does not know"];
  return `<span class="aid-badge${Object.hasOwn(LAYERS, key) ? ` is-${key}` : ""}" title="${esc(`${found[1]}${name === key ? "" : ` (${plain(name).toLowerCase()})`}`)}">${esc(found[0])}</span>`;
}

const HEALTH = {
  ok: ["ok", "good", "healthy", "smooth", "live", "green"],
  warn: ["warn", "warning", "degraded", "slow", "choppy", "thinking", "yellow", "amber"],
  bad: ["bad", "critical", "stalled", "stalling", "stuck", "error", "red"],
};

function healthDot(health) {
  const name = String(health ?? "").toLowerCase();
  const tone = Object.keys(HEALTH).find((key) => HEALTH[key].includes(name)) || "dim";
  const words = `Loop health: ${name === "sampled" ? "not judged, these numbers are a sample from the logs" : plain(name).toLowerCase() || "not known"}`;
  return `<i class="aid-dot is-${tone}" role="img" title="${esc(words)}" aria-label="${esc(words)}"></i>`;
}

const HINTS = {
  duty: "Duty cycle: share of the game's time in which the character was steered; the rest it waited for our code",
  step: "Step: typical time from one order to the game to the next",
  last: "Choice: how long the last decision took",
  think: "Think: share of the last 60 seconds in which the character stood still for an answer",
};

function vitalSigns(h) {
  const item = (key, name, value) => `<span title="${esc(HINTS[key])}">${name} <b>${value}</b></span>`;
  return `${healthDot(h.health)}${badge(h.active_layer)}${item("duty", "Duty", percent(h.duty_cycle_60s_pct))}${
    item("step", "Step", time(h.step_cadence_ms))}${item("last", "Choice", time(h.last_dec_ms))}${item("think", "Think", percent(h.think_60s_pct))}`;
}

/** On a card: always two lines, whatever is in them, so nothing on the page moves between polls. */
export function healthStrip(health) {
  if (!health) return "";
  const intent = String(health.intent || "");
  const summary = health.commitment || intent;
  const hint = [health.commitment, intent].filter(Boolean).join("\n");
  return `<span class="aid-signs">${vitalSigns(health)}</span><span class="aid-intent" title="${esc(hint)}">${esc(summary || DASH)}</span>`;
}

/** Beside the watched picture: the same signs in one line. An ended session has nothing live to tell. */
export function livePill(d) {
  if (d.session?.active === false) return "";
  const stats = d.decision_stats, live = stats?.live, loop = stats?.window_60s?.loop;
  const h = d.session?.decision_health || (live && {
    ...live, duty_cycle_60s_pct: loop?.duty_cycle_pct, step_cadence_ms: loop?.cadence_p50_ms, think_60s_pct: loop?.think_pause_pct,
  });
  return h ? `<div class="aid-signs">${vitalSigns(h)}</div>` : "";
}

// ---- the panel ----
const SPAN_KEY = "vibqa.ai.span";
const SPANS = [["window_60s", "60 s Rolling"], ["session", "Full Session"]];
let span = sessionStorage.getItem(SPAN_KEY) === "session" ? "session" : "window_60s";

export function chooseSpan(name) {
  span = name === "session" ? "session" : "window_60s";
  sessionStorage.setItem(SPAN_KEY, span);
}

const measured = (values) => Object.values(values || {}).some(known);

/** [name, value, what it means] lines. A value is HTML. */
function lines(rows) {
  return `<dl class="aid-lines">${rows.filter(Boolean).map(([name, value, hint]) =>
    `<div title="${esc(hint)}"><dt>${esc(name)}</dt><dd>${value}</dd></div>`).join("")}</dl>`;
}

const transitions = {
  acquire: "Started", advance: "Advanced", pause: "Paused", resume: "Resumed",
  reject_leave: "Stayed", stale_premise_dropped: "Blocker cleared",
  surrender: "Withdrew", close: "Closed",
};

function expedition(c) {
  if (!c) return "";
  const state = transitions[c.event] || "Updated";
  const row = (name, value) => value ? `<p><b>${esc(name)}</b> ${esc(value)}</p>` : "";
  const ways = Array.isArray(c.untried_ways) ? c.untried_ways.join(" · ") : "";
  const phase = c.phase && c.phase !== c.event ? plain(c.phase) : "";
  const heading = [c.site, phase].filter(Boolean).join(" · ");
  return `<div class="aid-expedition">
    <div class="aid-status"><strong>${esc(state)}</strong> ${known(c.turn) ? "Turn " + whole(c.turn) : ""}</div>
    <h3>${esc(heading || c.quest || "Expedition")}</h3>
    ${heading ? row("Quest", c.quest) : ""}
    ${row("Milestone", c.milestone)}
    ${row("Blocker", c.blocker)}
    ${c.reason !== c.blocker ? row("Why", c.reason) : ""}
    ${row("Untried", ways)}
    ${row("Ahead", c.way_left)}
    ${row("Return", c.way_back_later)}
  </div>`;
}

function livePart(d, live) {
  if (!live) return "";
  const open = known(live.plan_open) ? live.plan_open : null, total = known(live.plan_total) ? live.plan_total : null;
  const steps = total === null ? (open === null ? DASH : `${open} steps left`) : open === null ? `${total} steps` : `${open} of ${total} steps left`;
  const goal = String(live.goal || "");
  const text = (name, words, hint) => (words ? `<p class="aid-words" title="${esc(`${hint}: ${words}`)}"><b>${name}</b> ${esc(words)}</p>` : "");
  return `<h3>${d.session?.active === false ? "At the end" : "Now"}</h3>
    <div class="aid-signs">${healthDot(live.health)}${badge(live.active_layer)}<span class="aid-mind" title="The model or rule that decides now">${esc(live.active_mind || DASH)}</span></div>
    ${text("Doing", live.intent, "What the last decision is about")}
    ${text("Errand", live.errand, "What the planner wants next")}
    ${text("Goal", /^[a-z0-9_]+$/.test(goal) ? plain(goal) : goal, "What the character plays for")}
    ${lines([
      ["Last decision", `${time(live.last_dec_ms)}${known(live.last_sure) ? `, ${percent(live.last_sure * 100)} sure` : ""}`, "How long the last decision took, and how sure the model was of it"],
      ["Plan", steps, "Steps of the plan that are still to do"],
      ["Planner", live.planner_inflight ? `<span class="tone-text-warn">Asked${known(live.planner_wait_ms) ? `, waiting ${time(live.planner_wait_ms)}` : ""}</span>` : live.planner_inflight == null ? DASH : "Not asked now",
        "Whether the planner is working on a new plan. The character plays on meanwhile"],
      live.planner_trigger ? ["Asked because", esc(capital(live.planner_trigger)), "Why the planner was asked last"] : null,
    ])}`;
}

function spanPart(stats) {
  const seconds = stats[span]?.span_s, at = moment(stats.updated_at);
  const note = [known(seconds) ? `Covers ${duration(seconds * 1000)}` : "", at && `updated ${at}`].filter(Boolean).join(", ");
  return `<div class="aid-span" role="group" aria-label="Time the numbers cover">${SPANS.map(([key, label]) =>
    `<button type="button" data-do="span" data-span="${key}" aria-pressed="${key === span}">${label}</button>`).join("")}</div>
    <p class="aip-note">${esc(capital(note))}${stats.live?.health === "sampled" ? "<br>A sample from the logs: this session keeps no statistics of its own." : ""}</p>`;
}

function meter(name, value, hint, tone, sub) {
  const width = known(value) ? Math.round(Math.min(100, Math.max(0, value))) : 0;
  return `<div class="aid-meter" title="${esc(hint)}"><span>${esc(name)}</span><b>${percent(value)}</b>
    <div class="ai-meter${tone ? ` is-${tone}` : ""}" aria-hidden="true"><div style="width:${width}%"></div></div><small>${esc(sub)}</small></div>`;
}

function loopPart(loop) {
  const title = "<h3>Step loop</h3>";
  if (!measured(loop)) return `${title}<p class="aip-note">Nothing measured for this time.</p>`;
  const l = loop;
  const row = (name, key, hint) => `<tr title="${esc(hint)}"><th scope="row">${esc(name)}</th><td>${time(l[`${key}_p50_ms`])}</td><td>${time(l[`${key}_p95_ms`])}</td></tr>`;
  return `${title}<div class="aid-meters">
    ${meter("Duty cycle", l.duty_cycle_pct, `${HINTS.duty}. Green from 80%, red below 50%.`, toneOf(l.duty_cycle_pct, 80, 50), `${whole(l.controlled_frames)} of ${whole(l.total_frames)} frames`)}
    ${meter("Gap", l.gap_pct, "Gap: share of the game's time that passed while our code was not ready with the next order. Green to 20%, red above 50%.", toneOf(l.gap_pct, 20, 50), `${whole(l.gap_frames)} frames`)}
    ${meter("Carry", l.carry_continuity_pct, `Carry continuity: how often a held key, such as walking on, stayed held until the next order. After ${LONG_GAP} frames without orders the game lets go and the character stops. Green from 95%, red below 80%.`, toneOf(l.carry_continuity_pct, 95, 80), `${whole(l.carry_drops)} of ${whole(l.carry_steps)} dropped`)}
    ${meter("Think pause", l.think_pause_pct, "Think pause: share of the time in which the character stood still for an answer.", "", `stood ${known(l.stand_by_s) ? time(l.stand_by_s * 1000) : DASH}`)}
    </div>
    <table class="aid-times"><thead><tr><th scope="col">${whole(l.steps)} steps</th><th scope="col" title="Half of the steps were faster than this (p50)">Typical</th><th scope="col" title="One step in twenty was slower than this (p95)">Slow</th></tr></thead><tbody>
    ${row("Cadence", "cadence", "Cadence: time from one order to the game to the next.")}
    ${row("Overhead", "step_overhead", "Overhead: time our code needs for a step beyond the game's own time.")}
    ${row("Observation", "obs_build", "Observation: time to put together what the character sees and knows. Part of the overhead.")}
    ${row("Picture", "shot", "Picture: time to take and pack the picture of a step. Part of the overhead.")}
    ${row("Log writing", "log_io", "Log writing: time to write the step to disk. Part of the overhead.")}
    </tbody></table>`;
}

const both = (values, key) => `${time(values[`${key}_p50_ms`])} <small>/ ${time(values[`${key}_p95_ms`])}</small>`;

function triggers(list) {
  const rows = Object.entries(list && typeof list === "object" ? list : {}).filter(([, n]) => known(n)).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return "";
  return `<h4>Why it was asked</h4><ul class="aid-why">${rows.slice(0, 5).map(([why, n]) => `<li><span title="${esc(why)}">${esc(plain(why))}</span><b>${whole(n)}×</b></li>`).join("")}${
    rows.length > 5 ? `<li>And ${rows.length - 5} more reasons</li>` : ""}</ul>`;
}

function layersPart(layers) {
  const p = layers?.planner || {}, a = layers?.arbiter_situation || {}, o = layers?.overrides || {};
  const block = (title, badges, values, rows, more = "") =>
    `<div class="aid-layer"><h4>${title}<span>${badges.map(badge).join("")}</span></h4>${measured(values) ? lines(rows) + more : '<p class="aip-note">Nothing measured for this time.</p>'}</div>`;
  const failed = known(p.errors) || known(p.timeouts) ? `${whole(p.errors)} / ${whole(p.timeouts)}` : DASH;
  return `<h3>Who decided</h3><div class="aid-layers">
    ${block("Planner", ["plan"], p, [
      p.model ? ["Model", esc(p.model), "The model that makes the plans"] : null,
      ["Asked", whole(p.calls), "How often a new plan was asked for"],
      ["Answer time", both(p, "latency"), "Typical / slow time until a plan came. The character plays on meanwhile"],
      ["In the queue", time(p.queue_wait_p50_ms), "Typical time a question waited before the planner took it"],
      ["Errors / timeouts", p.errors || p.timeouts ? `<span class="tone-text-warn">${failed}</span>` : failed, "Questions that failed, and questions that took too long"],
      ["Plans dropped", whole(p.invalidations), "Plans thrown away because the situation had changed"],
      ["Tokens in / out", `${whole(p.tokens_in)} / ${whole(p.tokens_out)}`, "What the planner read, and what it wrote"],
      ["Cost", cost(p.cost_usd), "What the planner cost in this time"],
    ], triggers(p.triggers))}
    ${block("Decision + Arbiter", ["decision", "arbiter"], a, [
      ["Decisions", whole(a.total), "All decisions about the next move"],
      ["Straight from the plan", `${whole(a.plan_hits)}${known(a.plan_hit_rate_pct) ? ` <small>${percent(a.plan_hit_rate_pct)}</small>` : ""}`, "Decisions that took the next step of the plan"],
      ["Model asked", whole(a.llm_calls), "Decisions for which the decision model was asked"],
      ["By a rule", whole(a.arbiter_preempts), "Decisions a rule of our code made before the model"],
      ["Waited for it", both(a, "llm_wait"), "Typical / slow time the decision model needed"],
      ["Sure", known(a.sure_p50) ? percent(a.sure_p50 * 100) : DASH, "How sure the model typically was of its choice"],
      ["Overtaken", whole(a.overtaken), "Answers that came too late: the situation had changed"],
      ["Tokens in", whole(a.tokens_in), "What the decision model read"],
      ["Cost", cost(a.cost_usd), "What the decision model cost in this time"],
    ])}
    ${block("Reflex + Overrides", ["reflex", "skill"], o, [
      ["Reflexes", whole(o.reflex_slices), "Quick reactions in the middle of a move, without asking a model"],
      ["Went on", whole(o.onward_steps), "Times the character simply went on with what it was doing"],
      ["Skill steps", whole(o.skill_steps), "Steps in which our code carried out a decision"],
      ["Replans from a picture", whole(o.vision_replans), "New plans asked for because the picture showed something wrong"],
      ["Fallbacks", o.fallbacks ? `<span class="tone-text-warn">${whole(o.fallbacks)}</span>` : whole(o.fallbacks), "Times no answer came and our code took a safe move"],
    ])}</div>`;
}

/** The log runs forward in time. Newest first, also if a collector turns it round. */
function newestFirst(list) {
  const rows = (Array.isArray(list) ? list : []).filter((r) => r && typeof r === "object");
  const first = rows[0], last = rows.at(-1);
  const backward = known(first?.turn) && known(last?.turn) && first.turn > last.turn;
  return (backward ? rows : rows.reverse()).slice(0, MOST_DECISIONS);
}

function decisionRow(r) {
  const why = String(r.why || ""), label = String(r.action_label || "");
  // Often the label is the reason once more, only longer, or the bare code. Then the action itself tells what was done.
  const same = (why && (label.startsWith(why) || why.startsWith(label))) || label === r.action?.type;
  const title = (same ? "" : label) || actionWords(r.action).turn || capital(label) || "No action";
  const result = outcomeWords(typeof r.outcome === "string" ? r.outcome : "", r.action);
  const gap = known(r.gap_frames) && r.gap_frames > 0;
  const meta = [
    known(r.turn) ? `<span>Turn ${esc(r.turn)}</span>` : "",
    `<span>${esc(moment(r.at, r.t_ms))}</span>`,
    known(r.sure) ? `<span title="How sure the model was of this choice">${percent(r.sure * 100)} sure</span>` : "",
    gap ? `<span${r.gap_frames >= LONG_GAP ? ' class="tone-text-warn"' : ""} title="Frames of the game that passed without orders before this one">${whole(r.gap_frames)} gap frame${r.gap_frames === 1 ? "" : "s"}</span>` : "",
    r.carry_dropped === true ? '<span class="tone-text-bad" title="The gap was so long that the game let go of the held keys: the character stopped">Keys dropped</span>' : "",
    result.text ? `<span${result.tone ? ` class="tone-text-${result.tone}"` : ""}>${esc(result.text)}</span>` : "",
  ].filter((html) => html && html !== "<span></span>");
  return `<li>${badge(r.layer)}<b title="${esc(label || title)}">${esc(title)}</b><span class="aid-took" title="${esc(`How long the decision took${r.model ? ` (${r.model})` : ""}`)}">${time(r.latency_ms)}</span>
    ${why ? `<p title="${esc(why)}">${esc(why)}</p>` : ""}<div class="aid-meta">${meta.join("")}</div></li>`;
}

function timelinePart(list) {
  const rows = newestFirst(list);
  return `<h3>Newest decisions</h3>${rows.length ? `<ol class="aid-log">${rows.map(decisionRow).join("")}</ol>` : '<p class="aip-note">None yet.</p>'}`;
}

function fluidityPart(fluidity) {
  if (!fluidity || typeof fluidity !== "object" || !measured(fluidity)) return "";
  const f = fluidity;
  const grace = known(f.carry_grace_frames) ? `${whole(f.carry_grace_frames)}f (${Math.round((f.carry_grace_frames * 1000) / 60)} ms)` : DASH;
  const deg = (v) => (known(v) ? `${v < 10 ? Number(v.toFixed(1)) : Math.round(v)}°/s` : DASH);
  const fdeg = (v) => (known(v) ? `${Number(v.toFixed(2))}°/f` : DASH);
  return `<h3>Fluidity &amp; turning</h3><div class="aid-meters">
    ${meter("Zero-gap steps", f.zero_gap_pct, "Share of steps started inline before the next game frame (gap = 0). Green from 75%, red below 40%.", toneOf(f.zero_gap_pct, 75, 40), `${whole(f.zero_gap_steps)} steps`)}
    ${meter("Smooth turns", f.smooth_turn_pct, "Share of turning steps distributed smoothly across multiple frames without 1-frame camera snaps. Green from 85%, red below 50%.", toneOf(f.smooth_turn_pct, 85, 50), `${whole(f.turn_steps)} turn steps`)}
    ${meter("Oscillation", f.oscillation_pct, "Share of carried walk steps reversing yaw direction sharply (sign flips >= 15 counts). Green to 10%, red above 30%.", toneOf(f.oscillation_pct, 10, 30), `${whole(f.yaw_sign_flips)} flips`)}
    </div>${lines([
      ["Turn rate", `${deg(f.turn_rate_p50_deg_s)} <small>/ ${deg(f.turn_rate_p95_deg_s)}</small>`, "Typical / slow peak camera yaw speed in degrees per second"],
      ["Max frame step", fdeg(f.max_frame_step_p95_deg), "95th-percentile single-frame yaw step in degrees (old snap cap was 11.46°/f)"],
      ["Moving think glide", known(f.glide_think_s) ? time(f.glide_think_s * 1000) : DASH, "Time spent gliding smoothly forward while the decision model answered instead of braking to a stop"],
      ["Carry grace", grace, "Maximum uncontrolled gap before the shim releases carried movement keys"],
    ])}`;
}

/** [key, html] parts, as in ai_panels.js: the viewer replaces only the parts that changed. */
export function decisionsPanel(d) {
  const stats = d.decision_stats;
  if (!stats) return [["none", `<p class="aip-note">${d.session?.active === false ? "This session kept no decision statistics." : "No decision statistics yet."}</p>`]];
  const shown = stats[span] || {};
  const fluid = fluidityPart(stats.fluidity?.[span]);
  return [
    ...(stats.live?.commitment ? [["expedition", expedition(stats.live.commitment)]] : []),
    ["live", livePart(d, stats.live)],
    ["span", spanPart(stats)],
    ["loop", loopPart(shown.loop)],
    ...(fluid ? [["fluidity", fluid]] : []),
    ["layers", layersPart(shown.layers)],
    ["log", timelinePart(stats.recent_decisions)],
  ];
}
