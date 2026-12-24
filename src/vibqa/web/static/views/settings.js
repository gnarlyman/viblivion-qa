/** Settings: where AI session recordings go and how large the video is. */

import { apiGet, cardHead, esc, pageHeader, showToast } from "../api.js";
import { playRequest } from "./ai_start.js";

const HEIGHTS = { 720: "720p", 1080: "1080p", 1440: "1440p", 0: "Game resolution" };

function space(bytes) {
  return bytes >= 1e12 ? `${(bytes / 1e12).toFixed(1)} TB` : `${Math.round(bytes / 1e9)} GB`;
}

function folderLine(status, typed) {
  if (!status.ok) return `<span class="ai-folder-bad">${esc(status.message)}</span>`;
  const elsewhere = status.path.toLowerCase() !== typed.trim().toLowerCase() ? ` · ${esc(status.path)}` : "";
  return `<span class="ai-folder-ok">${status.exists ? "Ready" : "Created when you save"}</span> · ${space(status.free_bytes)} free${elsewhere}`;
}

export async function renderSettings(root) {
  const now = await apiGet("/api/settings/video");
  root.innerHTML = `${pageHeader({ title: "Settings" })}
    <section class="card">${cardHead("AI session video", { sub: "Applies to the next live view or recording" })}
      <form class="settings-form">
        <label for="rec-folder">Recording folder</label>
        <div>
          <input id="rec-folder" class="input mono" type="text" spellcheck="false" autocomplete="off" maxlength="400" required value="${esc(now.folder)}">
          <div class="settings-hint" id="rec-status" aria-live="polite">Checking the folder…</div>
          <div class="settings-hint">Each session gets its own subfolder. Mapped drives and network paths both work.</div>
        </div>
        <label for="rec-fps">Frame rate</label>
        <div><select id="rec-fps" class="select">${now.fps_choices.map((f) =>
          `<option value="${f}" ${f === now.fps ? "selected" : ""}>${f} frames per second</option>`).join("")}</select></div>
        <label for="rec-height">Largest picture</label>
        <div><select id="rec-height" class="select">${now.height_choices.map((h) =>
          `<option value="${h}" ${h === now.max_height ? "selected" : ""}>${HEIGHTS[h] || h}</option>`).join("")}</select>
          <div class="settings-hint">Larger games are scaled down to this height. Smaller ones keep their size.</div></div>
        <span></span>
        <div><button type="submit" class="btn btn-primary">Save</button></div>
      </form>
    </section>`;
  const form = root.querySelector("form");
  const [folder, fps, height] = ["#rec-folder", "#rec-fps", "#rec-height"].map((s) => form.querySelector(s));
  const status = form.querySelector("#rec-status");
  const button = form.querySelector("button");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    button.disabled = true;
    button.textContent = "Saving…";
    try {
      const body = { folder: folder.value, fps: Number(fps.value), max_height: Number(height.value) };
      status.innerHTML = folderLine(await playRequest("/api/settings/video", body, "PUT"), folder.value);
      showToast("Settings saved");
    } catch (err) {
      status.innerHTML = `<span class="ai-folder-bad">${esc(err.message)}</span>`;
    }
    button.disabled = false;
    button.textContent = "Save";
  });
  // A sleeping NAS can take seconds to answer: the form is usable meanwhile.
  apiGet("/api/settings/video/folder").then((s) => { status.innerHTML = folderLine(s, now.folder); })
    .catch((err) => { status.innerHTML = `<span class="ai-folder-bad">${esc(err.message)}</span>`; });
}
