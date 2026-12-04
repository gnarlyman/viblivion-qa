import { apiGet, apiPost, badge, closeModal, esc, openModal, parseHash, showToast } from "../api.js";

const filter = { status: "", scenario: "" };

export async function renderLedger(root) {
  const { params } = parseHash();
  if (params.get("scenario")) filter.scenario = params.get("scenario");

  const qs = new URLSearchParams();
  if (filter.status) qs.set("status", filter.status);
  if (filter.scenario) qs.set("scenario", filter.scenario);

  const data = await apiGet(`/api/ledger?${qs.toString()}`);
  const entries = data.entries || [];

  const rows = entries
    .map(
      (e) => `
      <tr>
        <td class="mono">#${e.signature_id}</td>
        <td class="mono">${esc(e.scenario_name)}</td>
        <td class="mono">${esc(e.layer)}.${esc(e.metric)}</td>
        <td class="mono">${esc(e.region_key)}</td>
        <td>${badge(e.status)}</td>
        <td class="mono">${e.latest_value ?? "—"}</td>
        <td class="mono">${e.max_delta ?? "—"}</td>
        <td>${e.pr_url ? `<a href="${esc(e.pr_url)}" target="_blank" rel="noreferrer">PR/Issue</a>` : "—"}</td>
        <td class="muted">${esc(e.note)}</td>
        <td><button class="btn btn-sm btn-edit" data-id="${e.signature_id}">Classify</button></td>
      </tr>`
    )
    .join("");

  root.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div class="card-title">Difference Classification Ledger</div>
        <div class="toolbar">
          <input id="led-scenario" class="input" placeholder="Filter scenario..." value="${esc(filter.scenario)}">
          <select id="led-status" class="select">
            <option value="">All Statuses</option>
            <option value="REGRESSION" ${filter.status === "REGRESSION" ? "selected" : ""}>REGRESSION</option>
            <option value="NEW_DIFF" ${filter.status === "NEW_DIFF" ? "selected" : ""}>NEW_DIFF</option>
            <option value="KNOWN_BUG" ${filter.status === "KNOWN_BUG" ? "selected" : ""}>KNOWN_BUG</option>
            <option value="INTENTIONAL" ${filter.status === "INTENTIONAL" ? "selected" : ""}>INTENTIONAL</option>
            <option value="MATCH" ${filter.status === "MATCH" ? "selected" : ""}>MATCH</option>
          </select>
        </div>
      </div>
      ${
        rows
          ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Scenario</th><th>Metric</th><th>Region</th><th>Status</th><th>Latest</th><th>Max Delta</th><th>Link</th><th>Note</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
          : `<div class="empty-state">No ledger findings recorded yet. Cross-engine and PR comparisons populate finding signatures automatically.</div>`
      }
    </div>
  `;

  document.getElementById("led-scenario")?.addEventListener("input", (e) => {
    filter.scenario = e.target.value.trim();
    renderLedger(root);
  });
  document.getElementById("led-status")?.addEventListener("change", (e) => {
    filter.status = e.target.value;
    renderLedger(root);
  });

  root.querySelectorAll(".btn-edit").forEach((btn) =>
    btn.addEventListener("click", () => {
      const entry = entries.find((x) => x.signature_id === Number(btn.dataset.id));
      if (!entry) return;
      openModal(`
        <h3 style="margin-top:0;">Classify Finding #${entry.signature_id}</h3>
        <div class="mono muted" style="margin-bottom:12px;">${esc(entry.scenario_name)} · ${esc(entry.layer)}.${esc(entry.metric)} (${esc(entry.region_key)})</div>
        <div style="display:flex;flex-direction:column;gap:10px;">
          <label>Status
            <select id="m-status" class="select" style="width:100%;margin-top:4px;">
              ${["MATCH", "INTENTIONAL", "KNOWN_BUG", "NEW_DIFF", "REGRESSION"]
                .map((s) => `<option value="${s}" ${entry.status === s ? "selected" : ""}>${s}</option>`)
                .join("")}
            </select>
          </label>
          <label>Scoped Max Delta Waiver (optional float ceiling)
            <input id="m-delta" class="input" type="number" step="any" style="width:100%;margin-top:4px;" value="${entry.max_delta ?? ""}">
          </label>
          <label>PR / Issue URL
            <input id="m-url" class="input" style="width:100%;margin-top:4px;" value="${esc(entry.pr_url || "")}">
          </label>
          <label>Note
            <textarea id="m-note" class="textarea" rows="3" style="width:100%;margin-top:4px;">${esc(entry.note || "")}</textarea>
          </label>
          <div class="toolbar" style="justify-content:flex-end;margin-top:6px;">
            <button id="m-cancel" class="btn btn-ghost">Cancel</button>
            <button id="m-save" class="btn btn-primary">Save Classification</button>
          </div>
        </div>
      `);
      document.getElementById("m-cancel")?.addEventListener("click", closeModal);
      document.getElementById("m-save")?.addEventListener("click", async () => {
        const dVal = document.getElementById("m-delta").value;
        await apiPost(`/api/ledger/${entry.signature_id}/classify`, {
          status: document.getElementById("m-status").value,
          max_delta: dVal === "" ? null : Number(dVal),
          pr_url: document.getElementById("m-url").value,
          note: document.getElementById("m-note").value,
        });
        closeModal();
        showToast(`Signature #${entry.signature_id} updated`, "ok");
        renderLedger(root);
      });
    })
  );
}
