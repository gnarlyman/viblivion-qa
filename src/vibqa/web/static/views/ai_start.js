/** Explicit, single-run launches. Only the server chooses executable paths, endpoints and credentials. */
import { cardHead, esc, fmtRelative, pageHeader } from "../api.js";

export async function playRequest(path, body) {
  const response = await fetch(path, body ? {
    method: "POST", headers: { "Content-Type": "application/json", "X-Vibqa-Action": "play" },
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

const providers = {
  "codex-cli": "Codex CLI", "claude-cli": "Claude CLI",
  "openai-compatible": "OpenAI-compatible API", mock: "Scripted control",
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
    actions: '<a class="btn" href="#ai">All sessions</a>' }) +
    '<div class="ai-launch"><div class="muted">Loading builds and goals…</div></div>';
  const panel = root.querySelector(".ai-launch");
  let options;
  try {
    options = await playRequest("/api/ai/start-options" + (from ? `?from_node=${encodeURIComponent(from)}` : ""));
  } catch (err) {
    panel.textContent = err.message;
    return;
  }
  const { builds, goals, drivers, source, defaults, max_recoveries } = options;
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
      <div class="ai-launch-saves form-stack" hidden>
        ${field("search", "Find a save", '<input class="input" type="search" name="search" maxlength="96" placeholder="Session or checkpoint ID" autocomplete="off">')}
        ${select("from_node", "Checkpoint", "")}
        <div class="ai-launch-place muted" aria-live="polite"></div>
      </div>
    </section>
    <section class="card form-stack">
      ${cardHead("Driver")}
      ${select("driver", "Provider", Object.keys(drivers).map(d =>
        `<option value="${esc(d)}">${esc(providers[d] || d)}</option>`).join(""))}
      <div class="ai-launch-fields">
        ${field("model", "Model ID", '<input name="model" class="input mono" required list="ai-models" maxlength="200" autocomplete="off" placeholder="Enter a model ID">')}
        <datalist id="ai-models"></datalist>
        ${select("plan", "Scripted plan", "")}
        ${select("effort", "Reasoning effort", '<option value="">Server default</option>' + choices(["minimal", "low", "medium", "high", "xhigh", "max"]))}
      </div>
      <div class="ai-driver-note muted"></div>
      <label class="ai-toggle"><input type="checkbox" name="images"> Allow the model to request screenshots</label>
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
  const submit = form.querySelector("button");
  const error = form.querySelector('[role="alert"]');
  const hint = form.querySelector(".ai-launch-place");
  const saveBox = form.querySelector(".ai-launch-saves");
  const fieldVisible = (name, visible) => {
    el[name].disabled = !visible;
    el[name].closest("label").hidden = !visible;
  };
  el.goal.value = source?.goal || "new_game";
  el.build_id.value = source?.build_id ?? "";
  el.driver.value = source?.driver || defaults.driver;
  el.images.checked = source?.images ?? defaults.images;
  el.sample.checked = source?.sample ?? false;
  el.effort.value = source?.effort || defaults.effort || "";
  if (source) el.start.value = "save";
  const selectedGoal = () => goals.find(g => g.id === el.goal.value);
  const scripted = () => el.driver.value === "mock";
  const usingSave = () => el.start.value === "save";
  let busy = false, searchId = 0, matches = [], timer;

  function update() {
    const seed = el.start.value === "seed";
    const driver = el.driver.value;
    fieldVisible("effort", driver === "codex-cli");
    fieldVisible("plan", scripted());
    fieldVisible("model", !scripted());
    fieldVisible("images", !seed && !scripted());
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
    submit.disabled = busy || !!warning || (usingSave() && !save);
  }

  function driverChanged() {
    const d = el.driver.value;
    const suggestions = { "codex-cli": ["gpt-6.1-terra", "gpt-6.2-sol"],
      "claude-cli": ["claude-sonnet-5-5"], "openai-compatible": [] };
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
    const g = selectedGoal();
    form.querySelector(".ai-launch-goal").textContent = g.text;
    for (const o of el.start.options) {
      o.hidden = o.disabled = o.value !== g.mode && !(g.mode === "new" && o.value === "save");
    }
    if (el.start.selectedOptions[0]?.disabled) el.start.value = g.mode;
    el.start.disabled = g.mode !== "new";
    el.plan.replaceChildren(new Option("Wait only", "noop"));
    if (g.script) el.plan.add(new Option(title(g.script), g.script), 0);
    el.plan.value = g.script || "noop";
    return search();
  }
  el.driver.addEventListener("change", () => {
    el.images.checked = el.driver.value === defaults.driver && defaults.images;
    driverChanged();
  });
  el.goal.addEventListener("change", goalChanged);
  el.start.addEventListener("change", search);
  el.build_id.addEventListener("change", search);
  el.search.addEventListener("input", () => {
    ++searchId;
    matches = [];
    el.from_node.replaceChildren(new Option("Searching…", ""));
    clearTimeout(timer);
    timer = setTimeout(search, 180);
    update();
  });
  form.addEventListener("change", () => { error.textContent = ""; update(); });
  form.addEventListener("submit", async e => {
    e.preventDefault();
    if (busy || submit.disabled) return;
    busy = true;
    error.textContent = "";
    submit.textContent = "Starting…";
    update();
    const body = {
      build_id: Number(el.build_id.value), goal: el.goal.value, from_node: usingSave() ? el.from_node.value : "",
      driver: el.driver.value, model: scripted() ? el.plan.value : el.model.value.trim(),
      effort: el.effort.disabled ? "" : el.effort.value, label: el.label.value.trim(),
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
  driverChanged();
  await goalChanged();
}
