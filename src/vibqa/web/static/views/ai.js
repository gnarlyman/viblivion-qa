/** AI Sessions (docs/AI_PLAY_DESIGN.md, "Live AI Sessions page").
 *
 *   #ai            watch the session watched last, or the first live one; without a live one, all sessions
 *   #ai?s=<id>     watch one session (ai_watch.js)
 *   #ai?all=1      all sessions: every live game side by side, and the finished ones
 *   #ai?start=1    start a run (ai_start.js)
 *
 * Slower metadata polls are conditional (ETag / 304), and one stream carries the vitals between them. Images are
 * immutable URLs (browser-cached JPEGs). Nothing here can slow a session or its game. */

import { emptyState, esc, parseHash } from "../api.js";

import { ACTIVE_URL, RECENT_URL, ago, chipHtml, getIfChanged, lastBodies, liveWords, poll, sessionHref, sessionName, setHtml, setText, swapImage, thumb, watchVitals } from "./ai_shared.js";
import { liveView, prepareVideo } from "./ai_video.js";
import { WATCHED_KEY, menuButton, renderWatch } from "./ai_watch.js";
import { actionWords, didWords, outcomeWords, placeWords, plain, resultWords } from "./ai_words.js";

const LIST_MS = 1000;
const MOST_VIDEOS = 4; // each watched game is encoded on this host: more tiles show their newest pictures

// ---- a live game ----
function tileWords(s, view) {
  if (s.state === "waiting_slot") return ["Waiting for a free game slot", s.waiting_reason || ""];
  if (["admitted", "starting", "booting"].includes(s.state)) return ["Starting the game", ""];
  if (s.state === "stopping") return ["Stopping the run", ""];
  if (s.now && !s.now.thinking) return [actionWords(s.now.action, s.now.target).now || "Playing", ""];
  if (s.now?.thinking || view.game?.held) return ["Choosing the next move", ""];
  const last = actionWords(s.last_action).turn;
  return last ? [last, `Last turn: ${outcomeWords(s.last_outcome, s.last_action).text}`] : ["Playing", ""];
}

function tileHtml(s) {
  return `<a class="ai-card" href="${esc(sessionHref(s.session_id))}" data-sid="${esc(s.session_id)}">
    <span class="ai-view-media">
      <img class="ai-live hidden" alt=""><video playsinline muted></video>
      <span class="is-empty">No picture yet</span>
      <span class="ai-over"><span class="ai-chip ai-rec-chip hidden">${chipHtml("Recording", "live")}</span><span class="ai-chip"></span></span>
    </span>
    <span class="ai-card-line"><strong></strong><span class="ai-location"></span></span>
    <span class="ai-card-note"></span>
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
    setText(el.querySelector(".ai-card-note"), note);
    const place = s.location ? `, ${placeWords(s.location).replace(/^(Near|Last) /, (word) => word.toLowerCase())}` : "";
    setText(el.querySelector(".ai-location"), `${sessionName(s)}${place}`);
    const [text, tone] = view.state === "live" ? liveWords(view) : s.state === "playing" ? ["Playing", "live"] : [plain(s.state), "dim"];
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

// ---- finished ones ----
function finishedTable(rows) {
  if (!rows.length) return emptyState("No finished sessions yet");
  return `<div class="ai-table"><table><thead><tr>
    <th scope="col">Session</th><th scope="col">Result</th><th scope="col">What it did</th><th scope="col">Where it ended</th><th scope="col">Level</th><th scope="col">Ended</th>
  </tr></thead><tbody>${rows.map((s) => {
    const result = resultWords(s);
    const why = [s.goal && `Goal: ${s.goal}`, s.verdict, s.stop_reason && `stopped: ${s.stop_reason}`, s.build_id != null && `build ${s.build_id}`].filter(Boolean).join(", ");
    return `<tr>
      <th scope="row"><a href="${esc(sessionHref(s.session_id))}">${s.frame ? `<img loading="lazy" src="${esc(thumb(s.frame, 160))}" alt="">` : "<i></i>"}<span>${esc(sessionName(s))}</span></a></th>
      <td><b${result.tone ? ` class="tone-text-${result.tone}"` : ""} title="${esc(why)}">${esc(result.text)}</b></td>
      <td>${esc(didWords(s.outcome_headline) || "–")}</td>
      <td class="ai-recent-place">${esc(placeWords(s.location) || "–")}</td>
      <td>${esc(s.level ?? "–")}</td>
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
    <header>${menuButton()}<h1 class="page-title">AI Sessions</h1><span class="ai-all-sub"></span><a class="btn btn-primary" href="#ai?start=1">Start run</a></header>
    <section aria-label="Playing now"><div class="ai-grid"></div><div class="ai-none"></div></section>
    <section aria-label="Finished"><h2>Finished</h2><div class="ai-recent"></div></section>
  </div>`;
  root.addEventListener("click", (event) => {
    if (event.target.closest("[data-do=menu]")) window.dispatchEvent(new CustomEvent("vibqa:menu"));
  });
  const sub = root.querySelector(".ai-all-sub");
  const grid = root.querySelector(".ai-grid");
  const updateVitals = watchVitals(root);
  const updateTiles = liveTiles(grid);
  let data = null;
  const apply = (next) => {
    data = next;
    setText(sub, headline(data));
    sub.title = data.slots?.processes == null ? "" : `${data.slots.processes} Oblivion64 running on this computer`;
    updateTiles(data.active);
    updateVitals(data.active);
    setHtml(root.querySelector(".ai-none"), data.active.length ? "" : emptyState("No AI session is running", "Start a run, or continue from a saved session."));
    setHtml(root.querySelector(".ai-recent"), finishedTable(data.recent));
  };
  first ||= (await getIfChanged(RECENT_URL)) || lastBodies.get(RECENT_URL);
  if (first) apply(first);
  poll(root, LIST_MS, async () => {
    const next = await getIfChanged(RECENT_URL);
    if (next) apply(next);
    else if (data) updateTiles(data.active); // a restarted game has a new video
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
