/** Saved session videos. Only the selected MP4 is opened on the recording drive. */
import { apiGet, emptyState, esc } from "../api.js";
import { poll, recordingHref, sessionHref, sessionPages, thumb, whenGone } from "./ai_shared.js";
import { clock, size } from "./ai_video.js";
import { menuButton } from "./ai_watch.js";

const date = new Intl.DateTimeFormat(undefined, {dateStyle:"medium", timeStyle:"short"});
const recorded = r => r.started_at && Number.isFinite(Date.parse(r.started_at))
  ? date.format(new Date(r.started_at)) : "Date unknown";
const title = r => r.character || r.label || r.session_id;

function choice(r, current) {
  const image = r.frame ? `<img loading="lazy" alt="" src="${esc(thumb(r.frame, 160))}">` : "";
  return `<button data-clip="${esc(r.id)}" aria-pressed="${r.id === current}">
    <span class="rec-preview">${image}<span>${clock(r.seconds || 0)}</span></span>
    <span class="rec-details"><strong>${esc(title(r))}</strong><span>${esc(r.session_id)}</span>
      <span>${esc(recorded(r))}</span></span></button>`;
}

export async function renderRecordings(root, params) {
  root.innerHTML = `<div class="ai-all rec">
    <header>${menuButton()}<h1 class="page-title">Recordings</h1><span class="ai-all-sub"></span>
      ${sessionPages("recordings")}</header>
    <div class="rec-status muted" role="status">Loading recordings…</div>
    <div class="rec-layout" hidden>
      <section class="rec-player" aria-label="Video player">
        <video controls playsinline preload="metadata"></video>
        <div class="rec-error" role="alert" hidden>Can’t play this file. Check the recording drive or try downloading the MP4.</div>
        <div class="rec-info"></div>
      </section>
      <section class="rec-library" aria-label="Saved recordings">
        <input type="search" class="input" placeholder="Find a character or session" aria-label="Search recordings">
        <div class="rec-list"></div>
        <a class="muted small" href="#settings">Recording settings</a>
      </section>
    </div>
  </div>`;
  const layout = root.querySelector(".rec-layout");
  const status = root.querySelector(".rec-status");
  const video = root.querySelector("video");
  const error = root.querySelector(".rec-error");
  const search = root.querySelector("input");
  const list = root.querySelector(".rec-list");
  let items = [], current = null;

  function showList() {
    const q = search.value.trim().toLowerCase();
    const matches = items.filter(r => [r.session_id, r.character, r.label, recorded(r), r.build]
      .some(value => String(value || "").toLowerCase().includes(q)));
    list.innerHTML = matches.map(r => choice(r, current)).join("") || '<p class="muted">No matching recordings.</p>';
  }

  function select(r, play = false) {
    if (current !== r.id) {
      current = r.id;
      error.hidden = true;
      const url = "/api/ai/recordings/" + encodeURIComponent(current);
      video.src = url;
      video.setAttribute("aria-label", `${title(r)} · ${recorded(r)}`);
      root.querySelector(".rec-info").innerHTML = `<h2>${esc(title(r))}</h2>
        <div class="muted">${esc(recorded(r))} · ${clock(r.seconds || 0)} · ${size(r.bytes)}${r.build ? " · Build #" + esc(r.build) : ""}</div>
        <div class="rec-actions"><a href="${sessionHref(r.session_id)}">Open session · ${esc(r.session_id)}</a>
        <a class="btn btn-sm" href="${url}" download="${esc(r.id)}">Download MP4</a></div>`;
    }
    if (play) {
      video.scrollIntoView({block:"nearest"});
      history.replaceState(null, "", recordingHref(current));
      video.play().catch(() => { /* Native controls and the media error handler remain available. */ });
    }
  }

  search.addEventListener("input", showList);
  list.addEventListener("click", event => {
    const button = event.target.closest("[data-clip]");
    if (!button) return;
    select(items.find(r => r.id === button.dataset.clip), true);
    for (const el of list.querySelectorAll("button")) el.setAttribute("aria-pressed", String(el === button));
  });
  root.querySelector("[data-do=menu]").onclick = () => window.dispatchEvent(new CustomEvent("vibqa:menu"));
  video.addEventListener("error", () => { error.hidden = false; });
  whenGone(root, () => { video.pause(); video.removeAttribute("src"); video.load(); });

  async function refresh() {
    try {
      const data = await apiGet("/api/ai/recordings");
      if (!root.isConnected) return;
      status.hidden = false;
      if (!data.recordings.length) {
        if (current) {
          video.pause();
          video.removeAttribute("src");
          video.load();
          items = [];
          current = null;
        }
        layout.hidden = true;
        status.innerHTML = emptyState("No saved recordings yet",
          'Choose Record in a live session. Finished videos appear here. <a href="#ai">View live sessions</a>');
        return;
      }
      status.hidden = true;
      if (JSON.stringify(items) === JSON.stringify(data.recordings)) return;
      items = data.recordings;
      layout.hidden = false;
      root.querySelector(".ai-all-sub").textContent = `${items.length} saved · ${clock(items.reduce((n, r) => n + (r.seconds || 0), 0))} total`;
      const wanted = current || params.get("clip");
      const row = items.find(r => r.id === wanted);
      if (!row && wanted) {
        status.hidden = false;
        status.textContent = "That recording is unavailable. Showing the latest recording.";
      }
      select(row || items[0]);
      showList();
    } catch {
      status.hidden = false;
      status.textContent = "Couldn’t load the recordings list. Retrying automatically.";
    }
  }
  await refresh();
  poll(root, 15000, refresh);
}
