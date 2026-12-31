/** AI Sessions (docs/AI_PLAY_DESIGN.md, "Live AI Sessions page").
 *
 *   #ai            watch the session watched last, or the first live one; without a live one, all sessions
 *   #ai?s=<id>     watch one session (ai_watch.js)
 *   #ai?all=1      all sessions: every live game side by side, and the finished ones
 *   #ai?recordings=1  browse saved videos, optionally selecting one with &clip=<filename>
 *   #ai?start=1    start a run (ai_start.js)
 *
 * Slower metadata polls are conditional (ETag / 304), and one stream carries the vitals between them. Images are
 * immutable URLs (browser-cached JPEGs). Nothing here can slow a session or its game. */

import { emptyState, esc, parseHash } from "../api.js";

import { ACTIVE_URL, PURPOSES, RECENT_URL, ago, characterHtml, chipHtml, compassHtml, count, duration, getIfChanged, lastBodies, liveWords, money, pace, playingWords, poll, runName, sessionPages, sessionHref, sessionName, setHtml, setText, swapImage, thumb, watchVitals } from "./ai_shared.js";
import { healthStrip } from "./ai_decisions.js";
import { liveView, prepareVideo } from "./ai_video.js";
import { WATCHED_KEY, menuButton, renderWatch } from "./ai_watch.js";
import { actionWords, didWords, outcomeWords, placeWords, plain, resultWords } from "./ai_words.js";

const LIST_MS = 1000;
const MOST_VIDEOS = 4; // each watched game is encoded on this host: more tiles show their newest pictures

// ---- a live game ----
function tileWords(s, view) {
  const isRt = s.soak;
  const rtSub = isRt
    ? [
        "60 Hz zero-pause",
        s.incidents_count > 0 ? `${s.incidents_count} issue${s.incidents_count === 1 ? "" : "s"} caught` : "",
      ].filter(Boolean).join(" · ")
    : "";
  if (s.state === "waiting_slot") return ["Waiting for a free game slot", s.waiting_reason || rtSub];
  if (["admitted", "starting", "booting"].includes(s.state)) return ["Starting the game", rtSub];
  if (s.state === "stopping") return ["Stopping the run", rtSub];
  if (s.now && !s.now.thinking) return [actionWords(s.now.action, s.now.target).now || "Playing", rtSub];
  if (s.now?.thinking || view.game?.held) return ["Choosing the next move", rtSub];
  const last = actionWords(s.last_action).turn;
  return last ? [last, rtSub || `Last turn: ${outcomeWords(s.last_outcome, s.last_action).text}`] : ["Playing", rtSub];
}

function buildTitle(s) {
  return [`Build #${s.build_id}`, s.build_label, s.build_sha].filter(Boolean).join(" · ");
}

function tileHtml(s) {
  return `<a class="ai-card" href="${esc(sessionHref(s.session_id))}" data-sid="${esc(s.session_id)}">
    <span class="ai-view-media">
      <img class="ai-live hidden" alt=""><video playsinline muted></video>
      <span class="is-empty">No picture yet</span>
      <span class="ai-build"></span>
      <span class="ai-over"><span class="ai-chip ai-rec-chip hidden">${chipHtml("Recording", "live")}</span><span class="ai-chip"></span></span>
    </span>
    <span class="ai-card-line"><span class="ai-character"></span><span class="ai-location"></span></span>
    <strong></strong>
    <span class="ai-card-note"></span>
    <span class="ai-health"></span>
    <div class="ai-vitals" data-vitals-id="${esc(s.session_id)}"></div>
  </a>`;
}

/** Keeps one tile per live session, in the order of their names: the server lists the last updated first. */
function liveTiles(grid) {
  const tiles = new Map(); // session -> { el, view, session, seen }
  const assign = () => {
    let left = MOST_VIDEOS;
    for (const el of grid.children) {
      const tile = tiles.get(el.dataset.sid);
      if (!tile) continue;
      const on = tile.seen && !!tile.session.video && left > 0;
      if (on) left -= 1;
      tile.view.want(on);
      tile.view.sync(tile.session);
    }
  };
  const observer = new IntersectionObserver((entries) => {
    for (const { target, isIntersecting } of entries) {
      const tile = tiles.get(target.dataset.sid);
      if (tile) tile.seen = isIntersecting;
    }
    assign();
  }, { rootMargin: "100px" });

  function paint({ el, view, session: s }) {
    const [title, note] = tileWords(s, view);
    setText(el.querySelector("strong"), title);
    const build = el.querySelector(".ai-build");
    setText(build, s.build_id == null ? "" : `#${s.build_id}`);
    const tooltip = s.build_id == null ? "" : buildTitle(s);
    if (build.title !== tooltip) build.title = tooltip;
    setHtml(el.querySelector(".ai-character"), characterHtml(s.level, s.character_name) + compassHtml(s.alignment));
    setText(el.querySelector(".ai-card-note"), note);
    setHtml(el.querySelector(".ai-health"), healthStrip(s.decision_health));
    const place = s.location ? `, ${placeWords(s.location).replace(/^(Near|Last) /, (word) => word.toLowerCase())}` : "";
    setText(el.querySelector(".ai-location"), `${runName(s)}${place}`);
    const [text, tone] = s.incidents_count > 0
      ? [`${s.incidents_count} issue${s.incidents_count === 1 ? "" : "s"}`, "warn"]
      : view.state === "live"
        ? liveWords(view)
        : s.state === "playing"
          ? [playingWords(s), "live"]
          : [plain(s.state), "dim"];
    setHtml(el.querySelector(".ai-chip:not(.ai-rec-chip)"), chipHtml(text, tone));
    el.querySelector(".ai-rec-chip").classList.toggle("hidden", !s.recording && !view.recording);
    el.querySelector(".is-empty").classList.toggle("hidden", !!s.frame || view.state === "live");
    const img = el.querySelector(".ai-live");
    img.classList.toggle("hidden", !s.frame);
    el.querySelector(".ai-view-media").setAttribute("aria-label", `Picture of ${sessionName(s)}`);
    if (view.ratio) el.style.setProperty("--ar", view.ratio);
    if (s.frame && view.state !== "live") swapImage(img, thumb(s.frame, 640));
  }

  return (sessions) => {
    const wanted = new Map(sessions.map((s) => [s.session_id, s]));
    for (const [sid, tile] of tiles) {
      if (wanted.has(sid)) continue;
      observer.unobserve(tile.el);
      tile.el.remove(); // its video ends with it
      tiles.delete(sid);
    }
    [...sessions].sort((a, b) => a.session_id.localeCompare(b.session_id)).forEach((s, i) => {
      let tile = tiles.get(s.session_id);
      if (!tile) {
        const t = document.createElement("template");
        t.innerHTML = tileHtml(s).trim();
        const el = t.content.firstElementChild;
        tile = { el, session: s, seen: false };
        tiles.set(s.session_id, tile);
        grid.insertBefore(el, grid.children[i] || null);
        tile.view = liveView(el, el.querySelector(".ai-view-media"), s.session_id, () => paint(tile), { quiet: true });
        el.addEventListener("pointerenter", () => { if (tile.session.video) prepareVideo(s.session_id); }, { once: true });
        observer.observe(el);
      }
      tile.session = s;
      paint(tile);
    });
    assign();
  };
}

// ---- what the decision model was asked ----
const USAGE_URL = "/api/ai/usage";
const DOING = {
  explore: "Travelling and exploring", fight: "Fighting and healing", talk: "Talking to people",
  gather: "Looting and gathering", work: "Training, crafting, trading",
};

function usageTables(u) {
  if (!u.all.calls) return emptyState("The decision model has not been asked yet");
  const perCall = (v) => (v.calls ? count(Math.round(v.tokens / v.calls)) : "–");
  const table = (title, column, value, rows, hint = "") => `<table><thead><tr><th scope="col"${hint && ` title="${esc(hint)}"`}>${title}</th><th scope="col">Calls</th><th scope="col">Tokens</th><th scope="col">${column}</th><th scope="col">Cost</th></tr></thead>
    <tbody>${rows.map(([name, v]) => `<tr><th scope="row">${esc(name)}</th><td>${count(v.calls)}</td><td>${count(v.tokens)}</td><td>${value(v)}</td><td>${money(v.usd)}</td></tr>`).join("")}</tbody></table>`;
  const when = table("When", "Per call", perCall, [["Last minute", u.minute], ["Last hour", u.hour], ["Today", u.today], ["All time", u.all]]);
  if (!u.doing) return `<div class="ai-usage">${when}</div>`; // an older server
  const shown = Object.keys(DOING).map((key) => [DOING[key], u.doing[key]]).sort((a, b) => b[1].played_s - a[1].played_s);
  const rest = u.all.calls - shown.reduce((n, [, v]) => n + v.calls, 0) - u.doing.stand_by.calls;
  const hint = `Time played is the characters' own, also for steps that needed no model.\nNot in here: ${count(u.doing.stand_by.calls)} calls that chose to stand by${rest > 0 ? `, ${count(rest)} tests, picture checks and late answers` : ""}.`;
  return `<div class="ai-usage">${when}${table("What they were doing, all time", "Time played", (v) => duration(v.played_s * 1000), shown, hint)}</div>`;
}

function callsCell(c) {
  if (!c) return "–";
  const what = Object.entries(c.for).map(([key, n]) => `${PURPOSES[key] || key}: ${count(n)}`);
  const hint = [...what, `${count(c.per_call)} tokens per call`, c.busiest_minute ? `busiest minute: ${c.busiest_minute} calls` : ""].filter(Boolean).join("\n");
  return `<span title="${esc(hint)}">${count(c.calls)} calls${pace(c) ? `, ${pace(c)}` : ""}<small>${count(c.tokens)} tokens, ${money(c.usd)}</small></span>`;
}

// ---- finished ones ----
function finishedTable(rows, words = "") {
  if (!rows.length) return emptyState(words ? `No session has "${words}" in its name` : "No finished sessions yet");
  return `<div class="ai-table"><table><thead><tr>
    <th scope="col">Session</th><th scope="col">Character</th><th scope="col">Result</th><th scope="col">What it did</th><th scope="col">Where it ended</th><th scope="col">Decision model</th><th scope="col">Ended</th>
  </tr></thead><tbody>${rows.map((s) => {
    const result = resultWords(s);
    const isRt = s.soak;
    const why = [isRt && "60 Hz rt-play", s.goal && `Goal: ${s.goal}`, s.verdict, s.stop_reason && `stopped: ${s.stop_reason}`, s.build_id != null && `build ${s.build_id}`].filter(Boolean).join(", ");
    const mode = isRt ? "60 Hz" : s.decision_mode === "rt-play" ? "rt-play" : "";
    const badge = s.build_id == null ? "" : `<span class="ai-build" title="${esc(buildTitle(s))}">#${esc(s.build_id)}</span>`;
    const tagHtml = mode ? ` <span class="ai-rt-tag">${mode}</span>` : "";
    return `<tr>
      <th scope="row"><a href="${esc(sessionHref(s.session_id))}"><span class="ai-recent-preview">${s.frame ? `<img loading="lazy" src="${esc(thumb(s.frame, 160))}" alt="">` : ""}${badge}</span><span>${esc(runName(s))}${tagHtml}</span></a></th>
      <td class="ai-character">${characterHtml(s.level, s.character_name) + compassHtml(s.alignment) || "–"}</td>
      <td><b${result.tone ? ` class="tone-text-${result.tone}"` : ""} title="${esc(why)}">${esc(result.text)}</b></td>
      <td>${esc(didWords(s.outcome_headline) || "–")}</td>
      <td class="ai-recent-place">${esc(placeWords(s.location) || "–")}</td>
      <td class="ai-recent-calls">${callsCell(s.decisions)}</td>
      <td class="ai-recent-when">${esc(ago(s.finished_at || s.updated_at))}</td></tr>`;
  }).join("")}</tbody></table></div>`;
}

function headline(data) {
  const slots = data.slots || {};
  const playing = data.active.length;
  return [playing ? `${playing} playing` : "Nobody is playing",
    slots.in_use == null ? "" : `${slots.in_use} of ${slots.cap ?? 12} game slots in use`,
    slots.sweep_reserved ? `${slots.sweep_reserved} held by sweeps` : ""].filter(Boolean).join(", ");
}

async function renderAll(root, first) {
  root.innerHTML = `<div class="ai-all">
    <header>${menuButton()}<h1 class="page-title">AI Sessions</h1><span class="ai-all-sub"></span>${sessionPages("all")}<a class="btn btn-primary" href="#ai?start=1">Start run</a></header>
    <section aria-label="Playing now"><div class="ai-grid"></div><div class="ai-none"></div></section>
    <section aria-label="Decision model"><h2>Decision model</h2><div class="ai-usage-box"></div></section>
    <section aria-label="Finished"><div class="ai-find"><h2>Finished</h2><input class="input" type="search" maxlength="96" placeholder="Find any session by name" aria-label="Find a session by name" autocomplete="off"><span class="ai-found muted" role="status"></span></div><div class="ai-recent"></div></section>
  </div>`;
  root.addEventListener("click", (event) => {
    if (event.target.closest("[data-do=menu]")) window.dispatchEvent(new CustomEvent("vibqa:menu"));
  });
  const sub = root.querySelector(".ai-all-sub");
  const grid = root.querySelector(".ai-grid");
  const updateVitals = watchVitals(root);
  const updateTiles = liveTiles(grid);
  let data = null;
  // The list has the newest ones only. A search looks through all of them.
  const find = root.querySelector(".ai-find input");
  const found = root.querySelector(".ai-found");
  let asked = 0, timer;
  const search = async () => {
    const words = find.value.trim();
    const id = ++asked;
    if (!words) {
      setText(found, "");
      if (data) setHtml(root.querySelector(".ai-recent"), finishedTable(data.recent));
      return;
    }
    setText(found, "Searching…");
    try {
      const response = await fetch(`/api/ai/find?q=${encodeURIComponent(words)}`);
      if (!response.ok) throw new Error();
      const rows = (await response.json()).recent;
      if (id !== asked || !root.isConnected) return;
      setText(found, rows.length ? `${rows.length} found` : "");
      setHtml(root.querySelector(".ai-recent"), finishedTable(rows, words));
    } catch {
      if (id === asked) setText(found, "The search did not work. Try again.");
    }
  };
  find.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 250); });
  const apply = (next) => {
    data = next;
    setText(sub, headline(data));
    sub.title = data.slots?.processes == null ? "" : `${data.slots.processes} Oblivion64 running on this computer`;
    updateTiles(data.active);
    updateVitals(data.active);
    setHtml(root.querySelector(".ai-none"), data.active.length ? "" : emptyState("No AI session is running", "Start a run, or continue from a saved session."));
    if (!find.value.trim()) setHtml(root.querySelector(".ai-recent"), finishedTable(data.recent));
  };
  const applyUsage = (u) => u && setHtml(root.querySelector(".ai-usage-box"), usageTables(u));
  getIfChanged(USAGE_URL).then((u) => applyUsage(u || lastBodies.get(USAGE_URL))).catch(() => { /* the next poll */ });
  first ||= (await getIfChanged(RECENT_URL)) || lastBodies.get(RECENT_URL);
  if (first) apply(first);
  poll(root, LIST_MS, async () => {
    const next = await getIfChanged(RECENT_URL);
    if (next) apply(next);
    else if (data) updateTiles(data.active); // a restarted game has a new video
    applyUsage(await getIfChanged(USAGE_URL));
  });
}

export async function renderAi(root) {
  const { params } = parseHash();
  if (params.get("start")) {
    const { renderStart } = await import("./ai_start.js");
    return renderStart(root, params.get("from"));
  }
  const sid = params.get("s");
  if (sid) return renderWatch(root, sid);
  if (params.get("soak")) {
    const { renderSoak } = await import("./ai_soak.js");
    return renderSoak(root, params);
  }
  if (params.get("recordings")) {
    const { renderRecordings } = await import("./ai_recordings.js");
    return renderRecordings(root, params);
  }
  if (params.get("hall")) {
    const { renderHall } = await import("./ai_hall.js");
    return renderHall(root, params);
  }
  if (params.get("all")) return renderAll(root);
  const list = (await getIfChanged(ACTIVE_URL)) || lastBodies.get(ACTIVE_URL);
  if (!root.isConnected) return undefined;
  const active = (list?.active || []).map((s) => s.session_id).sort();
  if (!active.length) return renderAll(root);
  const last = localStorage.getItem(WATCHED_KEY);
  const chosen = active.includes(last) ? last : active[0];
  history.replaceState(null, "", sessionHref(chosen)); // a link to what is shown, without another render
  return renderWatch(root, chosen);
}
