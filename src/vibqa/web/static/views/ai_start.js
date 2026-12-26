/** Explicit, single-run launches. Only the server chooses executable paths, endpoints and stored credentials. */
import { cardHead, esc, fmtRelative, pageHeader, parseHash } from "../api.js";

const SOAK = "soak_explore"; // rt-play without a character: twelve games in search of crashes
const RT_GOAL = "own_life";

export async function playRequest(path, body, method = "POST") {
  const response = await fetch(path, body ? {
    method, headers: { "Content-Type": "application/json", "X-Vibqa-Action": "play" },
    body: JSON.stringify(body),
  } : { cache: "no-store" });
  const data = await response.json();
  if (!response.ok) {
    const detail = data.detail;
    throw new Error(Array.isArray(detail) ? detail.map(e => `${e.loc.at(-1)} · ${e.msg}`).join(" / ")
      : detail || "The server could not complete this request.");
  }
  return { ...data, pending: response.status === 202 };
}

async function keyRequest(path, method, body) {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", "X-Vibqa-Action": "play" },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail;
    throw new Error(Array.isArray(detail) ? detail.map(e => `${e.loc.at(-1)} · ${e.msg}`).join(" / ")
      : detail || "The server could not update the API key.");
  }
  return data;
}

const providers = {
  "codex-cli": "Codex CLI", "claude-cli": "Claude CLI",
  "openai-compatible": "OpenAI-compatible API", deepseek: "DeepSeek API", mock: "Scripted control",
};
const choices = (values) => values.map(v => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
const title = id => id.replaceAll("_", " ").replace(/\b\w/g, c => c.toUpperCase());
const field = (name, label, control) => `<label class="field" data-field="${name}">
  <span class="field-label">${esc(label)}</span>${control}</label>`;
const select = (name, label, items) => field(name, label,
  `<select class="select" name="${name}">${items}</select>`);
const number = (name, label, value, min, max) => field(name, label,
  `<input class="input" name="${name}" required type="number" value="${esc(value)}" min="${min}" max="${max}">`);

export async function renderStart(root, from) {
  root.innerHTML = pageHeader({ eyebrow: "AI Sessions", title: from ? "Continue from save" : "Start an AI run",
    actions: '<a class="btn" href="#ai?all=1">All sessions</a>' }) +
    '<div class="ai-launch"><div class="muted">Loading builds and goals…</div></div>';
  const panel = root.querySelector(".ai-launch");
  let options, rtOptions = null;
  try {
    [options, rtOptions] = await Promise.all([
      playRequest("/api/ai/start-options" + (from ? `?from_node=${encodeURIComponent(from)}` : "")),
      playRequest("/api/ai/rt-options").catch(() => null),
    ]);
  } catch (err) {
    panel.textContent = err.message;
    return;
  }
  const { builds, goals, drivers, source, defaults, max_recoveries } = options;
  const rtProviders = rtOptions?.providers || [];
  const rtMaxInstances = rtOptions?.max_instances || 12;
  if (rtOptions && !goals.some(g => g.id === SOAK)) {
    const soakGoal = rtOptions.goals?.find(g => g.id === SOAK);
    if (soakGoal) goals.unshift(soakGoal);
  }
  const decisionModes = [
    ...(options.decision_modes || [
      { id: "classic", label: "Classic (default)" },
      { id: "situation-v1", label: "Situation Model v1 (experimental)" },
    ]),
    ...(rtOptions ? [{ id: "rt-play", label: "rt-play: the game never pauses (fast decisions, planner in the background)" }] : []),
  ];
  const rtGroup = (cat, label, role) => {
    const items = rtProviders.filter(p => p.category === cat && p.roles.includes(role));
    return items.length
      ? `<optgroup label="${esc(label)}">${items.map(p =>
          `<option value="${esc(p.id)}">${esc(p.label)}${p.ready ? "" : " (configure in Settings)"}</option>`
        ).join("")}</optgroup>`
      : "";
  };
  const rtS1Options = [
    rtGroup("decision_api", "Dedicated Decision Model APIs ($0 output · API key)", "decision"),
    rtGroup("subscription", "Subscription CLI Harnesses ($0 API spend · structured choice)", "decision"),
    rtGroup("chat_api", "Chat & Local LLM APIs (structured choice)", "decision"),
    rtGroup("builtin", "Zero-Token Deterministic QA Bot", "decision"),
  ].join("");
  const rtS2Options = [
    '<option value="off">Off (Pure System-1 / Fast Soak)</option><option value="same">Same as Decision provider</option>',
    rtGroup("subscription", "Subscription CLI Harnesses ($0 API spend)", "planner"),
    rtGroup("chat_api", "Chat & Local LLM APIs", "planner"),
  ].join("");
  options.key_status ||= {};
  const group = (mode, label) => `<optgroup label="${label}">${goals.filter(g => g.mode === mode)
    .map(g => `<option value="${esc(g.id)}">${esc(title(g.id))}</option>`).join("")}</optgroup>`;
  panel.innerHTML = `<form class="ai-launch-form">
    <section class="card form-stack">
      ${cardHead("Game")}
      ${select("build_id", "Viblivion build", '<option value="">Choose a build</option>' + builds.map(b =>
        `<option value="${b.id}">#${b.id} · ${esc(b.label)}</option>`).join(""))}
      <div class="ai-launch-fields">
        ${select("goal", "Goal", group("new", "Tutorial") + group("save", "Campaign") + group("seed", "Prepared QA saves"))}
        ${select("start", "Starting point", '<option value="new">New game</option><option value="save">Checkpoint</option><option value="seed">Prepared save</option>')}
      </div>
      <div class="ai-launch-goal"></div>
      ${select("alignment", "Moral compass", (options.alignments || []).map(a =>
        `<option value="${esc(a.id)}">${esc(a.label)}</option>`).join("") + '<option value="random">Let chance decide</option>')}
      <div class="ai-launch-creed muted"></div>
      <div class="ai-launch-saves form-stack" hidden>
        ${field("search", "Find a save", '<input class="input" type="search" name="search" maxlength="96" placeholder="Session or checkpoint ID" autocomplete="off">')}
        ${select("from_node", "Checkpoint", "")}
        <div class="ai-launch-place muted" aria-live="polite"></div>
      </div>
    </section>
    <section class="card form-stack">
      ${cardHead("Driver & Decision Architecture")}
      ${select("decision_mode", "Decision mode", decisionModes.map(m =>
        `<option value="${esc(m.id)}">${esc(m.label)}</option>`).join(""))}
      <div class="ai-classic-driver form-stack">
        ${select("driver", "Provider", Object.keys(drivers).map(d =>
          `<option value="${esc(d)}">${esc(providers[d] || d)}</option>`).join(""))}
        <div class="ai-launch-fields">
          ${field("model", "Model ID", '<input name="model" class="input mono" required list="ai-models" maxlength="200" autocomplete="off" placeholder="Enter a model ID">')}
          <datalist id="ai-models"></datalist>
          ${select("plan", "Scripted plan", "")}
          ${select("effort", "Reasoning effort", '<option value="">Server default</option><option value="none" data-deepseek-only>None (non-thinking)</option>' + choices(["minimal", "low", "medium", "high", "xhigh", "max"]))}
        </div>
        <div class="ai-driver-note muted"></div>
        <div class="ai-key-box" hidden>
          <div class="ai-key-head">
            <span class="field-label ai-key-title">API key</span>
            <span class="ai-key-status"></span>
          </div>
          <div class="ai-key-row">
            <input class="input mono" type="password" name="api_key" maxlength="4096" autocomplete="new-password" spellcheck="false" placeholder="Paste a new API key">
            <button type="button" class="btn btn-sm btn-primary ai-key-save">Save key</button>
            <button type="button" class="btn btn-sm btn-ghost ai-key-clear">Clear saved key</button>
          </div>
          <div class="ai-key-help muted small"></div>
          <div class="ai-key-msg muted small" role="status"></div>
        </div>
        <label class="ai-toggle"><input type="checkbox" name="images"> Allow the model to request screenshots</label>
      </div>
      <div class="ai-rt-driver form-stack" hidden>
        <div class="muted small">Configure API tokens or verify CLI subscriptions in <a href="#settings">Settings</a>.</div>
        <div class="ai-launch-fields">
          ${select("rt_decision_provider", "Decision Provider (System-1 Fast Loop)", rtS1Options)}
          ${field("rt_decision_model", "Decision Model ID", '<input name="rt_decision_model" class="input mono" list="rt-s1-models" maxlength="200" autocomplete="off" placeholder="Provider default">')}
          <datalist id="rt-s1-models"></datalist>
        </div>
        <div class="ai-launch-fields">
          ${select("rt_vision", "Live 480p Vision & QA Probes", '<option value="every">Every decision (recommended)</option><option value="anomaly_only">On stuck / anomaly only</option><option value="off">Off (telemetry only)</option>')}
          ${select("rt_cadence", "Decision Cadence", '<option value="adaptive">Adaptive event-driven (recommended)</option><option value="fast">High-frequency</option><option value="soak">Low-burn multi-hour soak</option>')}
        </div>
        <div class="ai-rt-s1-note muted small"></div>
        <hr style="border:0;border-top:1px solid var(--border, #2a2d35);margin:4px 0;">
        <div class="ai-launch-fields">
          ${select("rt_planner_provider", "Strategic Planner (System-2 Async Blackboard)", rtS2Options)}
          ${field("rt_planner_model", "Planner Model ID", '<input name="rt_planner_model" class="input mono" list="rt-s2-models" maxlength="200" autocomplete="off" placeholder="Provider default">')}
          <datalist id="rt-s2-models"></datalist>
          ${select("rt_planner_effort", "Planner Effort", choices(["low", "medium", "high", "max"]))}
        </div>
        <div class="ai-launch-fields">
          ${number("rt_instances", `Concurrent sessions (1-${rtMaxInstances})`, 1, 1, rtMaxInstances)}
        </div>
      </div>
      ${field("label", "Run label (optional)", '<input name="label" class="input" maxlength="80" placeholder="Use the generated session ID">')}
    </section>
    <section class="card ai-launch-wide">
      ${cardHead("Run limits", { sub: "Recoveries share the selected limits." })}
      <div class="ai-launch-fields ai-limit-fields">
        ${select("limit_mode", "Limit type", `<option value="combined">First limit reached</option>
          <option value="wall">Elapsed time</option><option value="active">Active play time</option>
          <option value="turns">Model turns</option><option value="unlimited">Unlimited</option>`)}
        ${number("max_turns", "Model turns", defaults.max_turns, 1, 10000)}
        ${number("active_minutes", "Active play (min)", 15, 1, 1440)}
        ${number("wall_minutes", "Elapsed time (min)", 240, 1, 1440)}
        ${number("recoveries", "Automatic recoveries", 1, 0, max_recoveries)}
      </div>
      <div class="ai-limit-help muted" aria-live="polite"></div>
      <label class="ai-toggle"><input name="sample" type="checkbox"> Save extra checkpoints for QA investigations</label>
    </section>
    <div class="ai-launch-wide ai-launch-footer">
      <div><div class="ai-launch-summary"></div><div class="ai-launch-warning" role="status"></div>
        <div class="text-danger" role="alert"></div></div>
      <button type="submit" class="btn btn-primary" disabled>Start run</button>
    </div>
  </form>`;
  const form = panel.querySelector("form");
  const el = form.elements;
  const submit = form.querySelector('button[type="submit"]');
  const error = form.querySelector('[role="alert"]');
  const hint = form.querySelector(".ai-launch-place");
  const saveBox = form.querySelector(".ai-launch-saves");
  const keyBox = form.querySelector(".ai-key-box");
  const keyInput = el.api_key;
  const keySave = form.querySelector(".ai-key-save");
  const keyClear = form.querySelector(".ai-key-clear");
  const keyMessage = form.querySelector(".ai-key-msg");
  const fieldVisible = (name, visible) => {
    el[name].disabled = !visible;
    el[name].closest("label").hidden = !visible;
  };
  const urlParams = parseHash().params;
  const reqMode = urlParams.get("mode");
  const reqBuild = urlParams.get("build");
  el.decision_mode.value = (reqMode && decisionModes.some(m => m.id === reqMode))
    ? reqMode
    : (source?.decision_mode || defaults.decision_mode || "classic");
  el.goal.value = source?.goal || (el.decision_mode.value === "rt-play" ? RT_GOAL : "new_game");
  el.build_id.value = source?.build_id ?? (reqBuild && builds.some(b => String(b.id) === reqBuild) ? reqBuild : "");
  el.driver.value = source?.driver || defaults.driver;
  el.images.checked = source?.images ?? defaults.images;
  el.sample.checked = source?.sample ?? false;
  el.effort.value = source?.effort || defaults.effort || "";
  if (source) el.start.value = "save";
  el.alignment.value = options.usual_alignment || "lawful_good";
  const selectedGoal = () => goals.find(g => g.id === el.goal.value);
  const scripted = () => el.driver.value === "mock";
  const usingSave = () => el.start.value === "save";
  let busy = false, keyBusy = false, searchId = 0, matches = [], timer;

  function updateKeyBox() {
    const driver = el.driver.value;
    const info = options.key_status?.[driver];
    const show = Boolean(info?.required) && !scripted();
    keyBox.hidden = !show;
    if (!show) return;
    keyBox.querySelector(".ai-key-title").textContent =
      driver === "deepseek" ? "DeepSeek API key" : "API key";
    const status = keyBox.querySelector(".ai-key-status");
    status.className = "ai-key-status " + (info.available ? "is-ready" : "is-missing");
    status.textContent = info.saved ? "Saved on server"
      : info.environment ? "From server environment" : "Not set";
    keyBox.querySelector(".ai-key-help").textContent = info.saved
      ? `Using the saved key.${info.environment ? " It overrides the server environment value for WebUI runs." : ""} The key is never shown again.`
      : info.environment ? "Using the server environment value. Save a key here to override it for WebUI runs."
      : "No API key is set. Save one here to start runs.";
    keyInput.placeholder = info.saved ? "Paste a replacement API key" : "Paste a new API key";
    keySave.disabled = keyBusy || !keyInput.value.trim();
    keyClear.disabled = keyBusy || !info.saved;
  }

  async function changeKey(clear) {
    const driver = el.driver.value;
    const info = options.key_status?.[driver];
    if (!info?.required || keyBusy) return;
    keyMessage.textContent = "";
    keyMessage.classList.remove("is-error");
    if (!clear && !keyInput.value.trim()) {
      keyMessage.textContent = "Enter a new API key first.";
      keyMessage.classList.add("is-error");
      return;
    }
    keyBusy = true;
    updateKeyBox();
    try {
      const data = await keyRequest(`/api/ai/keys/${encodeURIComponent(driver)}`,
        clear ? "DELETE" : "POST", clear ? null : { api_key: keyInput.value });
      options.key_status = { ...options.key_status, [driver]: data.key_status };
      drivers[driver] = data.driver_error || "";
      keyInput.value = "";
      keyMessage.textContent = clear ? "Saved key cleared." : "API key saved on the server.";
    } catch (err) {
      keyMessage.textContent = err.message || "Could not update the API key.";
      keyMessage.classList.add("is-error");
    } finally {
      keyBusy = false;
      update();
    }
  }

  const isRt = () => el.decision_mode.value === "rt-play";
  const isSoak = () => el.goal.value === SOAK;
  const classicBox = form.querySelector(".ai-classic-driver");
  const rtBox = form.querySelector(".ai-rt-driver");

  /** With a character, a model plans in the background. The soak explores without one. */
  function rtDefaults() {
    if (!isRt() || isSoak() || el.rt_planner_provider.value !== "off") return;
    const planner = ["codex-cli", "claude-cli"].map(id => rtProviders.find(p => p.id === id && p.ready)).find(Boolean)
      || rtProviders.find(p => p.ready && p.category !== "builtin" && p.roles.includes("planner"));
    if (planner) el.rt_planner_provider.value = planner.id;
    el.rt_planner_effort.value = "low";
  }

  function syncRtModels() {
    if (!rtProviders.length) return;
    const s1 = rtProviders.find(p => p.id === el.rt_decision_provider?.value);
    if (s1) {
      form.querySelector("#rt-s1-models").innerHTML = choices(s1.suggested_models || []);
      if (!el.rt_decision_model.value || !s1.suggested_models.includes(el.rt_decision_model.value)) {
        el.rt_decision_model.value = s1.default_decision_model || "";
      }
      if (!s1.supports_vision) {
        el.rt_vision.value = "off";
      } else if (el.rt_vision.disabled && el.rt_vision.value === "off") {
        el.rt_vision.value = "every";
      }
      el.rt_vision.disabled = !s1.supports_vision;
      const noteEl = form.querySelector(".ai-rt-s1-note");
      if (noteEl) {
        noteEl.textContent = (s1.description || "") + (s1.supports_vision ? "" : " (Text/telemetry only — live image input disabled for this provider.)");
      }
    }
    const s2 = rtProviders.find(p => p.id === el.rt_planner_provider?.value);
    if (s2) {
      form.querySelector("#rt-s2-models").innerHTML = choices(s2.suggested_models || []);
      if (!el.rt_planner_model.value || !s2.suggested_models.includes(el.rt_planner_model.value)) {
        el.rt_planner_model.value = s2.default_planner_model || "";
      }
    }
  }

  /** A character has one alignment for life: with a save that says which, there is nothing to choose. */
  const savedAlignment = () => (usingSave() && matches.find(n => n.node_id === el.from_node.value)?.alignment) || "";
  let chosenAlignment = el.alignment.value;
  function updateAlignment() {
    const nobody = isSoak() || el.start.value === "seed";
    const hers = savedAlignment();
    el.alignment.closest("label").hidden = nobody;
    el.alignment.disabled = nobody || !!hers;
    el.alignment.value = hers || chosenAlignment;
    const creed = (options.alignments || []).find(a => a.id === el.alignment.value)?.creed || "One of the nine, drawn at the start.";
    form.querySelector(".ai-launch-creed").textContent = nobody ? ""
      : hers ? `This character is already ${title(hers)}, for life.` : creed.replace(/^Moral compass: [^.]*\. /, "");
  }

  function update() {
    updateAlignment();
    const rt = isRt();
    if (classicBox) classicBox.hidden = rt;
    if (rtBox) rtBox.hidden = !rt;
    el.model.required = !rt && !scripted();

    if (rt) {
      fieldVisible("limit_mode", false);
      fieldVisible("max_turns", false);
      fieldVisible("active_minutes", false);
      fieldVisible("wall_minutes", true);
      fieldVisible("recoveries", false);
      fieldVisible("sample", false);
      const hasPlanner = !["off", "same"].includes(el.rt_planner_provider.value);
      fieldVisible("rt_planner_model", hasPlanner);
      fieldVisible("rt_planner_effort", hasPlanner);
      fieldVisible("rt_vision", isSoak());
      fieldVisible("rt_cadence", isSoak());
      const s1 = rtProviders.find(p => p.id === el.rt_decision_provider.value);
      const s2 = rtProviders.find(p => p.id === el.rt_planner_provider.value);
      const rtWarn = !options.shim_ready ? "The server’s play shim is missing."
        : !builds.length ? "No ready Viblivion builds found."
        : !el.build_id.value ? "Select a build to continue."
        : (s1 && !s1.ready) ? `Decision provider: ${s1.reason}`
        : (hasPlanner && s2 && !s2.ready) ? `Planner provider: ${s2.reason}`
        : (!hasPlanner && el.goal.value === "new_game" && !usingSave()) ? "Choose a planner: it decides who the new character is." : "";
      form.querySelector(".ai-limit-help").textContent =
        isSoak() ? "Explores without a break to find crashes and freezes. A watchdog records each one."
          : "The game never waits for a model. The run ends when the goal is met or the time is up.";
      form.querySelector(".ai-launch-warning").textContent = rtWarn;
      const nInst = Number(el.rt_instances.value || 1);
      form.querySelector(".ai-launch-summary").textContent = [
        isSoak() ? "Crash soak" : "rt-play",
        usingSave() ? "New branch" : "",
        `${nInst} instance${nInst > 1 ? "s" : ""}`,
        s1?.category === "subscription" || s1?.category === "builtin" ? "$0 API spend" : "API token usage",
      ].filter(Boolean).join(" · ");
      submit.disabled = busy || !!rtWarn || (usingSave() && !matches.some(n => n.node_id === el.from_node.value));
      return;
    }

    fieldVisible("limit_mode", true);
    const seed = el.start.value === "seed";
    const driver = el.driver.value;
    const noneEffort = el.effort.querySelector('option[value="none"]');
    noneEffort.hidden = noneEffort.disabled = driver !== "deepseek";
    if (driver !== "deepseek" && el.effort.value === "none") el.effort.value = "";
    fieldVisible("effort", driver === "codex-cli" || driver === "deepseek" || driver === "claude-cli");
    fieldVisible("plan", scripted());
    fieldVisible("model", !scripted());
    const textOnly = driver === "deepseek" && el.model.value.trim() === "deepseek-v4-pro";
    fieldVisible("images", !seed && !scripted() && !textOnly);
    if (textOnly) el.images.checked = false;
    fieldVisible("sample", !seed);
    fieldVisible("recoveries", !seed && !scripted());
    const mode = el.limit_mode.value;
    fieldVisible("max_turns", mode === "turns" || mode === "combined");
    fieldVisible("active_minutes", mode === "active" || mode === "combined");
    fieldVisible("wall_minutes", mode === "wall" || mode === "combined");
    const help = form.querySelector(".ai-limit-help");
    help.classList.toggle("ai-limit-open", mode === "unlimited");
    help.textContent = {
      combined: "Stop when any of the three limits is reached.",
      turns: "Count model decisions only. No time limit.",
      wall: "Count real time, including startup, pauses and model responses. No turn limit.",
      active: "Count simulated gameplay at the end of each turn. Time waiting for the model is excluded.",
      unlimited: "No time or turn limit. The run can continue until the goal is met, it stops on its own or you select Stop run.",
    }[mode];
    form.querySelector(".ai-driver-note").textContent = scripted()
      ? selectedGoal().planning ? "This control only waits. A required planning turn will end it."
        : "Runs a fixed plan with no model calls."
      : driver === "openai-compatible" ? "Uses the endpoint and credentials configured on the server."
      : driver === "deepseek" ? (defaults.driver === "deepseek"
        ? "Uses the server’s configured DeepSeek endpoint and key. DeepSeek Flash accepts screenshots; V4 Pro is text-only."
        : "Uses DeepSeek’s official API with DEEPSEEK_API_KEY. DeepSeek Flash accepts screenshots; V4 Pro is text-only.")
      : "Uses the server’s CLI login. You can enter any model ID it supports.";
    const save = matches.find(n => n.node_id === el.from_node.value);
    hint.textContent = save ? [save.level && `Level ${save.level}`, save.location, save.event,
      save.created_at && fmtRelative(save.created_at)].filter(Boolean).join(" · ")
      : "Choose a save to create a separate branch. The original is preserved.";
    const warning = !options.shim_ready ? "The server’s play shim is missing."
      : !builds.length ? "No ready Viblivion builds found."
      : drivers[driver] || (!el.build_id.value ? "Select a build to continue." : "");
    form.querySelector(".ai-launch-warning").textContent = warning;
    form.querySelector(".ai-launch-summary").textContent = [
      seed ? "Prepared QA save · Compass hints available" : "Quest markers off",
      usingSave() ? "New branch" : "", scripted() ? "No model cost" : "Model usage may incur charges",
    ].filter(Boolean).join(" · ");
    updateKeyBox();
    submit.disabled = busy || !!warning || (usingSave() && !save);
  }

  function driverChanged() {
    const d = el.driver.value;
    const suggestions = { "codex-cli": ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra"],
      "claude-cli": ["claude-sonnet-5-6"], "openai-compatible": [],
      deepseek: ["deepseek-flash", "deepseek-v4-pro"] };
    const ids = [...new Set([source?.driver === d && source.model, defaults.driver === d && defaults.model,
      ...(suggestions[d] || [])].filter(Boolean))];
    form.querySelector("datalist").innerHTML = choices(ids);
    el.model.value = ids[0] || "";
    update();
  }

  async function search() {
    clearTimeout(timer);
    const id = ++searchId;
    const build = Number(el.build_id.value);
    const q = el.search.value.trim();
    const keep = el.from_node.value;
    matches = [];
    el.from_node.innerHTML = '<option value="">Loading saves…</option>';
    saveBox.hidden = !usingSave();
    update();
    if (!usingSave() || !build) {
      el.from_node.innerHTML = '<option value="">Select a build first</option>';
      return;
    }
    try {
      const data = await playRequest(`/api/ai/checkpoints?build_id=${build}&q=${encodeURIComponent(q)}`);
      if (id !== searchId) return;
      matches = data.nodes;
      if (!q && source?.build_id === build && !matches.some(n => n.node_id === source.node_id)) matches.unshift(source);
      el.from_node.replaceChildren(new Option(matches.length ? "Choose a checkpoint" : "No matching saves", ""));
      for (const n of matches) el.from_node.add(new Option([n.node_id, n.location, n.level && `Lv. ${n.level}`].filter(Boolean).join(" · "), n.node_id));
      const pin = keep || (!q && source?.node_id);
      if (matches.some(n => n.node_id === pin)) el.from_node.value = pin;
      else if (matches.length === 1 && q) el.from_node.value = matches[0].node_id;
    } catch (err) {
      if (id !== searchId) return;
      el.from_node.innerHTML = '<option value="">Could not load saves</option>';
      error.textContent = err.message;
    }
    update();
  }

  function goalChanged() {
    for (const o of el.goal.options) o.hidden = o.disabled = !isRt() && o.value === SOAK; // only rt-play has it
    if (el.goal.selectedOptions[0]?.disabled) el.goal.value = "new_game";
    const g = selectedGoal();
    form.querySelector(".ai-launch-goal").textContent = g.text;
    const rtFlexible = isRt() && isSoak();
    rtDefaults();
    syncRtModels();
    for (const o of el.start.options) {
      o.hidden = o.disabled = !rtFlexible && o.value !== g.mode && !(g.mode === "new" && o.value === "save");
    }
    if (el.start.selectedOptions[0]?.disabled) el.start.value = g.mode;
    el.start.disabled = !rtFlexible && g.mode !== "new";
    el.plan.replaceChildren(new Option("Wait only", "noop"));
    if (g.script) el.plan.add(new Option(title(g.script), g.script), 0);
    el.plan.value = g.script || "noop";
    return search();
  }
  el.driver.addEventListener("change", () => {
    el.images.checked = el.driver.value === defaults.driver && defaults.images;
    keyInput.value = "";
    keyMessage.textContent = "";
    keyMessage.classList.remove("is-error");
    driverChanged();
  });
  el.alignment.addEventListener("change", () => { chosenAlignment = el.alignment.value; });
  el.goal.addEventListener("change", () => {
    if (selectedGoal()?.mode === "new") el.start.value = "new"; // picked by hand: a new character, not a checkpoint
    return goalChanged();
  });
  el.start.addEventListener("change", search);
  el.build_id.addEventListener("change", search);
  el.model.addEventListener("input", update);
  keySave.addEventListener("click", () => changeKey(false));
  keyClear.addEventListener("click", () => changeKey(true));
  keyInput.addEventListener("keydown", e => {
    if (e.key === "Enter") {
      e.preventDefault();
      changeKey(false);
    }
  });
  keyInput.addEventListener("input", () => {
    keyMessage.textContent = "";
    keyMessage.classList.remove("is-error");
    updateKeyBox();
  });
  el.search.addEventListener("input", () => {
    ++searchId;
    matches = [];
    el.from_node.replaceChildren(new Option("Searching…", ""));
    clearTimeout(timer);
    timer = setTimeout(search, 180);
    update();
  });
  el.decision_mode.addEventListener("change", () => {
    goalChanged();
  });
  el.rt_decision_provider?.addEventListener("change", () => { el.rt_decision_model.value = ""; syncRtModels(); update(); });
  el.rt_planner_provider?.addEventListener("change", () => { el.rt_planner_model.value = ""; syncRtModels(); update(); });
  form.addEventListener("change", () => { error.textContent = ""; update(); });
  form.addEventListener("submit", async e => {
    e.preventDefault();
    if (busy || submit.disabled) return;
    busy = true;
    error.textContent = "";
    submit.textContent = "Starting…";
    update();
    if (isRt()) {
      const rtBody = {
        build_id: Number(el.build_id.value),
        goal: el.goal.value,
        start_mode: el.start.value,
        from_node: usingSave() ? el.from_node.value : "",
        decision_provider: el.rt_decision_provider.value,
        decision_model: el.rt_decision_model.value.trim(),
        planner_provider: el.rt_planner_provider.value,
        planner_model: el.rt_planner_model.disabled ? "" : el.rt_planner_model.value.trim(),
        planner_effort: el.rt_planner_effort.disabled ? "medium" : el.rt_planner_effort.value,
        vision_mode: el.rt_vision.value,
        cadence_mode: el.rt_cadence.value,
        instances: Number(el.rt_instances.value || 1),
        wall_minutes: Number(el.wall_minutes.value || 30),
        label: el.label.value.trim(),
        alignment: el.alignment.disabled ? "" : el.alignment.value,
      };
      try {
        const run = await playRequest("/api/ai/rt-sessions", rtBody);
        if (run.batch) {
          await new Promise(resolve => setTimeout(resolve, 900));
          if (root.isConnected) location.hash = "#ai?all=1";
          return;
        }
        const sid = encodeURIComponent(run.session_id);
        let pending = run.pending;
        while (pending && root.isConnected) {
          await new Promise(resolve => setTimeout(resolve, 650));
          pending = (await playRequest(`/api/ai/rt-start-status/${sid}`)).pending;
        }
        if (root.isConnected) location.hash = `#ai?s=${sid}`;
        return;
      } catch (err) {
        error.textContent = err.message;
        form.inert = false;
        busy = false;
        submit.textContent = "Start run";
        update();
        return;
      }
    }
    const body = {
      build_id: Number(el.build_id.value), goal: el.goal.value, from_node: usingSave() ? el.from_node.value : "",
      driver: el.driver.value, model: scripted() ? el.plan.value : el.model.value.trim(),
      decision_mode: el.decision_mode.value || "classic",
      effort: el.effort.disabled ? "" : el.effort.value, label: el.label.value.trim(),
      alignment: el.alignment.disabled ? "" : el.alignment.value,
      images: !el.images.disabled && el.images.checked, sample: !el.sample.disabled && el.sample.checked,
      limit_mode: el.limit_mode.value, recoveries: el.recoveries.disabled ? 0 : Number(el.recoveries.value),
    };
    for (const key of ["max_turns", "active_minutes", "wall_minutes"]) {
      if (!el[key].disabled) body[key] = Number(el[key].value);
    }
    try {
      const run = await playRequest("/api/ai/sessions", body);
      const sid = encodeURIComponent(run.session_id);
      let pending = run.pending;
      if (pending) {
        form.inert = true;
        form.querySelector(".ai-launch-warning").textContent = `Starting ${run.session_id} · Checking the build and save history…`;
      }
      while (pending && root.isConnected) {
        await new Promise(resolve => setTimeout(resolve, 650));
        pending = (await playRequest(`/api/ai/start-status/${sid}`)).pending;
      }
      if (root.isConnected) location.hash = `#ai?s=${sid}`;
    } catch (err) {
      error.textContent = err.message;
      form.inert = false;
      busy = false;
      submit.textContent = "Start run";
      update();
    }
  });
  syncRtModels();
  driverChanged();
  await goalChanged();
}
