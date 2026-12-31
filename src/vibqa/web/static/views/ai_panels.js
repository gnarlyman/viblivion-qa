/** The panels beside a watched session: everything about it that is not needed to follow the game.
 * Each panel is a list of [key, html] parts. The viewer replaces only the parts that changed. */

import { esc } from "../api.js";

import { decisionsPanel } from "./ai_decisions.js";
import { clock, size } from "./ai_video.js";
import { PURPOSES, ago, count, duration, money, pace, recordingHref, sessionHref, sessionName, titled, vitalsHtml } from "./ai_shared.js";
import { VERDICTS, capital, didWords, placeWords, plain, resultWords, stopWords } from "./ai_words.js";

export const PANELS = ["Goals", "Decisions", "Character", "Lifetime", "Gear", "Tactics", "Incidents", "Guide", "Run"];

const toned = (text, tone) => `<span${tone ? ` class="tone-text-${tone}"` : ""}>${esc(text)}</span>`;
const number = (v) => (Number.isFinite(v) ? v.toLocaleString() : String(v ?? "–"));

/** One line: name, value, and optionally what it means and how far along it is. `value` and `sub` are HTML. */
function row(name, value = "", { sub = "", share = null, tone = "" } = {}) {
  const pct = Number.isFinite(share) ? Math.round(Math.min(1, Math.max(0, share)) * 100) : null;
  return `<li><div><span>${esc(name)}</span>${value === "" ? "" : `<b>${value}</b>`}</div>
    ${sub ? `<div class="aip-sub">${sub}</div>` : ""}
    ${pct === null ? "" : `<div class="ai-meter${tone ? ` is-${tone}` : ""}" aria-hidden="true"><div style="width:${pct}%"></div></div>`}</li>`;
}

/** Some goals explain themselves to the AI at length. Three lines tell a viewer enough; a click shows the rest. */
function folded(text, key) {
  return text.length <= 220 ? esc(text) : `<details class="aip-fold" data-key="${esc(key)}"><summary><span>${esc(text)}</span></summary></details>`;
}

function section(title, rows, { note = "", columns = false } = {}) {
  const list = rows.filter(Boolean).join("");
  if (!list && !note) return "";
  return `<h3>${esc(title)}</h3>${note ? `<p class="aip-note">${note}</p>` : ""}${list ? `<ul class="aip-rows${columns ? " is-columns" : ""}">${list}</ul>` : ""}`;
}

// ---- Goals ----
function trackedGoal(g) {
  const counted = Number.isFinite(g.target);
  return row(g.goal, counted ? `${esc(number(g.have))} / ${esc(number(g.target))}` : "", {
    sub: g.state === "done" ? "" : folded(String(g.why || g.how || ""), g.goal),
    share: counted && g.state !== "done" ? (g.have ?? 0) / g.target : null,
  });
}

function plannedGoal(g) {
  const check = g.personal_check;
  const name = ({ healing: "Healing potions", level: "Level", gold: "Gold" })[check?.need] || check?.need;
  const target = check && Number.isFinite(check.minimum)
    ? `<br>${toned(`${name}: ${number(check.observed)} of ${number(check.minimum)}${check.met === true ? ", reached" : ""}`, check.met === true ? "ok" : "warn")}${check.source ? ` ${esc(check.source)}` : ""}` : "";
  return row(g.goal, g.difficulty ? `<small>${esc(g.difficulty)} difficulty</small>` : "", { sub: `${folded(String(g.reason || ""), g.goal)}${target}` });
}

function goalsPanel(d) {
  const plan = d.plan, goals = plan?.goals || [];
  const rtPlan = d.rt?.planner_decision;
  const groups = plan?.tracked
    ? [["now", "Working on now"], ["open", "Can do next"], ["later", "Has to wait"], ["done", "Done"]]
    : [["short", "Short term"], ["long", "Long term"]];
  const parts = [];
  if (rtPlan) {
    parts.push(["rt-blackboard", section("Strategic Blackboard (System-2)", [
      row("Active errand", "", { sub: esc(rtPlan.why || rtPlan.intent?.errand || "Explore and exercise doors, cells, and menus") }),
      row("Planner model", esc([rtPlan.provider, rtPlan.model].filter(Boolean).join(" · ")), {
        sub: rtPlan.latency_ms != null ? `Updated at world frame ${esc(number(rtPlan.world_frame))} (${esc(Math.round(rtPlan.latency_ms))} ms)` : "",
      }),
    ])]);
  }
  parts.push(...groups.map(([horizon, title]) => [`goals-${horizon}`,
    section(title, goals.filter((g) => g.horizon === horizon).map(plan?.tracked ? trackedGoal : plannedGoal))]));
  if (!goals.length && !rtPlan) parts.push(["goals-none", '<p class="aip-note">No goals are set yet.</p>']);
  const quest = d.observation?.quest;
  parts.push(["quest", quest?.name ? section("Current quest", [row(quest.name, "", { sub: folded(String(quest.journal || ""), "quest") })]) : ""]);
  const from = plan?.source_session;
  const origin = !goals.length ? "" : plan.tracked ? "Progress is measured from the game and the last save."
    : `${from && from !== d.session.session_id ? `Taken over from <a href="${esc(sessionHref(from))}">${esc(from)}</a>.` : "Set in this session."}${
      Number.isInteger(plan.model_turn) ? ` Last changed on turn ${esc(plan.model_turn)}.` : ""} Priorities and difficulty are the AI's own estimates.`;
  parts.push(["goals-origin", origin ? `<p class="aip-note">${origin}</p>` : ""]);
  parts.push(["instructions", d.goal_text
    ? `<details data-key="instructions"><summary>Full instructions given to the AI</summary><p class="aip-text">${esc(d.goal_text)}</p></details>` : ""]);
  return parts;
}

// ---- Character ----
function characterPanel(d) {
  const c = d.character, s = d.session;
  if (!c) return [["none", `<p class="aip-note">Nothing is known before the first save of this session.${Number.isFinite(s.level) ? ` Level ${esc(s.level)}.` : ""}</p>`]];
  const majors = new Set(c.major_skills || []);
  const skills = Object.entries(c.skills || {});
  const bonuses = c.bonuses || {};
  const pairs = (list) => list.map(([name, value]) => row(name, esc(number(value))));
  const who = [c.name, c.race, c.class_name, Number.isFinite(c.level) ? `level ${c.level}` : ""].filter(Boolean).join(", ");
  const progress = c.skill_advance_count;
  return [
    ["who", section(who || "Character", [
      progress != null ? row(c.ready_to_level_up ? "Ready to level up" : "Major skill increases", `${esc(progress)} / 10`, { share: progress / 10 }) : "",
      c.gold != null ? row("Gold at the last save", `<span class="tone-text-gold">${esc(number(c.gold))}</span>`) : "",
    ], { note: c.specialization ? `${esc(c.specialization)} specialization` : "" })],
    ["attributes", section("Attributes", Object.entries(c.attributes || {}).map(([name, value]) =>
      row(name, `${esc(number(value))}${Number.isFinite(bonuses[name]) ? ` <span class="tone-text-ok">+${esc(bonuses[name])}</span>` : ""}`)),
      { columns: true, note: Object.keys(bonuses).length ? "The + is the estimated gain if chosen at the next level." : "" })],
    ["majors", majors.size ? section("Major skills", pairs(skills.filter(([n]) => majors.has(n))), { columns: true }) : ""],
    ["minors", section(majors.size ? "Minor skills" : "Skills", pairs(skills.filter(([n]) => !majors.has(n))), { columns: true })],
    ["guilds", section("Guilds", (c.guilds || []).map((g) => row(g.name, esc(g.title || `Rank ${g.rank}`))), { note: c.guilds?.length ? "" : "Not in a guild." })],
    ...recordSections(c.records),
    ["source", `<p class="aip-note">From the last save${c.location ? ` at ${esc(c.location)}` : ""}: <span class="mono">${esc(c.node_id)}</span></p>`],
  ];
}

function recordSections(saved) {
  const pairs = (list) => list.map(([name, value]) => row(name, esc(number(value))));
  const records = Object.entries(saved || {});
  const crime = /Killed|Bounty|Murder|Stolen|Pickpocket|Assault|Trespass|Jail|Fame|Infamy/i;
  const craft = /Skill|Training|Potions|Ingredients|Books|Souls|Lock/i;
  return [
    ["combat", section("Combat and crime", pairs(records.filter(([n]) => crime.test(n))), { columns: true })],
    ["training", section("Training and crafts", pairs(records.filter(([n]) => !crime.test(n) && craft.test(n))), { columns: true })],
    ["daily", section("Exploration and daily life", pairs(records.filter(([n]) => !crime.test(n) && !craft.test(n))), { columns: true })],
  ];
}

// ---- Lifetime ----
function lifetimePanel(d, life, error) {
  const notice = error ? '<p class="aip-note">Couldn’t refresh lifetime stats. Retrying…</p>' : "";
  if (!life) return [["loading", notice || '<p class="aip-note" role="status">Tracing saves and retries…</p>']];
  const { history, total, survival, issues } = life;
  const { deaths, places } = survival;
  const first = history[0], current = history.at(-1);
  const c = d.character?.node_id === life.checkpoint ? d.character : null;
  const skills = Object.entries(life.first_skills).filter(([key, value]) =>
    Number.isFinite(value) && Number.isFinite(c?.skills?.[key]));
  skills.sort(([a, x], [b, y]) => (c.skills[b] - y) - (c.skills[a] - x));
  const title = [c?.name || d.session.character_name || d.session.name, c?.level && `Level ${c.level}`, c?.records?.["Days Passed"] != null && `${number(c.records["Days Passed"])} days passed`].filter(Boolean).join(" · ");
  const time = (ms) => duration(ms) || "–";
  const link = (id) => `<a href="${esc(sessionHref(id))}">${esc(id)}</a>`;
  const date = (iso) => Number.isFinite(Date.parse(iso)) ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "";
  const metric = (label, value) => `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`;
  const details = (key, label, content) => `<details data-key="${key}"><summary>${esc(label)}</summary>${content}</details>`;
  const origin = String(first.from).startsWith("new_game:") ? "New game" : String(first.from).startsWith("seed:") ? "Imported save" : "First recorded session";
  const warnings = issues.length ? `<p class="aip-note tone-text-warn">${esc(issues.slice(0, 2).join(" "))}${issues.length > 2 ? ` (+${issues.length - 2} more)` : ""}</p>` : "";
  return [
    ["overview", `${notice}<h3>${esc(title || current.sid)}</h3>
      <dl class="aip-life">${metric("Time on this path", time(total.time_ms))}${metric("Deaths", deaths.length)}
      ${metric("Sessions", history.length)}${metric("Checkpoints", number(life.saves))}</dl>
      <p class="aip-note">${esc(origin)} · ${link(first.sid)}<br>${esc(date(first.started))}</p>${warnings}`],
    ["survival", section("Survival", [
      row(deaths.length ? "Since last death" : "Time alive", time(survival.current_ms)),
      row("Longest streak", time(survival.longest_ms)),
      deaths.length >= 2 && row("Average between deaths", time(survival.average_ms)),
      places.length && row("Most deaths", "", { sub: places.map(([place, count]) => `${esc(place)} ×${count}`).join(" · ") }),
    ], { note: "Includes time spent on failed attempts before a retry." })],
    ["deaths", deaths.length ? details("deaths", `Death history (${deaths.length})`, section("Most recent first", [...deaths].reverse().map((death) => {
      const foes = Object.entries(death.foes).map(([name, n]) => `${esc(name)}${n > 1 ? ` ×${esc(n)}` : ""}`);
      const facts = [death.level && `Level ${death.level}`, date(death.at)].filter(Boolean);
      return row(death.place || "Unknown location", `${time(death.survived_ms)} alive`, {
        sub: [link(death.sid), ...facts.map(esc)].join(" · ") + (foes.length ? `<br>Nearby foes · ${foes.join(", ")}` : ""),
      });
    }))) : ""],
    ["progress", section("Progress", [
      first.first_level && c?.level && row("Level", `${esc(first.first_level)} → ${esc(c.level)}`),
      row("Distinct cells with saves", number(life.cells)),
      ...["Skill Increases", "Training Sessions", "Creatures Killed", "People Killed", "Places Discovered"].map((key) =>
        c?.records?.[key] != null && row(key, esc(number(c.records[key])))),
    ], { note: c?.records && Object.keys(c.records).length ? `Counters at ${esc(c.location || "the latest save")}.` : "Gameplay counters are unavailable for this save." })],
    ["skills", skills.length ? details("skills", "Skill progression", section("First save → latest save",
      skills.map(([key, value]) => row(key, `${value} → ${c.skills[key]}`)))) : ""],
    ["records", c?.records && Object.keys(c.records).length ? details("records", "All saved statistics", recordSections(c.records).map(([, html]) => html).join("")) : ""],
    ["usage", section("Time and AI usage", [
      row("Wall time", time(total.wall_s == null ? null : total.wall_s * 1000)),
      row("Decisions", number(total.turns)), row("Model calls", number(total.calls)),
      row("Input tokens", number(total.input)), row("Output tokens", number(total.output)),
      row("Estimated cost", total.cost == null ? "Unavailable" : money(total.cost)),
    ], { note: "Earlier sessions count only up to the save that was loaded. This session counts through its latest turn." })],
    ["history", details("history", `Session history (${history.length})`, section("Oldest first", history.map((h) => {
      const info = [h.build && `Build #${h.build}`, h.level && `Level ${h.level}`, h.forked_from ? "Fork of " + h.forked_from : h.shared && "Shared starting save", h.earlier_save && "Continued from an earlier save", date(h.started)].filter(Boolean);
      const start = h === first ? origin : h.from;
      const end = h.checkpoint || "No new save";
      return row(h.sid === current.sid ? "This session" : time(h.usage.time_ms), link(h.sid), {
        sub: `${esc(info.join(" · "))}<br>${esc(start)} → ${esc(end)}`,
      });
    })))],
  ];
}

// ---- Gear ----
function worn(name, pct, sub) {
  const known = Number.isFinite(pct);
  return row(name, known ? `${esc(pct)}%` : '<span title="No durability reading at the last save">–</span>',
    { sub, share: known ? pct / 100 : null, tone: !known ? "" : pct < 25 ? "bad" : pct < 75 ? "warn" : "ok" });
}

function gearPanel(d) {
  const eq = d.equipment, o = d.observation || {}, c = d.character;
  const items = Object.entries(d.session.inventory && typeof d.session.inventory === "object" ? d.session.inventory : {});
  const load = o.carry_weight != null ? row("Carried", `${esc(number(Math.round(o.carry_weight)))}${o.carry_capacity ? ` / ${esc(number(Math.round(o.carry_capacity)))}` : ""}`,
    { share: o.carry_capacity ? o.carry_weight / o.carry_capacity : null, tone: o.carry_weight > o.carry_capacity * 0.9 ? "warn" : "" }) : "";
  const parts = eq ? [
    ["weapons", section("Weapon", (eq.weapons || []).map((w) => worn(w.name, w.durability_pct,
      esc(`${w.skill}, damage ${w.damage}, speed ${w.speed}${w.two_handed ? ", two hands" : ""}`))), { note: eq.weapons?.length ? "" : "Unarmed." })],
    ["armor", section("Armor", (eq.armor || []).map((a) => worn(a.name, a.durability_pct,
      esc([capital((a.slots || []).join(", ")), String(a.kind || "").toLowerCase(), `armor ${a.base_armor}`].filter(Boolean).join(", ")))),
    { note: eq.armor?.length ? `${esc(eq.heavy_count ?? 0)} heavy and ${esc(eq.light_count ?? 0)} light pieces, ${esc(eq.base_armor_total ?? 0)} base armor.` : "No armor worn." })],
    ["other", section("Also worn", (eq.other || []).map((x) => row(x.name)))],
  ] : [["none", '<p class="aip-note">What is worn is not known yet.</p>']];
  return [...parts,
    ["load", section("Load", [load])],
    ["items", section("Watched items", items.map(([name, count]) => row(name, esc(number(count)))))],
    ["source", eq ? `<p class="aip-note">Durability is ${c?.turn != null ? `from the save on turn ${esc(c.turn)}` : "not known before the first save"}.</p>` : ""],
  ];
}

// ---- Tactics ----
const ADVICE = { commit: "Fight", guarded_trade: "Fight with care", funnel_or_kite: "Use a narrow spot or back off", disengage: "Get away", heal_now: "Heal now" };
const INTENTS = {
  idle: "standing still", approach: "coming closer", retreat: "running away", cast: "casting", windup: "about to strike", in_reach: "in reach",
  hold_range: "keeping its distance", unreachable: "on another level", dead: "dead",
};

function seconds(v, most) {
  if (!Number.isFinite(v)) return "–";
  return v >= most ? `over ${most} s` : `${v.toLocaleString(undefined, { maximumFractionDigits: 1 })} s`;
}

function bearing(deg) {
  if (!Number.isFinite(deg)) return "";
  const a = Math.abs(deg);
  if (a <= 15) return "straight ahead";
  if (a >= 160) return "behind";
  return `${Math.round(a)}° to the ${deg > 0 ? "right" : "left"}`;
}

/** Somebody a plugin brings has no name here: the model then calls them by their kind. */
const actorName = (h) => (h.name && h.name !== h.type ? h.name : h.type === "NPC_" ? "Someone" : "A creature");

function unaware(h) {
  const where = [Number.isFinite(h.dist) ? `${Math.round(h.dist)} units away` : "", bearing(h.bearing_deg)];
  return row(actorName(h), Number.isFinite(h.health_pct) ? `${esc(h.health_pct)}%` : "", {
    sub: esc(capital([...where, h.asleep ? "asleep" : "has not noticed the character"].filter(Boolean).join(", "))) });
}

function hostile(h) {
  const where = [Number.isFinite(h.dist) ? `${Math.round(h.dist)} units away` : "", bearing(h.bearing_deg),
    Number.isFinite(h.dz) && Math.abs(h.dz) > 60 ? `${Math.round(Math.abs(h.dz))} ${h.dz > 0 ? "above" : "below"}` : ""];
  const doing = [h.intent && (INTENTS[h.intent] || plain(h.intent).toLowerCase()), h.closing_ups ? `closing at ${Math.round(h.closing_ups)} units a second` : "",
    h.threat ? `about ${h.threat.expected_dps} damage a second` : ""];
  return row(actorName(h), Number.isFinite(h.hp) ? `${esc(Math.round(h.hp))} health` : "", { sub: esc(capital([...where, ...doing].filter(Boolean).join(", "))) });
}

/** The places she came through. The open country has only the number of its cell. */
function wayHere(areas) {
  const names = areas.map((x) => (/^[0-9A-F]{8}$/i.test(x) ? "open country" : x));
  return names.filter((x, i) => x !== names[i - 1]).join(" → ");
}

function surroundings(o, d) {
  const body = Object.entries(o.body || {}).filter(([, v]) => v === true).map(([k]) => plain(k).toLowerCase());
  const breath = o.body?.breath_pct;
  const hand = (d.equipment?.weapons || []).map((w) => w.name).join(", ");
  const about = [hand ? `In hand: ${hand}` : "", Number.isFinite(breath) ? `Breath: ${breath}%` : ""].filter(Boolean);
  const t = o.target;
  return [
    o.place || o.cell ? row("Place", esc(o.place || placeWords(d.session.location) || o.cell), { sub: `${o.interior ? "Inside" : "Outside"}${o.cell ? `, cell <span class="mono">${esc(o.cell)}</span>` : ""}${o.pos ? `, position ${esc(o.pos.map((x) => Math.round(x)).join(", "))}` : ""}` }) : "",
    t ? row("Under the crosshair", esc(t.name || (["NPC_", "CREA"].includes(t.type) ? actorName(t) : "Nothing with a name")), { sub: `${t.dead === true ? "Dead" : t.dead === false ? "Alive" : ""}${t.leads_to ? `Leads to ${esc(t.leads_to)}` : ""} <span class="mono">${esc(t.ref || "")}</span>` }) : "",
    body.length || about.length ? row("Body", esc(body.join(", ")), { sub: esc(about.join(", ")) }) : "",
    o.mode ? row("Screen", esc(o.menu ? `${plain(o.menu.kind)} menu` : plain(o.mode)), { sub: (o.menu?.options || []).map((x) => esc(`${x.i}. ${x.label}${x.equipped ? " (worn)" : ""}`)).join("<br>") }) : "",
    o.recent_areas?.length ? row("Way here", "", { sub: esc(wayHere(o.recent_areas)) }) : "",
    o.compass?.length ? row("Compass", "", { sub: esc(o.compass.map((m) => `marker ${m.marker} ${bearing(m.bearing_deg)}${m.through_door ? ", through a door" : ""}`).join("; ")) }) : "",
    o.hud?.length ? row("Game messages", "", { sub: o.hud.map(esc).join("<br>") }) : "",
    o.heard?.length ? row("Heard", "", { sub: o.heard.map(esc).join("<br>") }) : "",
    o.stalled ? row("No progress", "", { sub: esc(o.stalled) }) : "",
  ];
}

/** "readiness.wait_hour_before_advancing" as words. */
function cardWords(id) {
  const parts = String(id).split(".");
  return parts.length > 1 ? `${plain(parts[0])}: ${plain(parts.at(-1)).toLowerCase()}` : plain(id);
}

function tacticsPanel(d) {
  const sit = d.situation, rt = d.rt, o = d.observation || {};
  const b = sit?.belief || {}, ex = sit?.forecast?.exchange || {}, geom = b.combat_geometry || {};
  const foes = b.hostiles || [], waiting = sit?.unaware || [], more = (geom.live_hostiles || 0) - foes.length;
  const parts = [];
  if (rt) {
    const tel = rt.telemetry || {};
    const dec = rt.decision || {};
    const probs = Object.entries(dec.probabilities || {}).sort((a, b2) => Number(b2[1]) - Number(a[1])).slice(0, 6);
    const vqa = Object.entries(dec.visual_qa || {});
    const fpsEst = tel.frame_ms > 0 ? Math.min(120, Math.round(1000 / tel.frame_ms)) : null;
    parts.push(["rt-engine", section("60 Hz Real-Time Telemetry", [
      tel.world_frame != null ? row("World frame", esc(number(tel.world_frame)), {
        sub: tel.frame_ms != null ? `${esc(tel.frame_ms)} ms/frame${fpsEst ? ` (~${esc(fpsEst)} FPS)` : ""}` : "",
      }) : "",
      tel.rss_mb != null ? row("Game memory (RSS)", `${esc(tel.rss_mb)} MB`) : "",
      o.visited_cells != null ? row("Visited cells", esc(number(o.visited_cells))) : "",
      row("Rolling .ess save ring", `${esc(rt.checkpoints_count ?? 0)} / 5 slots`),
      dec.latency_ms != null ? row("Last System-1 latency", `${esc(Math.round(dec.latency_ms))} ms`, {
        sub: esc([dec.provider, dec.model].filter(Boolean).join(" · ")),
      }) : "",
    ])]);
    if (probs.length) {
      parts.push(["rt-probs", section("System-1 Intent Probabilities", probs.map(([id, p]) => {
        const chosen = dec.intent?.id === id;
        return row(chosen ? `★ ${id}` : id, `${esc(Math.round(Number(p) * 100))}%`, {
          share: Number(p),
          tone: chosen ? "ok" : "",
        });
      }))]);
    }
    if (vqa.length) {
      parts.push(["rt-vqa", section("Live Visual QA Probes", vqa.map(([probe, score]) => {
        const v = Number(score) || 0;
        const tone = v >= 0.75 ? "bad" : v >= 0.45 ? "warn" : "ok";
        return row(plain(probe), `${esc(Math.round(v * 100))}%`, { share: v, tone });
      }), { note: "Evaluated asynchronously on live 480p GPU frames with zero simulation pause." })]);
    }
  }
  if (sit) {
    // Without an enemy the forecast holds placeholders (99 seconds to live), not advice.
    parts.push(["advice", foes.length ? section("Advice", [
      ex.recommendation ? row("Recommended", esc(ADVICE[ex.recommendation] || plain(ex.recommendation))) : "",
      row("Time to kill", esc(seconds(ex.ttk_p50_s, 30))), row("Time to die", esc(seconds(ex.ttd_p10_s, 30)), { sub: "Longer in nine of ten simulated fights" }),
      Number.isFinite(ex.p_death_10s) ? row("Chance of dying in 10 s", `${esc(Math.round(ex.p_death_10s * 100))}%`) : "",
      Number.isFinite(ex.expected_hp_loss_3s) ? row("Health lost in 3 s", `about ${esc(Math.round(ex.expected_hp_loss_3s))}`) : "",
      Number.isFinite(ex.survival_margin) ? row("Survival margin", esc(ex.survival_margin)) : "",
    ]) : ""]);
    parts.push(["foes", section("Enemies nearby", [
      ...foes.map(hostile),
      more > 0 ? row(`And ${more} more`) : "",
      foes.length ? row("In reach", esc(geom.in_reach_now ?? 0), { sub: `${esc(geom.in_reach_2s ?? 0)} within 2 seconds, spread over ${esc(Math.round(geom.surround_spread_deg ?? 0))}°` }) : "",
      ...waiting.slice(0, 6).map(unaware),
      waiting.length > 6 ? row(`And ${waiting.length - 6} more who have not noticed the character`) : "",
    ], { note: foes.length || waiting.length ? "" : "None nearby." })]);
    parts.push(["spots", section("Places to fight from", (foes.length ? b.tactical_spots || [] : []).map((p) => row(p.label, esc(p.id),
      { sub: esc(`${p.los_broken ? "Out of sight of enemies" : "In sight of enemies"}, ${p.funnel_cap} can attack at once, score ${p.score}`) })))]);
  }
  parts.push(["around", section("Surroundings", surroundings(o, d))]);
  if (sit?.mode) {
    const reflex = sit.reflex;
    const cards = sit.forecast?.cards || [];
    parts.push(["model", section("Situation model", [
      b.revision != null ? row("Revision", esc(b.revision)) : "",
      reflex ? row("Last quick reaction", reflex.continue_reflex ? "Continued" : "Ended", { sub: esc(plain(reflex.reason)) }) : "",
      cards.length ? row("Active advice cards", "", { sub: cards.map(cardWords).map(esc).join("<br>") }) : "",
    ])]);
    parts.push(["problems", section("Problems found", (sit.anomalies || []).map((a) => row(plain(a.kind), "", { sub: esc(a.detail) })),
      { note: !sit.anomaly_count ? "None." : sit.anomaly_count > (sit.anomalies || []).length ? `${esc(sit.anomaly_count)} in all. The newest:` : "" })]);
  }
  return parts;
}

// ---- Incidents ----
function incidentCardHtml(inc) {
  const urls = inc.urls || {};
  const sevTone = inc.fatal || inc.severity === "critical" || inc.severity === "high" ? "bad" : "warn";
  const posText = Array.isArray(inc.pos) ? inc.pos.map((v) => Math.round(Number(v) || 0)).join(", ") : "";
  const mediaHtml = urls["clip_60s.mp4"]
    ? `<video class="aip-inc-video" controls preload="metadata"${urls["incident_frame.jpg"] ? ` poster="${esc(urls["incident_frame.jpg"])}"` : ""} src="${esc(urls["clip_60s.mp4"])}"></video>`
    : urls["incident_frame.jpg"]
      ? `<img class="aip-inc-img" loading="lazy" src="${esc(urls["incident_frame.jpg"])}" alt="Captured frame for ${esc(inc.incident_id)}">`
      : "";
  const dlLinks = [
    urls["pre_incident.ess"] && `<a class="btn btn-sm" href="${esc(urls["pre_incident.ess"])}?download=1" download>Download .ess save</a>`,
    urls["repro_inputs.txt"] && `<a class="btn btn-sm" href="${esc(urls["repro_inputs.txt"])}?download=1" download>60 Hz inputs</a>`,
    urls["clip_60s.mp4"] && `<a class="btn btn-sm" href="${esc(urls["clip_60s.mp4"])}?download=1" download>60s MP4 clip</a>`,
    urls["incident.json"] && `<a class="btn btn-sm" href="${esc(urls["incident.json"])}" target="_blank" rel="noopener">JSON</a>`,
  ].filter(Boolean).join("");
  const reproHtml = inc.repro_markdown
    ? `<details class="aip-repro" data-key="repro-${esc(inc.incident_id)}">
        <summary>Standalone Oblivion64.exe reproduction steps</summary>
        <pre class="aip-pre">${esc(inc.repro_markdown)}</pre>
        <button type="button" class="btn btn-sm" data-copy-repro="${esc(inc.incident_id)}">Copy repro steps</button>
      </details>`
    : "";

  return `<article class="aip-inc-card">
    <div class="aip-inc-head">
      <b class="tone-text-${sevTone}">${esc(plain(inc.kind || "incident"))}</b>
      <span class="mono small">${esc(inc.incident_id)} · ${esc(ago(inc.at))}</span>
    </div>
    <p class="aip-text">${esc(inc.summary || "")}</p>
    ${mediaHtml}
    <ul class="aip-rows">
      ${inc.cell_id ? row("Location", esc(inc.cell_name || inc.cell_id), { sub: `Cell <span class="mono">${esc(inc.cell_id)}</span>${posText ? ` at (${esc(posText)})` : ""}, frame ${esc(number(inc.world_frame))}` }) : ""}
      ${inc.crash_at || inc.exit_code ? row("Fault / Exit", `<span class="mono">${esc(inc.crash_at || inc.exit_code)}</span>`, { sub: inc.dump_path ? `<span class="mono">${esc(inc.dump_path)}</span>` : "" }) : ""}
      ${inc.build?.id != null ? row("Build", `#${esc(inc.build.id)}`, { sub: esc([inc.build.label, (inc.build.git_sha || "").slice(0, 10)].filter(Boolean).join(" · ")) }) : ""}
    </ul>
    ${reproHtml}
    ${dlLinks ? `<div class="aip-inc-links">${dlLinks}</div>` : ""}
  </article>`;
}

function crashParts(d, report) {
  const build=d.session.build_id;
  if (!build) return [];
  const link=`<a href="#builds?build=${encodeURIComponent(build)}">Build #${esc(build)} stability</a>`;
  const dumps=report?.extra?.filter(p=>p.sid===d.session.session_id)||[];
  return [["crash-evidence",section("Game crash evidence",[
    row("Build history",link),
    ...dumps.map(p=>row(p.issue||"Windows dump",toned(p.at||p.code,"warn"),{
      sub:esc([p.code,p.state,ago(p.end),"No matching game exit"].join(" · ")),
    })),
  ])]];
}

function incidentsPanel(d) {
  const list = Array.isArray(d.incidents) ? d.incidents : [];
  if (!list.length) {
    if (d.session.soak) {
      return [["watchdog-ok", section("4-Layer Split-Clock QA Watchdog", [
        row("Status", toned("0 incidents caught", "ok")),
        row("Rolling .ess save ring", `${esc(d.rt?.checkpoints_count ?? 0)} / 5 slots`),
        row("60s RAM video ring", "Active (H.264 MP4 on trigger)"),
        row("Monitored failure classes", "", {
          sub: "Unhandled crashes & WER dumps · Main-thread freezes (>8s) · Vulkan RHI render hangs (>8s) · Infinite cell loads (>35s) · Screen fade softlocks (>25s) · Physics fall-through OOB · Console errors & Visual QA probes",
        }),
      ])]];
    }
    return [["none", '<p class="aip-note">No watchdog incidents recorded for this session.</p>']];
  }
  return list.slice().reverse().map((inc) => [`inc-${inc.incident_id}`, incidentCardHtml(inc)]);
}

// ---- Guide ----
export function sourceLink(source) {
  const label = source?.attribution || source?.file || "Walkthrough source";
  try {
    const url = new URL(source.url);
    if (["http:", "https:"].includes(url.protocol)) {
      return `<a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>`;
    }
  } catch { /* Older sessions may have no citation. */ }
  return source?.attribution || source?.file ? esc(label) : "";
}

export function pageOrigin(hint, driver) {
  const reasons = {
    start: "Session start", arrival: "Area entry", speech: "Dialogue or notification match", locked: "Locked door in current area",
    stuck: "Blocked route", requested: driver === "external" ? "Operator requested" : driver === "mock" ? "Script requested" : "AI requested",
  };
  const origin = Object.hasOwn(reasons, hint.reason ?? "") ? reasons[hint.reason] : "Reference";
  return esc(origin) + (hint.query ? `: “${esc(hint.query)}”` : "");
}

function walkthrough(g, archived, source, previous) {
  const hint = g ? g.hint : archived;
  const from = sourceLink(g?.source || source);
  const cited = from ? `<p class="aip-note">Source: ${from}</p>` : "";
  if (!hint && g?.reference) {
    return section("Walkthrough", [], { note: "Read on demand. No page was sent this turn." })
      + (previous ? `<h3>Last page sent, on turn ${esc(previous.turn)}</h3><p class="aip-note">${pageOrigin(previous.hint, previous.driver)}, page ${esc(previous.hint.page)}</p>
        <p class="aip-text">${esc(previous.hint.instruction)}</p>` : "") + cited;
  }
  if (!hint) return section("Walkthrough", [], { note: g ? "Finished. No further hints." : "This session has no walkthrough." });
  const timing = g ? `Sent for turn ${esc(g.turn)}` : "After the last turn";
  if (hint.page) return `<h3>Guide page ${esc(hint.page)} of ${esc(hint.total)}</h3><p class="aip-note">${timing}. ${pageOrigin(hint, g?.driver)}</p>
    <p class="aip-text">${esc(hint.instruction)}</p>${cited}`;
  const trigger = g?.trigger;
  const when = trigger ? `Seen at sample ${esc(trigger.seq)}: ${esc(trigger.evidence)}` : g?.restored ? "Resumed from the saved objective" : g ? "First objective" : "";
  return `<h3>Walkthrough step ${esc(hint.step)} of ${esc(hint.total)}</h3>
    <div class="ai-meter" aria-hidden="true"><div style="width:${Math.round(((Number(hint.step) - 1) / Math.max(1, Number(hint.total))) * 100)}%"></div></div>
    <p class="aip-note">${timing}. ${when}</p><p class="aip-text">${esc(hint.instruction)}</p>
    ${g?.until ? `<p class="aip-note"><b>Next step when</b> ${esc(g.until)}</p>` : ""}
    ${trigger?.skipped?.length ? `<p class="aip-note">Skipped checks: ${esc(trigger.skipped.join(", "))}</p>` : ""}${cited}`;
}

function share(value) {
  return Number.isFinite(value) ? `${Math.round(value * 1000) / 10}%` : "";
}

export function adviceDetails(hint) {
  const sid = hint.source?.session_id;
  const level = share(hint.confidence);
  return `<p class="aip-text">${esc(hint.advice || "")}</p>
    ${hint.expected ? `<p class="aip-note"><b>Expected</b> ${esc(hint.expected)}</p>` : ""}
    ${sid ? `<p class="aip-note"><b>Learned in</b> <a href="${esc(sessionHref(sid))}">${esc(sid)}</a>${hint.source.turn == null ? "" : `, turn ${esc(hint.source.turn)}`}</p>` : ""}
    ${level ? `<p class="aip-note"><b>Confidence</b> ${level}${hint.status ? `, ${esc(hint.status)}` : ""}</p>` : ""}`;
}

function guidePanel(d, previous) {
  const latest = d.latest;
  const current = d.guidance || latest?.guidance;
  const driver = d.session.driver;
  const hint = d.breadcrumb, review = d.breadcrumbs_review, batch = d.breadcrumb_batch;
  const changes = Array.isArray(review?.changes) ? review.changes : [];
  return [
    ["walkthrough", `<div class="ai-guidance">${walkthrough(current && { driver, ...current }, d.observation?.walkthrough || latest?.after_hint, d.guide_source, previous)}</div>`],
    ["learned", `<h3>Learned advice</h3>${hint?.advice ? `<p class="aip-note">Shown on turn ${esc(hint.turn)}</p>${adviceDetails(hint)}` : '<p class="aip-note">None shown this turn.</p>'}${
      batch ? `<p class="aip-note">${esc(batch.available)} pieces of advice available, batch <span class="mono">${esc(String(batch.sha256).slice(0, 8))}</span></p>` : ""}`],
    ["review", changes.length ? section("What this run taught", changes.map((c) => row(c.advice || c.id, `${share(c.before) || "–"} → ${share(c.after) || "–"}`, {
      sub: [c.shown_turn == null ? "" : `Turn ${esc(c.shown_turn)}`, esc(c.status || ""), c.live_state && c.live_state !== c.outcome ? `the live result was ${esc(c.live_state)}` : "", esc(c.reason || "")].filter(Boolean).join(", "),
    })), { note: review.batch_size ? `Confidence over ${esc(review.batch_size)} runs. The evidence is from this run.` : "" }) : ""],
  ];
}

// ---- Run ----
function limits(s) {
  const turn = s.now?.turn ?? s.model_turns ?? s.turn ?? 0;
  const bar = (name, used, most, show) => (most ? row(name, `${esc(show(used ?? 0))} of ${esc(show(most))}`, { share: (used ?? 0) / most }) : used ? row(name, esc(show(used))) : "");
  return section("Limits", [
    bar("Real time", s.wall_s == null ? null : s.wall_s * 1000, s.wall_limit_s ? s.wall_limit_s * 1000 : null, duration),
    bar("Time in game", s.t_ms, s.max_active_ms, duration),
    bar("Turns", turn, s.max_turns, number),
  ], { note: s.unlimited ? "No limits: it plays until it is stopped." : "" });
}

function resultPart(d) {
  const s = d.session, v = d.verdict;
  if (s.active || !v) return "";
  const result = resultWords(s);
  const goal = v.verdict && Object.hasOwn(VERDICTS, v.verdict) ? VERDICTS[v.verdict] : null;
  return section("Result", [
    row("How it went", toned(result.text, result.tone), { sub: esc(didWords(s.outcome_headline)) }),
    v.verdict ? row("Goal", goal ? toned(goal[0], goal[1]) : esc(plain(v.verdict)), { sub: s.gate ? `Check: <span class="mono">${esc(s.gate)}</span>` : "" }) : "",
    s.stop_reason ? row("Why it stopped", "", { sub: `${esc(stopWords(s.stop_reason))} <span class="mono">${esc(s.stop_reason)}</span>` }) : "",
    s.finished_at ? row("Ended", esc(ago(s.finished_at)), { sub: esc(new Date(s.finished_at).toLocaleString()) }) : "",
  ]) + `<h3>At the end</h3><div class="ai-vitals">${vitalsHtml(s.vitals ?? { hp: s.hp })}</div>`;
}

function recordingsPart(d, view) {
  const list = [...(d.recordings || [])].reverse();
  const saved = view.saved && !list.some((r) => r.path === view.saved.path) ? [view.saved, ...list] : list;
  return section("Recordings", [
    view.recording ? row("Recording now", esc(`${clock(view.recorded)}${view.recording.bytes ? `, ${size(view.recording.bytes)}` : ""}`), { sub: esc(view.recording.path || "") }) : "",
    ...saved.filter((r) => r.state !== "recording").map((r) => row(r.state === "error" ? "Stopped with an error" : clock(r.seconds ?? 0), esc(size(r.bytes)),
      { sub: r.state === "saved" && r.path ? `<a href="${recordingHref(r.path.split(/[\\/]/).pop())}">Watch recording</a> · <span class="mono">${esc(r.path)}</span>`
        : esc(r.error || r.path || "") })),
  ], { note: `${saved.length || view.recording ? "" : "None yet. "}<a href="#settings">Folder and quality</a>` });
}

function runPanel(d, previous, view, ask) {
  const s = d.session;
  const isRt = s.soak;
  const build = [s.build_label, s.build_sha].filter(Boolean).join(", ");
  const link = (href, label, extra = "") => `<a class="btn btn-block" href="${esc(href)}"${extra}>${label}</a>`;
  const hasPlanner = s.planner_driver && s.planner_driver !== "off";
  return [
    ["result", resultPart(d)],
    ["limits", limits(s)],
    ["setup", `<div class="ai-stats">${section("Setup", [
      s.goal ? row("Goal", esc(s.goal)) : "",
      s.alignment ? row("Moral compass", esc(titled(s.alignment))) : "",
      s.model ? row(isRt ? "Decision model (S1)" : "Model", esc(s.model)) : "",
      s.driver ? row(isRt ? "Decision provider" : "Driver", esc(s.driver)) : "",
      hasPlanner ? row("Planner (S2)", esc([s.planner_driver, s.planner_model].filter(Boolean).join(" · "))) : "",
      row("Decisions", esc(d.decision_mode || "classic")),
      isRt && s.vision_mode ? row("Live vision & QA", esc(s.vision_mode)) : "",
      isRt && s.cadence_mode ? row("Cadence", esc(s.cadence_mode)) : "",
      isRt && Number.isFinite(s.world_frames) ? row("World frames (60 Hz)", esc(number(s.world_frames))) : "",
      isRt ? row("QA incidents caught", s.incidents_count > 0 ? toned(String(s.incidents_count), "warn") : "0") : "",
      s.build_id != null ? row("Game build", esc(s.build_id), { sub: esc(build) }) : "",
      d.prompt_file ? row("Prompt", esc(d.prompt_file)) : "",
      row("Session", esc(s.session_id), { sub: esc(s.label || "") }),
      s.guide_step ? row("Guide step", esc(s.guide_step)) : "",
      Number.isFinite(s.level) ? row("Level", esc(s.level)) : "",
      s.updated_at ? row("Last sign of life", esc(ago(s.updated_at))) : "",
    ])}</div>`],
    ["calls", callsPart(s.decisions)],
    ["recordings", recordingsPart(d, view)],
    ["links", `<div class="aip-actions">${s.checkpoint_id && s.campaign ? link(`#ai?start=1&from=${encodeURIComponent(s.checkpoint_id)}`, "Continue from last save") : ""}${
      isRt ? link(`#ai?start=1&mode=rt-play${s.build_id != null ? `&build=${encodeURIComponent(s.build_id)}` : ""}`, "Start another 60 Hz RT run") : ""}${
      d.timeline_url ? link(d.timeline_url, "Open the timeline", ' target="_blank" rel="noopener"') : ""}</div>`],
    ["stop", !s.active ? "" : ask.stopping ? '<div class="aip-actions"><button type="button" class="btn btn-block" disabled>Stopping…</button></div>'
      : ask.open ? `<div class="aip-ask"><p>Stop ${esc(sessionName(s))}? Saved checkpoints are kept.</p>
          <div><button type="button" class="btn aip-stop" data-do="stop">Stop run</button><button type="button" class="btn" data-do="keep">Keep running</button></div></div>`
        : '<div class="aip-actions"><button type="button" class="btn btn-block btn-danger-ghost" data-do="ask">Stop run…</button></div>'],
  ];
}

/** How hard the decision model is worked, and with what. */
function callsPart(c) {
  if (!c) return "";
  return `<div class="ai-stats">${section("Decision model calls", [
    row("Calls", count(c.calls), { sub: esc([pace(c), c.busiest_minute ? `${c.busiest_minute} in the busiest minute` : ""].filter(Boolean).join(", ")) }),
    ...Object.entries(c.for).map(([key, n]) => row(PURPOSES[key] || key, count(n))),
    row("Tokens", count(c.tokens), { sub: `${count(c.per_call)} per call` }),
    row("Cost", money(c.usd)),
  ])}</div>`;
}

/** `ctx`: { previous: the last guide page sent, view: the live video, ask: the stop question } */
export function panelParts(name, d, ctx) {
  switch (name) {
    case "Goals": return goalsPanel(d);
    case "Decisions": return decisionsPanel(d);
    case "Character": return characterPanel(d);
    case "Lifetime": return lifetimePanel(d, ctx.lifetime, ctx.lifeError);
    case "Gear": return gearPanel(d);
    case "Tactics": return tacticsPanel(d);
    case "Incidents": return [...crashParts(d, ctx.crashData), ...incidentsPanel(d)];
    case "Guide": return guidePanel(d, ctx.previous);
    default: return runPanel(d, ctx.previous, ctx.view, ctx.ask);
  }
}

// ---- what one earlier turn has to tell beyond its reason and result ----
const LEARNED = {
  followed: "Advice followed", verified: "Expected result seen", failed: "Expected result did not come", ignored: "Advice ignored", inconclusive: "Result unclear",
};

export function turnExtras(ev) {
  const g = ev.guidance;
  const hint = g ? g.hint : ev.after_hint;
  const out = [];
  if (ev.heard?.length) out.push(`<p class="aip-heard">${ev.heard.map((line) => `“${esc(line)}”`).join("<br>")}</p>`);
  if (ev.care) out.push(`<p class="aip-note"><b>Recovery</b> ${esc(ev.care.hp_before)} → ${esc(ev.care.hp_after)} health, ${esc(plain(ev.care.outcome).toLowerCase())}</p>`);
  if (hint) {
    const head = hint.page ? `${pageOrigin(hint, g?.driver || (ev.actor === "human" ? "external" : ""))}, page ${esc(hint.page)} of ${esc(hint.total)}`
      : `${g ? "Hint sent" : "Hint after the turn"}: step ${esc(hint.step)} of ${esc(hint.total)}${ev.guide_change ? ` → ${ev.next_hint ? esc(ev.next_hint.step) : "end"}` : ""}`;
    out.push(`<details data-key="hint"><summary>${head}</summary><p class="aip-text">${esc(hint.instruction)}</p>
      ${g?.until ? `<p class="aip-note"><b>Next step when</b> ${esc(g.until)}</p>` : ""}
      ${ev.guide_change ? `<p class="aip-note">Seen at sample ${esc(ev.guide_change.seq)}: ${esc(ev.guide_change.evidence)}</p>` : ""}
      ${ev.next_hint ? `<p class="aip-note"><b>Next hint</b> ${esc(ev.next_hint.instruction)}</p>` : ""}
      ${sourceLink(g?.source) ? `<p class="aip-note">Source: ${sourceLink(g?.source)}</p>` : ""}</details>`);
  }
  if (ev.breadcrumb?.advice) out.push(`<details data-key="advice"><summary>Learned advice shown</summary>${adviceDetails(ev.breadcrumb)}</details>`);
  (Array.isArray(ev.breadcrumb_events) ? ev.breadcrumb_events : []).forEach((event, i) => {
    out.push(`<details data-key="learned-${i}"><summary>${Object.hasOwn(LEARNED, event.state ?? "") ? LEARNED[event.state] : "Advice updated"}${event.shown_turn == null ? "" : `, shown on turn ${esc(event.shown_turn)}`}</summary>
      ${adviceDetails(event)}${event.reason ? `<p class="aip-note"><b>Because</b> ${esc(event.reason)}</p>` : ""}</details>`);
  });
  const facts = [
    ev.hp !== undefined ? `${Math.round(ev.hp)} health after it` : "",
    ev.inventory && typeof ev.inventory === "object" ? Object.entries(ev.inventory).map(([k, v]) => `${k} ${v}`).join(", ") : "",
  ].filter(Boolean).join(", ");
  if (facts) out.push(`<p class="aip-note">${esc(facts)}</p>`);
  return out.join("");
}
