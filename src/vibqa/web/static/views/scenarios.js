import { apiGet, apiPost, badge, esc, showToast } from "../api.js";

const state = {
  subsystem: "",
  status: "",
  q: "",
  expanded: null,
};

export async function renderScenarios(root) {
  const qs = new URLSearchParams();
  if (state.status) qs.set("status", state.status);
  if (state.subsystem) qs.set("subsystem", state.subsystem);
  if (state.q) qs.set("q", state.q);

  const data = await apiGet(`/api/scenarios?${qs.toString()}`);
  const subsystems = data.subsystems || [];
  const list = data.scenarios || [];

  const subChips = ["", ...subsystems]
    .map(
      (s) =>
        `<button class="chip ${state.subsystem === s ? "active" : ""}" data-sub="${esc(s)}">${
          s ? esc(s) : "All Subsystems"
        }</button>`
    )
    .join("");

  const cards = list
    .map((sc) => {
      const rRun = sc.latest_retail_run;
      const vRun = sc.latest_viblivion_run;
      const rBadge = rRun ? badge(rRun.status, `Retail: ${rRun.status}`) : badge("muted", "Retail: none");
      const vBadge = vRun ? badge(vRun.status, `viblivion: ${vRun.status}`) : badge("muted", "viblivion: none");
      const isOpen = state.expanded === sc.name;

      return `
        <div class="scenario-card" data-name="${esc(sc.name)}">
          <div class="scenario-head">
            <div>
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <strong class="mono" style="font-size:14px;">${esc(sc.name)}</strong>
                ${badge(sc.status)}
                <span class="badge badge-muted">${esc(sc.subsystem)}</span>
                ${rBadge}
                ${vBadge}
              </div>
              <div class="muted" style="margin-top:4px;font-size:13px;">${esc(sc.intent || "No intent line")}</div>
            </div>
            <div class="toolbar">
              <span class="mono muted" style="font-size:12px;">exit@${sc.exit_frame} · ${(sc.shot_frames || []).length} shots</span>
              <button class="btn btn-sm btn-primary btn-run-vib" data-name="${esc(sc.name)}">Queue viblivion Run</button>
              <button class="btn btn-sm btn-ghost btn-capture" data-name="${esc(sc.name)}">Queue Retail Capture</button>
              <button class="btn btn-sm btn-expand" data-name="${esc(sc.name)}">${isOpen ? "Hide" : "Details"}</button>
            </div>
          </div>
          ${isOpen ? `<div class="scenario-detail" id="detail-${esc(sc.name)}">Loading script &amp; runs...</div>` : ""}
        </div>`;
    })
    .join("");

  root.innerHTML = `
    <div class="card">
      <div class="toolbar" style="justify-content:space-between;">
        <div class="toolbar">
          <input id="sc-search" class="input" type="search" placeholder="Search scenarios or intent..." value="${esc(state.q)}" style="min-width:260px;">
          <select id="sc-status" class="select">
            <option value="">All Statuses</option>
            <option value="confirmed" ${state.status === "confirmed" ? "selected" : ""}>Confirmed</option>
            <option value="unconfirmed" ${state.status === "unconfirmed" ? "selected" : ""}>Unconfirmed</option>
            <option value="needs_work" ${state.status === "needs_work" ? "selected" : ""}>Needs Work</option>
            <option value="invalid" ${state.status === "invalid" ? "selected" : ""}>Invalid</option>
          </select>
        </div>
        <span class="mono muted">${list.length} scenarios</span>
      </div>
      <div class="chip-row" style="margin-top:10px;">${subChips}</div>
    </div>

    <div style="display:flex;flex-direction:column;gap:10px;">
      ${cards || `<div class="empty-state">No scenarios match the current filters.</div>`}
    </div>
  `;

  document.getElementById("sc-search")?.addEventListener("input", (e) => {
    state.q = e.target.value;
    renderScenarios(root);
  });
  document.getElementById("sc-status")?.addEventListener("change", (e) => {
    state.status = e.target.value;
    renderScenarios(root);
  });
  root.querySelectorAll("[data-sub]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.subsystem = btn.dataset.sub || "";
      renderScenarios(root);
    })
  );
  root.querySelectorAll(".btn-expand").forEach((btn) =>
    btn.addEventListener("click", () => {
      const name = btn.dataset.name;
      state.expanded = state.expanded === name ? null : name;
      renderScenarios(root);
    })
  );
  root.querySelectorAll(".btn-run-vib").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const name = btn.dataset.name;
      await apiPost("/api/jobs", {
        kind: "viblivion_run",
        payload: { scenario: name, auto_compare: true },
        priority: 70,
      });
      showToast(`Queued viblivion run for ${name}`, "ok");
    })
  );
  root.querySelectorAll(".btn-capture").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const name = btn.dataset.name;
      await apiPost("/api/jobs", { kind: "retail_capture", payload: { scenario: name }, priority: 60 });
      showToast(`Queued Retail Golden capture for ${name}`, "ok");
    })
  );

  if (state.expanded) {
    loadScenarioDetail(root, state.expanded);
  }
}

async function loadScenarioDetail(root, name) {
  const el = document.getElementById(`detail-${name}`);
  if (!el) return;
  try {
    const det = await apiGet(`/api/scenarios/${encodeURIComponent(name)}`);
    const sc = det.scenario;
    const shots = (sc.shot_frames || []).map((f) => `@${f}`).join(", ");
    el.innerHTML = `
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;">
        <span class="mono muted">Shots: ${esc(shots || "none")}</span>
        <span class="mono muted">World Anchor: frame ${sc.world_anchor_frame}</span>
      </div>
      <div class="toolbar">
        <input id="note-${esc(name)}" class="input" style="flex:1;min-width:240px;" placeholder="Owner review note..." value="${esc(sc.owner_note || "")}">
        <button class="btn btn-sm btn-primary sc-set-status" data-status="confirmed">Confirm</button>
        <button class="btn btn-sm sc-set-status" data-status="needs_work">Needs Work</button>
        <button class="btn btn-sm sc-set-status" data-status="invalid">Invalid</button>
      </div>
      <pre class="code-pre">${esc(det.script_text)}</pre>
    `;
    el.querySelectorAll(".sc-set-status").forEach((b) =>
      b.addEventListener("click", async () => {
        const note = document.getElementById(`note-${name}`)?.value ?? "";
        await apiPost(`/api/scenarios/${encodeURIComponent(name)}/status`, {
          status: b.dataset.status,
          owner_note: note,
        });
        showToast(`${name} marked ${b.dataset.status}`, "ok");
        renderScenarios(root);
      })
    );
  } catch (err) {
    el.innerHTML = `<span class="muted">Failed to load detail: ${esc(err.message)}</span>`;
  }
}
