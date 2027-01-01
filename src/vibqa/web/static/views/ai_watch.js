/** Watch one AI session (docs/AI_PLAY_DESIGN.md, "Live AI Sessions page"): the live picture as large as the
 * window allows, beside it what the AI does and why, and the turns so far. Everything else is in panels. */

import { emptyState, esc } from "../api.js";

import { DECISIONS_TITLE, chooseSpan, livePill } from "./ai_decisions.js";
import { PANELS, panelParts, turnExtras } from "./ai_panels.js";
import { ACTIVE_URL, ago, askAgain, characterHtml, chipHtml, compassHtml, count, getIfChanged, lastBodies, liveWords, pace, playingWords, poll, runName, sessionHref, sessionName, setHtml, setText, swapImage, thumb, watchVitals, whenGone } from "./ai_shared.js";
import { clock, liveView, prepareVideo } from "./ai_video.js";
import { actionCode, actionWords, capital, didWords, noteWords, outcomeWords, placeWords, plain, resultWords, stopWords } from "./ai_words.js";

const DETAIL_MS = 500;
const TABS_MS = 2000;
const FINISHED_MS = 10000;
const MAX_TURNS = 300;
const PANEL_KEY = "vibqa.ai.panel";
export const WATCHED_KEY = "vibqa.ai.watched";

const ICONS = {
  menu: '<path d="M3 5.5h14M3 10h14M3 14.5h14"/>',
  pause: '<path d="M5 4h3.5v12H5zM11.5 4H15v12h-3.5z" fill="currentColor" stroke="none"/>',
  play: '<path d="M6 4l10 6-10 6z" fill="currentColor" stroke="none"/>',
  sound: '<path d="M3 7.5h3l4-3.5v12l-4-3.5H3zM13 7.5a3.5 3.5 0 0 1 0 5M15 5a7 7 0 0 1 0 10"/>',
  muted: '<path d="M3 7.5h3l4-3.5v12l-4-3.5H3zM13.5 8l4 4M17.5 8l-4 4"/>',
  full: '<path d="M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4"/>',
  small: '<path d="M7 3v4H3M17 7h-4V3M13 17v-4h4M3 13h4v4"/>',
  close: '<path d="M5 5l10 10M15 5L5 15"/>',
};
const icon = (name) => `<svg viewBox="0 0 20 20" aria-hidden="true">${ICONS[name]}</svg>`;

export const menuButton = () => `<button type="button" class="aiw-icon ai-menu" data-do="menu" aria-label="Dashboard menu" title="Dashboard menu">${icon("menu")}</button>`;

const STARTING = {
  waiting_slot: ["Waiting", "Waiting for a free game slot"], admitted: ["Starting", "Starting the game"], starting: ["Starting", "Starting the game"],
  booting: ["Starting", "Starting the game"], stopping: ["Stopping", "Stopping the run"],
};

function skeleton(sid) {
  return `<div class="aiw">
    <header class="aiw-top">
      ${menuButton()}
      <nav class="aiw-tabs" aria-label="Live sessions"></nav>
      <div class="aiw-links">
        <a href="#ai?all=1">All sessions</a>
        <a class="ai-hall-link ai-recordings-link" href="#ai?recordings=1" aria-label="Recordings" title="Recordings"><svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><rect x="1" y="3" width="18" height="14" rx="3" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M8 6.5v7l5-3.5z" fill="currentColor"/></svg><span>Recordings</span></a>
        <a class="ai-hall-link" href="#ai?hall=1">Hall of Fame</a>
        <a class="ai-hall-link" href="#ai?soak=1">Engine stability</a>
        <a class="btn btn-primary" href="#ai?start=1">Start run</a>
      </div>
    </header>
    <div class="aiw-body">
      <section class="ai-view-media aiw-pic" aria-label="Game picture">
        <img class="ai-live" alt=""><video playsinline muted></video><img class="aiw-past" alt="" hidden>
        <div class="ai-over"><button type="button" class="btn btn-primary aiw-back" data-do="back" hidden>Back to live</button><span class="ai-chip"></span></div>
        <p class="aiw-message" role="status"></p>
      </section>
      <div class="aiw-bar">
        <div class="aiw-play">
          <button type="button" class="aiw-icon" data-do="pause"></button>
          <button type="button" class="aiw-icon" data-do="sound"></button>
          <button type="button" class="aiw-icon" data-do="full"></button>
          <button type="button" class="aiw-record" data-do="record"><i></i><span></span></button>
        </div>
        <div class="aiw-more" role="group" aria-label="More about this session">
          <button type="button" data-panel="" class="aiw-turns-button">Turns</button>
          ${PANELS.map((name) => `<button type="button" data-panel="${name}">${name}</button>`).join("")}
        </div>
      </div>
      <aside class="aiw-side" aria-label="What is happening">
        <div class="aiw-cols">
          <div class="aiw-left">
            <section class="aiw-now">
              <div class="aiw-who"></div>
              <div class="aiw-state"><span></span><span></span>
                <button type="button" class="aiw-unfold" data-do="unfold" aria-expanded="false" aria-controls="aiw-text">More</button></div>
              <div class="aiw-say"><div class="aiw-text" id="aiw-text">
                <h1 class="page-title"></h1>
                <p class="aiw-words"><span class="aiw-why"></span> <span class="aiw-extra"></span></p>
              </div></div>
              <div class="aiw-below">
                <div class="aiw-current">
                  <div class="ai-vitals" data-vitals-id="${esc(sid)}"></div>
                  <div class="aiw-facts"></div>
                </div>
                <div class="aiw-details"></div>
              </div>
            </section>
            <section class="aiw-turns" aria-label="Turns so far"><p class="aiw-empty"></p></section>
          </div>
          <section class="aiw-panel" hidden>
            <div class="aiw-panel-head"><h2></h2><button type="button" class="aiw-icon" data-do="close" aria-label="Close and show turns" title="Close and show turns">${icon("close")}</button></div>
            <div class="aiw-panel-body"></div>
          </section>
        </div>
        <nav class="aiw-switch" aria-label="Other live sessions"></nav>
      </aside>
    </div>
  </div>`;
}

function turnRow(ev) {
  const result = outcomeWords(ev.outcome, ev.action, ev.target);
  return `<button type="button" class="aiw-turn" data-turn="${esc(ev.model_turn)}" aria-pressed="false">
    ${ev.frame_url ? `<img loading="lazy" src="${esc(ev.frame_url)}" alt="">` : "<i></i>"}
    <span><span>${esc(actionWords(ev.action, ev.target).turn || "No action")}</span><small${result.tone ? ` class="tone-text-${result.tone}"` : ""}>${esc(result.text)}</small></span>
    <b>${esc(ev.model_turn)}</b></button>`;
}

function sentence(text) {
  const s = capital(text);
  return s && !/[.!?…”"]$/.test(s) ? `${s}.` : s;
}

/** Older servers do not report the current turn themselves. The decision log then tells it, without names. */
function currentTurn(d) {
  if (d.session.now) return d.session.now;
  const decision = d.situation?.decision;
  if (!decision) return null;
  const done = Number(d.latest?.model_turn ?? -1); // turns count from 0
  return Number(decision.turn) > done ? decision : { turn: done + 1, thinking: true };
}

/** What the column beside the picture says. */
function nowWords(d, past, view) {
  const s = d.session;
  const isRt = s.soak;
  const unit = isRt ? "Decision" : "Turn";
  const units = isRt ? "decisions" : "turns";
  const of = s.max_turns ? ` of ${Number(s.max_turns).toLocaleString()}` : "";
  if (past) {
    const result = outcomeWords(past.outcome, past.action, past.target);
    return { state: isRt ? "Earlier decision" : "Earlier turn", tone: "dim", turn: `${unit} ${past.model_turn}${of}`, title: actionWords(past.action, past.target).now, why: sentence(past.why),
      extra: result.text ? ["Result:", sentence(result.text), result.tone] : null };
  }
  const last = d.latest;
  if (!s.active) {
    const result = resultWords(s);
    return { state: `Ended ${ago(s.finished_at || s.updated_at)}`.trim(), tone: "dim", turn: `${s.model_turns ?? s.turn ?? 0} ${units}`, title: result.text, titleTone: result.tone,
      why: sentence(didWords(s.outcome_headline)), extra: s.stop_reason ? ["Why it stopped:", sentence(stopWords(s.stop_reason))] : null };
  }
  if (Object.hasOwn(STARTING, s.state ?? "")) {
    const [state, title] = STARTING[s.state];
    return { state, tone: "warn", turn: isRt ? "60 Hz RT" : "", title, why: sentence(s.waiting_reason) };
  }
  const lastWords = last ? `${actionWords(last.action, last.target).turn}${last.outcome ? `: ${outcomeWords(last.outcome, last.action, last.target).text.toLowerCase()}` : ""}.` : "";
  const held = !!view.game?.held;
  let now = currentTurn(d);
  // Classic sessions log a turn only when it is over. The standing game tells that the next one is being chosen.
  if (!now && last && held) now = { turn: Number(last.model_turn) + 1, thinking: true };
  if (now?.thinking) {
    return { state: "Thinking", tone: "warn", turn: `${unit} ${now.turn}${of}`, title: "Choosing the next move",
      why: held ? "The game waits until the AI answers." : "", extra: lastWords ? ["Last turn:", lastWords] : null };
  }
  if (now) {
    // Moves the harness makes on its own carry over the note of the last decision: it is not about them.
    const note = now.source && now.source !== "model" ? null : noteWords(now.note);
    const incCount = d.incidents?.length || s.incidents_count || 0;
    const rtExtra = isRt && incCount > 0
      ? ["Watchdog:", `${incCount} QA issue${incCount === 1 ? "" : "s"} captured — open Incidents.`, "warn"]
      : isRt && Number.isFinite(now.latency_ms)
        ? ["Zero-pause:", `${Math.round(now.latency_ms)} ms async decision (${s.driver || "rt-play"}).`]
        : null;
    return { state: playingWords(s), tone: "live", turn: `${unit} ${now.turn}${of}`, title: actionWords(now.action, now.target).now || "Playing", why: sentence(now.why),
      extra: note ? [note.label, note.label === "Expects" ? sentenceEnd(note.text) : sentence(note.text)] : rtExtra };
  }
  if (!last) return { state: s.state === "paused" ? "Paused" : playingWords(s), tone: "live", turn: "", title: isRt ? "Streaming 60 Hz world state" : "Taking the first turn", why: "" };
  const result = outcomeWords(last.outcome, last.action, last.target);
  return { state: isRt ? "60 Hz Live" : "Last finished turn", tone: "live", turn: `${unit} ${last.model_turn}${of}`,
    title: actionWords(last.action, last.target).now, why: sentence(last.why), extra: result.text ? ["Result:", sentence(result.text), result.tone] : null };
}

/** Who is playing: level and name, what kind of character, and the moral compass it keeps for life. */
function whoHtml(d) {
  const s = d.session, c = d.character || {};
  const level = c.level ?? s.level;
  const words = `Level ${level}${c.ready_to_level_up ? `, ready for ${level + 1}` : ""}`;
  return `${characterHtml(level, c.name || s.character_name, words)}<span>${esc([c.race, c.class_name].filter(Boolean).join(", "))}</span>${compassHtml(s.alignment)}`;
}

function sentenceEnd(text) {
  return /[.!?…]$/.test(text) ? text : `${text}.`;
}

function pastDetails(ev) {
  const note = noteWords(ev.note);
  return `${turnExtras(ev)}
    <p class="aip-note">${note ? `<b>${esc(note.label)}</b> ${esc(note.text)}<br>` : ""}<span class="mono">${esc(actionCode(ev.action))}</span></p>`;
}

function tabHtml(s, sid) {
  const place = s.active === false ? "Ended" : placeWords(s.location) || plain(s.state);
  return `<a href="${esc(sessionHref(s.session_id))}" data-sid="${esc(s.session_id)}" title="${esc([sessionName(s), place, runName(s)].filter(Boolean).join(" · "))}"${s.session_id === sid ? ' aria-current="page"' : ""}>
    ${s.frame ? '<img alt="">' : "<i></i>"}<span><b>${esc(sessionName(s))}</b><small>${esc(place)}</small></span></a>`;
}

/** Links keep their element between polls, so their pictures swap without a flash and focus stays. */
function patchLinks(nav, sessions, html, width) {
  const have = new Map([...nav.children].map((el) => [el.dataset.sid, el]));
  for (const [id, el] of have) if (!sessions.some((s) => s.session_id === id)) el.remove();
  sessions.forEach((s, i) => {
    let el = have.get(s.session_id);
    const next = html(s);
    if (!el || el.dataset.look !== next) {
      const t = document.createElement("template");
      t.innerHTML = next.trim();
      const fresh = t.content.firstElementChild;
      const old = el?.querySelector("img");
      if (old?.src && fresh.querySelector("img")) fresh.querySelector("img").src = old.src;
      if (el) el.replaceWith(fresh);
      el = fresh;
      el.dataset.look = next;
    }
    if (nav.children[i] !== el) nav.insertBefore(el, nav.children[i] || null);
    if (s.frame) swapImage(el.querySelector("img"), thumb(s.frame, width));
  });
}

export async function renderWatch(root, sid) {
  root.innerHTML = skeleton(sid);
  localStorage.setItem(WATCHED_KEY, sid);
  const $ = (selector) => root.querySelector(selector);
  const page = $(".aiw"), media = $(".aiw-pic"), still = $(".ai-live"), pastImg = $(".aiw-past");
  const now = $(".aiw-now"), turns = $(".aiw-turns"), panelEl = $(".aiw-panel"), panelBody = $(".aiw-panel-body");
  const button = Object.fromEntries(["pause", "sound", "full", "record", "back"].map((name) => [name, $(`[data-do=${name}]`)]));
  const events = new Map(); // model turn -> event
  const ask = { open: false, stopping: false };
  let data = null, past = null, since = -1, previousPage = null, tabsAt = -Infinity;
  let panel = PANELS.includes(sessionStorage.getItem(PANEL_KEY)) ? sessionStorage.getItem(PANEL_KEY) : "";

  const updateVitals = watchVitals(root);
  const view = liveView(root, media, sid, () => { if (data) paint(); });
  turns.addEventListener("error", (e) => { if (e.target.tagName === "IMG") askAgain(e.target); }, true); // it does not bubble

  // ---- painting ----
  function paintPicture() {
    const s = data.session;
    page.style.setProperty("--ar", view.ratio || 4 / 3);
    if (s.frame && view.state !== "live" && view.state !== "paused") swapImage(still, thumb(s.frame, 640));
    pastImg.hidden = !past?.frame_url;
    if (past?.frame_url) {
      const full = past.frame_url.replace(/([?&])w=\d+(&|$)/, (_, p1, p2) => (p2 ? p1 : ""));
      if (pastImg.dataset.want !== full) { pastImg.src = past.frame_url; swapImage(pastImg, full); } // the small one is there at once
    }
    still.alt = `${s.active ? "Newest" : "Last"} picture of ${sessionName(s)}`;
    pastImg.alt = past ? `Picture after turn ${past.model_turn}` : "";
    const [text, tone] = past ? [`After turn ${past.model_turn}`, "dim"] : !s.active ? [s.frame ? "Last picture" : "No pictures kept", "dim"]
      : !view.can && view.state === "off" ? [s.frame ? "Latest picture" : "No picture yet", "dim"] : liveWords(view);
    setHtml($(".aiw-pic .ai-chip"), chipHtml(text, tone));
    $(".aiw-pic .ai-chip").title = view.game?.held ? "The game waits for the model's next decision."
      : view.game?.speed > 1 ? "The game's clock runs faster during chores." : "";
    button.back.hidden = !past;
    setText(button.back, s.active ? "Back to live" : "Back to the end");
    const old = s.active && !view.can && s.state === "playing" && s.video === false;
    setText($(".aiw-message"), past || !s.active ? "" : view.message || (old ? "This run has no live video. New runs have it." : ""));
  }

  function paintControls() {
    const s = data.session;
    const paused = view.state === "paused";
    button.pause.hidden = button.record.hidden = !s.active;
    button.sound.hidden = !s.active || !view.hasSound;
    button.pause.disabled = !paused && !view.can;
    button.record.disabled = view.busy || (!view.recording && !view.can);
    const dress = (el, name, label) => {
      if (el.dataset.icon !== name) { el.innerHTML = icon(name); el.dataset.icon = name; }
      el.title = label;
      el.setAttribute("aria-label", label);
    };
    dress(button.pause, paused ? "play" : "pause", paused ? "Resume live picture" : "Pause live picture");
    dress(button.sound, view.sound ? "sound" : "muted", view.sound ? "Mute" : "Unmute");
    const full = document.body.classList.contains("ai-full");
    dress(button.full, full ? "small" : "full", full ? "Leave full screen" : "Full screen");
    button.record.classList.toggle("is-on", !!view.recording);
    button.record.setAttribute("aria-pressed", String(!!view.recording));
    setText(button.record.lastElementChild, view.recording ? `Stop recording ${clock(view.recorded)}` : "Record");
    const incCount = data.incidents?.length || s.incidents_count || 0;
    const incBtn = root.querySelector('button[data-panel="Incidents"]');
    if (incBtn) {
      setText(incBtn, incCount > 0 ? `Incidents (${incCount})` : "Incidents");
      incBtn.classList.toggle("has-incidents", incCount > 0);
    }
    for (const el of root.querySelectorAll("[data-panel]")) el.setAttribute("aria-pressed", String(el.dataset.panel === panel));
  }

  function paintNow() {
    const s = data.session;
    const isRt = s.soak;
    const incCount = data.incidents?.length || s.incidents_count || 0;
    const words = nowWords(data, past, view);
    const [state, turn] = now.querySelector(".aiw-state").children;
    setText(state, words.state);
    state.className = `tone-text-${words.tone}`;
    setText(turn, words.turn);
    const title = now.querySelector("h1");
    setText(title, words.title);
    title.className = `page-title${words.titleTone ? ` tone-text-${words.titleTone}` : ""}`;
    title.title = words.title || "";
    setText(now.querySelector(".aiw-why"), words.why || "");
    setHtml(now.querySelector(".aiw-extra"), words.extra ? `<b>${esc(words.extra[0])}</b> <span${words.extra[2] ? ` class="tone-text-${words.extra[2]}"` : ""}>${esc(words.extra[1])}</span>` : "");
    // The soak has no character. Everybody else has this line from the start, so nothing moves when the name is known.
    now.querySelector(".aiw-who").hidden = !!isRt;
    if (!isRt) setHtml(now.querySelector(".aiw-who"), whoHtml(data));
    const place = placeWords(s.location) || data.observation?.place || "";
    setHtml(now.querySelector(".aiw-facts"), `<div><span class="ai-location" title="${esc(place)}">${esc(place)}</span>${
      Number.isFinite(s.gold) ? `<span class="tone-text-gold">${esc(s.gold.toLocaleString())} gold</span>` : ""}</div><p>${[
      isRt && Number.isFinite(s.world_frames) ? `<span>${esc(s.world_frames.toLocaleString())} frames</span>` : "",
      isRt && data.observation?.visited_cells ? `<span>${esc(data.observation.visited_cells)} cells visited</span>` : "",
      incCount > 0 ? `<span class="tone-text-warn">${esc(incCount)} QA incident${incCount === 1 ? "" : "s"}</span>` : "",
      s.decisions ? `<span title="How often the decision model was asked, and what it read">${count(s.decisions.calls)} decision calls${pace(s.decisions) ? `, ${pace(s.decisions)}` : ""}, ${count(s.decisions.tokens)} tokens</span>` : "",
    ].join("")}</p>${livePill(data)}`);
    setHtml(now.querySelector(".aiw-details"), past ? pastDetails(past) : "");
    // Vitals and place are of this moment, not of the earlier turn on show: its details take their room.
    now.classList.toggle("is-past", !!past);
  }

  // A long lineage can take seconds on a cold cache. Keep it off the live turn poll.
  const lifeUrl = "/api/ai/sessions/" + encodeURIComponent(sid) + "/lifetime";
  let lifetime = null, lifeError = false, lifePending = false, lifeNext = 0;
  let shownLife, shownNode, shownError;
  async function refreshLifetime() {
    if (!data || panel !== "Lifetime" || lifePending || performance.now() < lifeNext) return;
    lifePending = true;
    const finished = data.session.active === false;
    try {
      lifetime = (await getIfChanged(lifeUrl)) || lastBodies.get(lifeUrl);
      lifeError = !lifetime;
    } catch {
      lifeError = true;
    } finally {
      lifePending = false;
      lifeNext = performance.now() + (finished && !lifeError ? FINISHED_MS : 4000);
    }
    if (page.isConnected && panel === "Lifetime") paintPanel();
  }

  let crashData=null, crashPending=false, crashNext=0;
  async function refreshCrashes() {
    const build=data?.session?.build_id;
    if (!build || panel!=="Incidents" || crashPending || performance.now()<crashNext) return;
    const url="/api/builds/"+encodeURIComponent(build)+"/stability";
    crashPending=true;
    try {
      const result=(await getIfChanged(url))||lastBodies.get(url);
      crashData=result?.report;
    } catch { /* retry when the WebUI is back */ }
    finally {
      crashNext=performance.now()+(crashData?30000:2500);
      crashPending=false;
    }
    if (page.isConnected && panel==="Incidents") paintPanel();
  }

  let panelInputs;
  let decisionSpan = sessionStorage.getItem("vibqa.ai.span") || "window_60s";
  function paintPanel() {
    page.classList.toggle("has-panel", !!panel);
    panelEl.hidden = !panel;
    if (!panel) { panelInputs = null; return; }
    if (panel === "Lifetime") refreshLifetime();
    if (panel === "Incidents") refreshCrashes();
    const inputs = [panel, data, previousPage, view.state, view.recording, view.busy, view.saved,
      ask.open, ask.stopping, lifetime, lifeError, crashData, decisionSpan];
    if (panelInputs && inputs.every((value, i) => value === panelInputs[i])) return;
    panelInputs = inputs;
    const heading = panel === "Decisions" ? DECISIONS_TITLE : panel;
    setText(panelEl.querySelector("h2"), heading);
    panelEl.setAttribute("aria-label", heading);
    if (panelBody.dataset.shows !== panel) {
      panelBody.replaceChildren();
      panelBody.dataset.shows = panel;
      panelEl.scrollTop = 0;
      shownLife = undefined;
    }
    if (panel === "Lifetime") {
      if (shownLife === lifetime && shownNode === data.character?.node_id && shownError === lifeError) return;
      shownLife = lifetime;
      shownNode = data.character?.node_id;
      shownError = lifeError;
    }
    let parts = panelParts(panel, data, { previous: previousPage, view, ask, lifetime, lifeError, crashData });
    if (!parts.some(([, html]) => html)) parts = [["nothing", '<p class="aip-note">Nothing to show yet.</p>']];
    const have = new Map([...panelBody.children].map((el) => [el.dataset.part, el]));
    parts.forEach(([key, html], i) => {
      let el = have.get(key);
      if (!el) { el = document.createElement("div"); el.dataset.part = key; }
      have.delete(key);
      setHtml(el, html);
      el.hidden = !html;
      if (panelBody.children[i] !== el) panelBody.insertBefore(el, panelBody.children[i] || null);
    });
    for (const el of have.values()) el.remove();
  }

  function paint() {
    paintPicture();
    paintControls();
    paintNow();
    paintPanel();
  }

  function addTurns(list) {
    const fresh = (list || []).filter((e) => Number(e.model_turn) > since);
    if (fresh.length) {
      for (const ev of fresh) {
        events.set(String(ev.model_turn), ev);
        if (ev.guidance?.hint?.page) previousPage = { driver: data.session.driver, ...ev.guidance };
      }
      turns.querySelector(".aiw-empty")?.remove();
      turns.insertAdjacentHTML("afterbegin", fresh.slice().reverse().map(turnRow).join(""));
      since = Math.max(since, ...fresh.map((e) => Number(e.model_turn)));
      while (turns.children.length > MAX_TURNS) {
        events.delete(turns.lastElementChild.dataset.turn);
        turns.lastElementChild.remove();
      }
      data.latest = fresh.at(-1);
    }
    setText(turns.querySelector(".aiw-empty"), data.session.active ? "The turns appear here." : "This session has no turn log.");
  }

  function apply(d) {
    d.latest = data?.latest || null;
    data = d;
    if (root.isConnected) {
      const name = d.session.character_name || d.character?.name;
      const title = name ? `${name} · viblivion-qa` : "viblivion-qa";
      if (document.title !== title) document.title = title;
    }
    if (d.guidance?.hint?.page) previousPage = { driver: d.session.driver, ...d.guidance };
    addTurns(d.events);
    view.sync(d.session, d.recordings);
    paint();
    updateVitals([d.session]);
  }

  function paintTabs(active) {
    const list = [...active].sort((a, b) => a.session_id.localeCompare(b.session_id));
    if (data && !list.some((s) => s.session_id === sid)) list.unshift({ ...data.session, active: false });
    patchLinks($(".aiw-tabs"), list, (s) => tabHtml(s, sid), 160);
    const others = list.filter((s) => s.session_id !== sid);
    patchLinks($(".aiw-switch"), others, (s) => `<a href="${esc(sessionHref(s.session_id))}" data-sid="${esc(s.session_id)}" title="${esc(runName(s))}">
      ${s.frame ? '<img alt="">' : "<i></i>"}<span><b>Switch to ${esc(sessionName(s))}</b><small>${esc(placeWords(s.location) || plain(s.state))}</small></span></a>`, 160);
  }

  // ---- answering clicks ----
  function choose(turn) {
    const next = turn == null ? null : events.get(String(turn));
    past = next && next !== past ? next : null;
    for (const el of turns.querySelectorAll(".aiw-turn")) el.setAttribute("aria-pressed", String(past !== null && el.dataset.turn === String(past.model_turn)));
    now.scrollTop = now.querySelector(".aiw-text").scrollTop = 0;
    paint();
  }

  /** All of the text, in a box over what is below it: nothing moves. */
  function unfold(open = !now.classList.contains("is-open")) {
    const text = now.querySelector(".aiw-text"), el = now.querySelector(".aiw-unfold");
    now.classList.toggle("is-open", open);
    el.setAttribute("aria-expanded", String(open));
    setText(el, open ? "Less" : "More");
    text.tabIndex = open ? 0 : -1;
    text.scrollTop = 0;
  }

  function openPanel(name) {
    panel = name === panel ? "" : name;
    ask.open = false;
    sessionStorage.setItem(PANEL_KEY, panel);
    if (data) { paintControls(); paintPanel(); }
  }

  async function stopRun() {
    ask.stopping = true;
    paintPanel();
    try {
      const { playRequest } = await import("./ai_start.js");
      await playRequest(`/api/ai/sessions/${encodeURIComponent(sid)}/stop`, {});
    } catch (err) {
      ask.stopping = false;
      const { showToast } = await import("../api.js");
      showToast(err.message, "error");
    }
    ask.open = false;
    paintPanel();
  }

  const fullScreen = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    // The whole page goes full screen, not this view: switching to another session replaces the view.
    else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => {});
    else if (media.querySelector("video").webkitEnterFullscreen && view.state === "live") media.querySelector("video").webkitEnterFullscreen(); // iPhone
  };
  const fullChanged = () => {
    document.body.classList.toggle("ai-full", !!document.fullscreenElement);
    if (data) paintControls();
  };

  const actions = {
    menu: () => window.dispatchEvent(new CustomEvent("vibqa:menu")),
    unfold: () => unfold(),
    back: () => choose(null),
    pause: () => { if (past) choose(null); if (view.state === "paused") view.resume(); else view.pause(); },
    sound: () => view.toggleSound(),
    full: fullScreen,
    record: () => view.record(),
    close: () => openPanel(panel),
    span: (el) => {
      decisionSpan = el.dataset.span;
      chooseSpan(decisionSpan);
      paintPanel();
      panelBody.querySelector("[data-span][aria-pressed=true]")?.focus();
    },
    ask: () => { ask.open = true; paintPanel(); panelBody.querySelector("[data-do=keep]")?.focus(); },
    keep: () => { ask.open = false; paintPanel(); panelBody.querySelector("[data-do=ask]")?.focus(); },
    stop: stopRun,
  };
  root.addEventListener("click", async (event) => {
    const copyBtn = event.target.closest("[data-copy-repro]");
    if (copyBtn) {
      const incId = copyBtn.dataset.copyRepro;
      const found = (data?.incidents || []).find((x) => x.incident_id === incId);
      if (found?.repro_markdown) {
        try {
          await navigator.clipboard.writeText(found.repro_markdown);
          const { showToast } = await import("../api.js");
          showToast(`Copied standalone repro for ${incId}`);
        } catch {
          const { showToast } = await import("../api.js");
          showToast("Clipboard unavailable — select and copy manually", "error");
        }
      }
      return;
    }
    const el = event.target.closest("[data-do], button[data-panel], .aiw-turn");
    if (!el) return;
    if (el.dataset.do) actions[el.dataset.do]?.(el);
    else if (el.dataset.panel !== undefined) { if (el.dataset.panel || panel) openPanel(el.dataset.panel || panel); }
    else choose(el.dataset.turn);
  });
  now.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !now.classList.contains("is-open")) return;
    unfold(false);
    now.querySelector(".aiw-unfold").focus();
  });
  media.addEventListener("dblclick", (event) => { if (!event.target.closest("button")) fullScreen(); });
  // Preparing a stream starts a subprocess. Wait for a deliberate hover.
  let hoverLink, hoverTimer;
  function cancelHover() {
    clearTimeout(hoverTimer);
    hoverLink = null;
  }
  root.addEventListener("pointerover", (event) => {
    const link = event.target.closest(".aiw-tabs a, .aiw-switch a");
    if (!link || link === hoverLink || link.dataset.sid === sid) return;
    cancelHover();
    hoverLink = link;
    hoverTimer = setTimeout(() => {
      if (link.isConnected && link === hoverLink) prepareVideo(link.dataset.sid);
    }, 450);
  });
  root.addEventListener("pointerout", (event) => {
    if (hoverLink && !hoverLink.contains(event.relatedTarget)) cancelHover();
  });
  root.addEventListener("pointercancel", cancelHover);
  document.addEventListener("fullscreenchange", fullChanged);
  whenGone(root, () => {
    cancelHover();
    document.removeEventListener("fullscreenchange", fullChanged);
    document.title = "viblivion-qa";
    // Another session keeps the full screen. Any other page leaves it.
    if (!/^#ai\?(.*&)?s=/.test(location.hash) && document.fullscreenElement) document.exitFullscreen();
  });
  fullChanged();

  // ---- following the session ----
  const known = [...(lastBodies.get(ACTIVE_URL)?.active || [])];
  if (known.length) paintTabs(known);
  const url = () => `/api/ai/sessions/${encodeURIComponent(sid)}?since=${since}&limit=${since < 0 ? 120 : 40}`;
  const refreshTabs = async () => {
    tabsAt = performance.now();
    const list = await getIfChanged(ACTIVE_URL);
    if (list) paintTabs(list.active || []);
  };
  try {
    const first = (await getIfChanged(url())) || lastBodies.get(url());
    if (first) apply(first);
  } catch (err) {
    if (err.message.startsWith("404")) {
      root.innerHTML = emptyState(`There is no session called ${esc(sid)}`, '<a href="#ai?all=1">All sessions</a>');
      return;
    }
    setText(now.querySelector("h1"), "Connecting to the server"); // it restarts: the polls below go on asking
  }
  refreshTabs().catch(() => {});
  // A finished session no longer changes: check it rarely (it could only be run again under the same name).
  const ended = () => data?.session?.active === false;
  let askedAt = performance.now();
  poll(root, () => (ended() ? TABS_MS : DETAIL_MS), async () => {
    if (performance.now() - tabsAt >= TABS_MS) await refreshTabs().catch(() => {});
    refreshLifetime();
    refreshCrashes();
    if (ended() && performance.now() - askedAt < FINISHED_MS) return;
    askedAt = performance.now();
    const d = await getIfChanged(url());
    if (d) apply(d);
    else if (data) { view.sync(data.session, data.recordings); paintControls(); }
  });
}
