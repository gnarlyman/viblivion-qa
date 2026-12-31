/** Settings: providers, Twitch, AI session recordings and the mods that scenarios download from Nexus Mods. */

import { apiGet, cardHead, esc, pageHeader, showToast } from "../api.js";
import { playRequest } from "./ai_start.js";

const HEIGHTS = { 720: "720p", 1080: "1080p", 1440: "1440p", 0: "Game resolution" };
const NEXUS_KEYS = "https://www.nexusmods.com/users/myaccount?tab=api%20access";

function space(bytes) {
  if (bytes >= 1e12) return `${(bytes / 1e12).toFixed(1)} TB`;
  return bytes >= 1e9 ? `${Math.round(bytes / 1e9)} GB` : `${Math.max(1, Math.round(bytes / 1e6))} MB`;
}

const bad = (message) => `<span class="ai-folder-bad">${esc(message)}</span>`;

function folderLine(status, typed, absent = "Created when you save") {
  if (!status.ok) return bad(status.message);
  const elsewhere = status.path.toLowerCase() !== typed.trim().toLowerCase() ? ` · ${esc(status.path)}` : "";
  return `<span class="ai-folder-ok">${status.exists ? "Ready" : absent}</span> · ${space(status.free_bytes)} free${elsewhere}`;
}

/** Runs `work` while the button is disabled and shows `label`. */
async function busy(button, label, work) {
  const text = button.textContent;
  button.disabled = true;
  button.textContent = label;
  try {
    await work();
  } finally {
    button.disabled = false;
    button.textContent = text;
  }
}

export async function renderSettings(root) {
  root.innerHTML = `${pageHeader({ title: "Settings" })}<section class="card" id="twitch"></section><section class="card"></section><section class="card"></section><section class="card"></section>`;
  const [twitch, providersCardEl, video, mods] = root.querySelectorAll("section");
  await Promise.all([twitchCard(twitch), providersCard(providersCardEl), videoCard(video), modsCard(mods)]);
}

async function providersCard(card) {
  let state;
  try {
    state = await apiGet("/api/settings/providers");
  } catch (err) {
    card.innerHTML = `${cardHead("AI Providers, Subscriptions & API Tokens")}<div class="settings-hint">${bad(err.message)}</div>`;
    return;
  }

  const paint = (data) => {
    const remote = location.protocol !== "https:" && !["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
    const harnessRows = (data.harnesses || []).map((h) => `
      <div class="settings-line" style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid var(--border, #2a2d35);">
        <div>
          <b>${esc(h.label)}</b> <span class="muted small mono">(${esc(h.id)})</span>
          <div class="settings-hint">${esc(h.description || "")}</div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="ai-key-status ${h.ready ? "is-ready" : "is-missing"}">${h.ready ? "Ready · Installed CLI" : esc(h.reason || "Missing")}</span>
          <button type="button" class="btn btn-sm" data-test-provider="${esc(h.id)}" ${h.ready ? "" : "disabled"}>Test</button>
        </div>
      </div>`).join("");

    const tokenRows = (data.tokens || []).map((t) => {
      const badge = t.saved ? "Saved on server" : t.environment ? "From server env" : "Not set";
      const linkHtml = t.key_url
        ? ` · <a href="${esc(t.key_url)}" target="_blank" rel="noopener noreferrer">${esc(t.key_url_label || "Get API key")} ↗</a>`
        : "";
      return `
      <form class="settings-token-form" data-env="${esc(t.id)}" style="padding:8px 0;border-bottom:1px solid var(--border, #2a2d35);">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;gap:8px;flex-wrap:wrap;">
          <span><b>${esc(t.label)}</b> <code class="small">${esc(t.id)}</code></span>
          <span class="ai-key-status ${t.available ? "is-ready" : "is-missing"}">${esc(badge)}</span>
        </div>
        <div class="settings-hint" style="margin-bottom:6px;">${esc(t.description)}${linkHtml}</div>
        <div class="ai-key-row">
          <input class="input mono" type="password" autocomplete="new-password" spellcheck="false" maxlength="4096"
            placeholder="${t.saved ? "Paste replacement key" : "Paste API key"}">
          <button type="submit" class="btn btn-sm btn-primary">Save</button>
          <button type="button" class="btn btn-sm btn-ghost" data-clear="${esc(t.id)}" ${t.saved ? "" : "disabled"}>Clear</button>
        </div>
      </form>`;
    }).join("");

    const urls = data.custom_urls || {};
    card.innerHTML = `${cardHead("AI Providers, Subscriptions & API Tokens", {
      sub: "Installed CLI harnesses use your existing subscriptions ($0 API spend). Optional API tokens are stored owner-only on the server and never sent to the game.",
    })}
      ${remote ? '<div class="settings-hint"><span class="ai-launch-warning">Unencrypted non-local connection: enter API tokens directly on the QA host.</span></div>' : ""}
      <div style="margin-bottom:14px;">
        <div class="settings-label" style="font-weight:600;margin-bottom:4px;">Subscription Harnesses (Auto-detected)</div>
        ${harnessRows}
      </div>
      <div style="margin-bottom:14px;">
        <div class="settings-label" style="font-weight:600;margin-bottom:4px;">API Token Vault (Decision & LLM APIs)</div>
        ${tokenRows}
      </div>
      <form id="provider-urls-form" class="settings-form">
        <label for="oa-compat-url">Local / Custom OpenAI URL</label>
        <div>
          <input id="oa-compat-url" class="input mono" type="text" spellcheck="false" maxlength="300" value="${esc(urls.openai_compatible_url || "")}">
          <div class="settings-hint">Used by <code>openai-compatible</code> (e.g. Ollama <code>http://127.0.0.1:11434/v1</code> or vLLM).</div>
        </div>
        <label for="jev-base-url">TypeSafe Jev Base URL</label>
        <div>
          <input id="jev-base-url" class="input mono" type="text" spellcheck="false" maxlength="300" value="${esc(urls.jev_api_url || "")}">
          <div class="settings-hint">Default <code>https://api.typesafe.ai/v1</code> (falls back to OpenRouter if only <code>OPENROUTER_API_KEY</code> is set).</div>
        </div>
        <span></span>
        <div><button type="submit" class="btn">Save endpoints</button></div>
      </form>
      <div style="margin-top:16px;padding-top:12px;border-top:1px solid var(--border, #2a2d35);">
        <div class="settings-label" style="font-weight:600;margin-bottom:6px;">Live Provider Connectivity Probe</div>
        <div class="ai-key-row">
          <select id="provider-probe-select" class="select" style="max-width:340px;">
            ${(data.providers || []).map((p) => `<option value="${esc(p.id)}">${esc(p.label)}${p.ready ? " (ready)" : " (not configured)"}</option>`).join("")}
          </select>
          <button type="button" class="btn" id="provider-probe-btn">Run decision probe</button>
        </div>
        <div class="settings-hint" id="provider-probe-out" aria-live="polite">Sends a 2-option synthetic QA intent choice to verify authentication and latency.</div>
      </div>`;

    for (const f of card.querySelectorAll(".settings-token-form")) {
      f.addEventListener("submit", (e) => {
        e.preventDefault();
        const envName = f.dataset.env;
        const inp = f.querySelector("input");
        if (!inp.value.trim()) return;
        busy(f.querySelector('button[type="submit"]'), "Saving…", async () => {
          const next = await playRequest(`/api/settings/providers/tokens/${encodeURIComponent(envName)}`, { api_key: inp.value }, "PUT");
          paint(next);
          showToast(`${envName} saved`);
        }).catch((err) => showToast(err.message, "error"));
      });
    }
    for (const btn of card.querySelectorAll("[data-clear]")) {
      btn.addEventListener("click", () => {
        const envName = btn.dataset.clear;
        busy(btn, "Clearing…", async () => {
          const next = await playRequest(`/api/settings/providers/tokens/${encodeURIComponent(envName)}`, {}, "DELETE");
          paint(next);
          showToast(`${envName} cleared`);
        }).catch((err) => showToast(err.message, "error"));
      });
    }
    const urlForm = card.querySelector("#provider-urls-form");
    urlForm?.addEventListener("submit", (e) => {
      e.preventDefault();
      busy(urlForm.querySelector("button"), "Saving…", async () => {
        const next = await playRequest("/api/settings/providers/urls", {
          openai_compatible_url: urlForm.querySelector("#oa-compat-url").value,
          jev_api_url: urlForm.querySelector("#jev-base-url").value,
        }, "PUT");
        paint(next);
        showToast("Provider endpoints saved");
      }).catch((err) => showToast(err.message, "error"));
    });

    const probeOut = card.querySelector("#provider-probe-out");
    const runProbe = (btn, pid) => {
      busy(btn, "Testing…", async () => {
        const res = await playRequest(`/api/settings/providers/test/${encodeURIComponent(pid)}`, {});
        const msg = `${res.provider_id} (${res.model || "default"}) · ${res.latency_ms} ms — ${res.detail}`;
        if (probeOut) {
          probeOut.innerHTML = res.ok ? `<span class="ai-folder-ok">${esc(msg)}</span>` : bad(msg);
        }
        showToast(msg, res.ok ? "info" : "error");
      }).catch((err) => {
        if (probeOut) probeOut.innerHTML = bad(err.message);
        showToast(err.message, "error");
      });
    };
    for (const btn of card.querySelectorAll("[data-test-provider]")) {
      btn.addEventListener("click", () => runProbe(btn, btn.dataset.testProvider));
    }
    const probeBtn = card.querySelector("#provider-probe-btn");
    const probeSel = card.querySelector("#provider-probe-select");
    probeBtn?.addEventListener("click", () => {
      if (probeSel?.value) runProbe(probeBtn, probeSel.value);
    });
  };

  paint(state);
}

async function videoCard(card) {
  const now = await apiGet("/api/settings/video");
  card.innerHTML = `${cardHead("AI session video", { sub: "Applies to the next live view or recording" })}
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
    </form>`;
  const form = card.querySelector("form");
  const [folder, fps, height] = ["#rec-folder", "#rec-fps", "#rec-height"].map((s) => form.querySelector(s));
  const status = form.querySelector("#rec-status");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    busy(form.querySelector("button"), "Saving…", async () => {
      const body = { folder: folder.value, fps: Number(fps.value), max_height: Number(height.value) };
      status.innerHTML = folderLine(await playRequest("/api/settings/video", body, "PUT"), folder.value);
      showToast("Settings saved");
    }).catch((err) => { status.innerHTML = bad(err.message); });
  });
  // A sleeping NAS can take seconds to answer: the form is usable meanwhile.
  apiGet("/api/settings/video/folder").then((s) => { status.innerHTML = folderLine(s, now.folder); })
    .catch((err) => { status.innerHTML = bad(err.message); });
}

async function modsCard(card) {
  const now = await apiGet("/api/settings/mods");
  card.innerHTML = `${cardHead("Mods for scenarios", { sub: "Scenarios use exact versions from Nexus Mods. A missing one is downloaded before the game starts." })}
    <div class="settings-form">
      <span class="settings-label" id="nexus-label">Nexus account</span>
      <div id="nexus-account" role="group" aria-labelledby="nexus-label" aria-live="polite"><div class="settings-line">Checking the account…</div></div>
      <label for="mods-folder">Mods folder</label>
      <form id="mods-folder-form">
        <div class="ai-key-row">
          <input id="mods-folder" class="input mono" type="text" spellcheck="false" autocomplete="off" maxlength="400" placeholder="${esc(now.default_folder)}" value="${esc(now.folder)}" ${now.from_environment ? "disabled" : ""}>
          <button type="submit" class="btn" ${now.from_environment ? "disabled" : ""}>Save</button>
        </div>
        <div class="settings-hint" id="mods-status" aria-live="polite">Checking the folder…</div>
        <div class="settings-hint">${now.from_environment
          ? "Set by VIBQA_MODS_DIR on the server."
          : "Needs a local NTFS drive. A new folder starts empty, and the files in the old one stay there."}</div>
      </form>
    </div>
    <div id="mods-list"></div>`;
  const [box, form, status, list] = ["#nexus-account", "#mods-folder-form", "#mods-status", "#mods-list"].map((s) => card.querySelector(s));
  const folder = form.querySelector("input");
  let account = { connected: false, premium: null };
  let timer = 0;

  const showAccount = (next) => {
    account = next;
    box.innerHTML = accountBox(next);
    box.querySelector("form")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const field = event.target.querySelector("input");
      busy(event.target.querySelector("button"), "Connecting…", async () => {
        const body = { api_key: field.value };
        field.value = "";
        showAccount(await playRequest("/api/settings/mods/key", body, "PUT"));
        showToast("Nexus account connected");
        refresh();
      }).catch((err) => { box.querySelector("[data-message]").innerHTML = bad(err.message); });
    });
    box.querySelector("[data-disconnect]")?.addEventListener("click", (event) => {
      busy(event.target, "Disconnecting…", async () => {
        showAccount(await playRequest("/api/settings/mods/key", {}, "DELETE"));
        refresh();
      }).catch((err) => showToast(err.message, "error"));
    });
  };

  const refresh = async () => {
    clearTimeout(timer);
    let data;
    try {
      data = await apiGet("/api/mods");
    } catch (err) {
      list.innerHTML = bad(err.message);
      return;
    }
    if (!card.isConnected) return;
    list.innerHTML = modsTable(data, account);
    if (data.mods.some((m) => working(m))) timer = setTimeout(refresh, 1000);
  };

  list.addEventListener("click", (event) => {
    const button = event.target.closest("[data-fetch]");
    if (!button) return;
    button.disabled = true;
    playRequest(`/api/mods/${encodeURIComponent(button.dataset.fetch)}/fetch`, {})
      .then(refresh, (err) => { button.disabled = false; showToast(err.message, "error"); });
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    busy(form.querySelector("button"), "Saving…", async () => {
      const saved = await playRequest("/api/settings/mods", { folder: folder.value }, "PUT");
      folder.value = folder.value.trim() ? folder.value : saved.path;
      status.innerHTML = folderLine(saved, folder.value);
      showToast("Mods folder saved");
      refresh();
    }).catch((err) => { status.innerHTML = bad(err.message); });
  });

  apiGet("/api/settings/mods/folder").then((s) => { status.innerHTML = folderLine(s, now.folder, "Created at the first download"); })
    .catch((err) => { status.innerHTML = bad(err.message); });
  refresh();
  apiGet("/api/settings/mods/account").then(showAccount)
    .catch((err) => showAccount({ connected: false, message: err.message })).then(refresh);
}

function accountBox({ connected, premium, saved, message }) {
  if (connected) {
    const kind = premium === null ? "" : premium ? " · Premium" : " · Free account";
    const what = premium === null ? esc(message)
      : premium ? "Missing mods are downloaded automatically."
      : "Nexus lets only Premium members download automatically. The list below shows which files to get in the browser.";
    return `<div class="settings-line"><span class="ai-key-status is-ready">Connected${kind}</span>
        ${saved ? '<button type="button" class="btn btn-sm" data-disconnect>Disconnect</button>' : ""}</div>
      <div class="settings-hint">${what}${saved ? "" : " The key comes from NEXUS_API_KEY on the server."}</div>`;
  }
  // The dashboard has no encryption of its own, so a key typed on another device could be read on the network.
  const remote = location.protocol !== "https:" && !["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
  return `<ol class="settings-steps">
      <li><a href="${NEXUS_KEYS}" target="_blank" rel="noopener noreferrer">Open the API keys page on Nexus Mods</a> and sign in.</li>
      <li>Under <b>Personal API Key</b>, request a key or copy the one you have.</li>
      <li>Paste it here and connect.</li>
    </ol>
    <form class="ai-key-row">
      <input class="input" type="password" autocomplete="off" spellcheck="false" required aria-label="Personal API key" placeholder="Personal API key">
      <button type="submit" class="btn btn-primary">Connect</button>
    </form>
    <div class="settings-hint" data-message>${message ? bad(message) : ""}</div>
    <div class="settings-hint">The key is saved on the QA server only, and sent to nobody but Nexus Mods.</div>
    ${remote ? '<div class="settings-hint"><span class="ai-launch-warning">This connection is not encrypted. Open this page on the QA server itself to enter the key.</span></div>' : ""}`;
}

const working = (mod) => mod.state !== "ready" && ["queued", "running"].includes(mod.job?.status);

function modState(mod, byHand, inbox) {
  if (mod.state === "ready") return '<span class="ai-folder-ok">Ready</span>';
  if (working(mod)) {
    return esc(mod.job.waiting_for_worker ? "Waiting: the queue worker is not running" : mod.job.phase || "Waiting for the queue");
  }
  const text = mod.state === "downloaded" ? "Downloaded, not unpacked" : "Not downloaded";
  let why = mod.job?.status === "failed" ? mod.job.error || "The download failed." : "";
  // "Save it in the inbox": the line below the table says how, and with Premium it is out of date.
  if (why.includes(inbox)) why = byHand ? "The file is not in the inbox yet." : "";
  return `${text}${why ? `<div class="settings-hint">${bad(why)}</div>` : ""}`;
}

function modsTable({ mods, inbox }, account) {
  if (!mods.length) return '<div class="settings-hint">No scenario uses a mod yet. Add one with <code>vibqa mods add</code>.</div>';
  const byHand = !(account.connected && account.premium !== false);
  const action = (mod) => mod.state === "downloaded" ? "Unpack" : byHand ? "Check inbox" : "Download";
  const rows = mods.map((mod) => `<tr>
      <td><a href="${esc(mod.url)}" target="_blank" rel="noopener noreferrer">${esc(mod.title)}</a> ${esc(mod.version)}
        ${byHand && mod.state === "missing" ? mod.files.map((f) => `<div class="settings-hint mono">${esc(f)}</div>`).join("") : ""}</td>
      <td class="is-extra" title="${esc(mod.scenarios.join("\n"))}">${mod.scenarios.length}</td>
      <td class="is-extra">${space(mod.size)}</td>
      <td>${modState(mod, byHand, inbox)}</td>
      <td>${mod.state === "ready" ? "" : `<button type="button" class="btn btn-sm" data-fetch="${esc(mod.name)}" ${working(mod) ? "disabled" : ""}>${action(mod)}</button>`}</td>
    </tr>`).join("");
  const missing = mods.some((mod) => mod.state === "missing");
  return `<div class="table-wrap"><table class="data-table mods-table"><thead><tr><th>Mod</th><th class="is-extra">Scenarios</th><th class="is-extra">Size</th><th>Status</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>
    ${byHand && missing ? `<div class="settings-hint">To get one yourself: open the mod's page, download the file named above, save it in <span class="mono">${esc(inbox)}</span> and select Check inbox.</div>` : ""}`;
}

async function twitchCard(card) {
  const path = "/api/settings/twitch";
  const head = cardHead("Twitch broadcast", { sub: "Stream one career at 1080p" });
  let data;
  try {
    data = await apiGet(path);
  } catch (error) {
    card.innerHTML = head + bad(error.message);
    return;
  }
  const cfg = data.settings;
  const check = (id, label) => `<label><input type="checkbox" name="${id}" ${cfg[id] ? "checked" : ""}> ${label}</label>`;
  card.innerHTML = `${head}
    <div class="tw-grid">
      <fieldset class="tw-account">
        <legend>Channel</legend>
        <div class="settings-line"><strong class="tw-channel"></strong>
          <button class="btn" id="tw-disconnect">Disconnect</button></div>
        <div class="tw-connect">
          <label for="tw-client">Public client ID</label>
          <div class="settings-line">
            <input id="tw-client" class="input mono" spellcheck="false" autocomplete="off" maxlength="128">
            <button id="tw-connect" class="btn">Connect Twitch</button>
          </div>
          <div class="settings-hint">Use a public app from the <a href="https://dev.twitch.tv/console/apps" target="_blank" rel="noopener noreferrer">Twitch developer console</a>.</div>
          <div id="tw-code" role="status" hidden>
            <a target="_blank" rel="noopener noreferrer">Open Twitch</a> and approve code <strong class="mono"></strong>.
            <div class="settings-hint">Waiting for approval…</div>
          </div>
          <details><summary>Use a stream key instead</summary>
            <div class="settings-line">
              <input id="tw-key" class="input mono" type="password" autocomplete="new-password" aria-label="Twitch stream key" placeholder="live_…" maxlength="517">
              <button class="btn" id="tw-key-save">Save key</button>
            </div>
            <div class="settings-hint">${window.isSecureContext ? "Stored on the QA server. The saved key is never displayed." : "Use HTTPS or open this page on the QA server to enter a key."}</div>
          </details>
        </div>
      </fieldset>
      <form>
        <fieldset>
          <legend>Broadcast settings</legend>
          <label>Career<select class="select" name="career" required>
            <option value="">Choose a career</option>
            ${data.careers.map(c => `<option value="${esc(c.career)}">${esc(c.character_name || c.career)} · ${esc(c.career)}</option>`).join("")}
          </select></label>
          <div class="settings-hint tw-source"></div>
          <div class="tw-format">
            <label>Layout<select class="select" name="overlay_layout">
              <option value="sidebar">Sidebar · 1440×1080</option>
              <option value="hud">HUD · 1920×1080</option>
            </select></label>
            <label>FPS<select class="select" name="fps"><option>30</option><option>60</option></select></label>
            <label>Video kbps<input class="input" name="bitrate_kbps" required min="2500" max="8000" type="number"></label>
          </div>
          <div class="settings-line">${check("overlay_enabled", "Overlay")}${check("music_enabled", "Music")}${check("prepare_career", "Prepare career")}</div>
          <div class="settings-line"><button class="btn" type="submit">Save settings</button>
            ${check("rollover_now", "Roll over career now")}</div>
          <div class="settings-hint">Rollover asks the running career to switch sessions at its next save.</div>
        </fieldset>
      </form>
    </div>
    <div class="tw-footer">
      <div><strong class="tw-status" role="status"></strong><div class="settings-hint tw-stats"></div></div>
      <button id="tw-stream" class="btn btn-primary"></button>
    </div>
    <div class="tw-error ai-folder-bad" role="alert"></div>`;
  const el = selector => card.querySelector(selector);
  const form = el("form"), fields = form.elements, stream = el("#tw-stream"), code = el("#tw-code");
  for (const id of ["career", "overlay_layout", "fps", "bitrate_kbps"]) fields[id].value = cfg[id];
  el("#tw-key-save").disabled = el("#tw-key").disabled = !window.isSecureContext;
  let working = false, generation = 0, pollTimer;
  function paint() {
    const { auth, state } = data;
    const source = data.careers.find(c => c.career === fields.career.value);
    const wantW = fields.overlay_layout.value === "sidebar" ? 1440 : 1920;
    const wantH = 1080;
    const sizeNote = source?.size?.length === 2
      ? (source.size[0] !== wantW || source.size[1] !== wantH
        ? `${source.size.join("×")} (upscaled until rollover)`
        : source.size.join("×"))
      : "";
    el(".tw-source").textContent = source ? [
      source.session_id, source.build_id && `#${source.build_id}`, sizeNote,
    ].filter(Boolean).join(" · ") : "";
    el(".tw-channel").textContent = auth.connected ? auth.display_name || auth.login || "Stream key saved" : "Not connected";
    el(".tw-channel").classList.toggle("ai-folder-ok", auth.connected);
    el(".tw-connect").hidden = auth.connected;
    el("#tw-disconnect").hidden = !auth.connected && code.hidden;
    el("#tw-disconnect").textContent = auth.connected ? "Disconnect" : "Cancel";
    el("#tw-connect").disabled = !code.hidden;
    const broadcaster = state.character_name || data.careers.find(c => c.career === state.career)?.character_name;
    el(".tw-status").textContent = state.running ? [state.state, broadcaster || state.career, state.holding_slate && "Holding screen"].filter(Boolean).join(" · ") : "Offline";
    el(".tw-status").classList.toggle("ai-folder-ok", state.running);
    const statsEl = el(".tw-stats");
    const dropped = state.dropped_frames || 0;
    const hasSplit = state.encode_dropped_frames != null || state.network_dropped_frames != null;
    const dropLabel = hasSplit
      ? `${dropped} dropped (enc ${state.encode_dropped_frames || 0} · net ${state.network_dropped_frames || 0})`
      : `${dropped} dropped`;
    const fpsLabel = state.actual_fps
      ? `${Number(state.actual_fps).toFixed(1)}/${state.fps || 30} fps`
      : state.fps ? `${state.fps} fps` : "";
    const kbpsLabel = state.actual_kbps
      ? `${Math.round(state.actual_kbps)} kbps`
      : state.bitrate_kbps ? `${state.bitrate_kbps} kbps` : "";
    const p95Label = state.frame_ms_p95 ? `p95 ${Number(state.frame_ms_p95).toFixed(1)} ms` : "";
    const qLabel = state.mux_queue_depth != null ? `q=${state.mux_queue_depth}` : "";
    const totalFrames = (state.frames_sent || 0) + dropped;
    const dropWarn = state.running && (
      (totalFrames > 60 && dropped / totalFrames > 0.01) ||
      (state.mux_queue_depth || 0) > (state.fps || 30)
    );
    statsEl.classList.toggle("ai-folder-bad", dropWarn && !state.last_error);
    statsEl.textContent = state.last_error || (state.running ?
      [
        state.encoder,
        `${Math.floor((state.uptime_s || 0) / 60)} min`,
        fpsLabel,
        kbpsLabel,
        p95Label,
        qLabel,
        dropLabel,
        state.sound_active ? "Audio active" : "No audio",
      ].filter(Boolean).join(" · ")
      : !auth.connected ? "Connect Twitch to go live." : !source ? "Choose a career to broadcast." : "");
    el(".tw-account").disabled = working || state.running;
    form.querySelector("fieldset").disabled = working;
    fields.fps.disabled = working || state.running;
    fields.bitrate_kbps.disabled = working || state.running;
    const dirty = Object.entries(readSettings()).some(([k, v]) => k === "rollover_now" ? v : data.settings[k] !== v);
    form.querySelector('button[type="submit"]').disabled = working || !dirty;
    stream.disabled = working || (!state.running && (!auth.connected || !source || dirty));
    stream.textContent = state.running ? "Stop broadcast" : "Start broadcast";
  }
  function endCode() {
    clearTimeout(pollTimer);
    code.hidden = true;
    code.querySelector("strong").textContent = "";
    code.querySelector("a").removeAttribute("href");
  }
  async function run(task) {
    if (working) return;
    generation++;
    working = true;
    el(".tw-error").textContent = "";
    paint();
    try {
      await task();
    } catch (error) {
      el(".tw-error").textContent = error.message;
    } finally {
      working = false;
      paint();
    }
  }
  function poll(seconds) {
    pollTimer = setTimeout(async () => {
      if (!card.isConnected || code.hidden) return;
      if (working) return poll(seconds);
      pollTimer = null;
      await run(async () => {
        try {
          const result = await playRequest(path + "/oauth/poll", {});
          if (result.pending) return poll(result.interval);
          data.auth = result.auth;
        } finally {
          if (pollTimer === null) endCode();
        }
      });
    }, seconds * 1000);
  }
  el("#tw-connect").onclick = () => run(async () => {
    const result = await playRequest(path + "/oauth/start", { client_id: el("#tw-client").value.trim() });
    code.querySelector("a").href = result.verification_uri;
    code.querySelector("strong").textContent = result.user_code;
    code.hidden = false;
    poll(result.interval);
  });
  el("#tw-disconnect").onclick = () => run(async () => {
    data.auth = (await playRequest(path + "/auth", {}, "DELETE")).auth;
    endCode();
  });
  el("#tw-key-save").onclick = () => run(async () => {
    const stream_key = el("#tw-key").value.trim();
    el("#tw-key").value = "";
    data.auth = (await playRequest(path + "/key", { stream_key }, "PUT")).auth;
    endCode();
  });
  function readSettings() {
    const body = {};
    for (const input of fields) {
      if (input.name) body[input.name] = input.type === "checkbox" ? input.checked :
        ["fps", "bitrate_kbps"].includes(input.name) ? Number(input.value) : input.value;
    }
    return body;
  }
  form.oninput = paint;
  form.onsubmit = event => {
    event.preventDefault();
    run(async () => {
      const saved = await playRequest(path, readSettings(), "PUT");
      data.settings = saved.settings;
      fields.rollover_now.checked = false;
      showToast(saved.handover ? "Settings saved and rollover requested" : "Broadcast settings saved");
    });
  };
  stream.onclick = () => run(async () => {
    data.state = (await playRequest(path + "/stream", { on: !data.state.running })).state;
  });
  paint();
  async function refresh() {
    if (!card.isConnected) return;
    const before = generation;
    try {
      if (!working && !document.hidden) {
        const result = await apiGet(path);
        if (before === generation) {
          data = result;
          if (data.auth.connected) endCode();
          paint();
        }
      }
    } catch {
      el(".tw-stats").textContent = "Unable to refresh broadcast status. Retrying…";
    }
    setTimeout(refresh, 5000);
  }
  setTimeout(refresh, 5000);
}
