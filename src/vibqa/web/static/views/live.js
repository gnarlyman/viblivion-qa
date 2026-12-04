import { apiGet, apiPost, badge, esc, fmtTime, showToast } from "../api.js";

export async function renderLive(root) {
  const [jobsResp, scResp] = await Promise.all([apiGet("/api/jobs"), apiGet("/api/scenarios?status=confirmed")]);
  const jobs = jobsResp.jobs || [];
  const scenarios = scResp.scenarios || [];

  const scOpts = scenarios
    .map((s) => `<option value="${esc(s.name)}">${esc(s.name)} (${esc(s.subsystem)})</option>`)
    .join("");

  const rows = jobs
    .map((j) => {
      const canCancel = j.status === "queued" || j.status === "running";
      return `
        <tr>
          <td class="mono">#${j.id}</td>
          <td class="mono">${esc(j.kind)}</td>
          <td>${badge(j.status)}</td>
          <td class="mono">${j.priority}</td>
          <td class="mono muted">${esc(JSON.stringify(j.payload))}</td>
          <td class="muted">${fmtTime(j.created_at)}</td>
          <td class="mono muted">${esc(j.error || "")}</td>
          <td>${canCancel ? `<button class="btn btn-sm btn-cancel" data-id="${j.id}">Cancel</button>` : ""}</td>
        </tr>`;
    })
    .join("");

  root.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div class="card-title">Enqueue Background Job</div>
        <span class="muted" style="font-size:12px;">Processed by standalone <code>vibqa worker</code> OS process via SQLite BEGIN IMMEDIATE</span>
      </div>
      <div class="toolbar">
        <select id="job-kind" class="select">
          <option value="retail_capture">retail_capture (Capture Golden Reference)</option>
          <option value="doctor">doctor (Preflight Checks)</option>
          <option value="viblivion_build">viblivion_build (Isolated Worktree Build)</option>
        </select>
        <select id="job-scenario" class="select">${scOpts}</select>
        <button id="job-submit" class="btn btn-primary">Enqueue Job</button>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><div class="card-title">Job Queue (${jobs.length})</div></div>
      ${
        rows
          ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Kind</th><th>Status</th><th>Prio</th><th>Payload</th><th>Created</th><th>Error</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
          : `<div class="empty-state">Queue is empty.</div>`
      }
    </div>
  `;

  const kindSel = document.getElementById("job-kind");
  const scSel = document.getElementById("job-scenario");
  kindSel?.addEventListener("change", () => {
    scSel.classList.toggle("hidden", kindSel.value !== "retail_capture");
  });

  document.getElementById("job-submit")?.addEventListener("click", async () => {
    const kind = kindSel.value;
    const payload = kind === "retail_capture" ? { scenario: scSel.value } : {};
    const res = await apiPost("/api/jobs", { kind, payload, priority: 60 });
    showToast(`Queued job #${res.job_id} (${kind})`, "ok");
    renderLive(root);
  });

  root.querySelectorAll(".btn-cancel").forEach((b) =>
    b.addEventListener("click", async () => {
      await apiPost(`/api/jobs/${b.dataset.id}/cancel`);
      showToast(`Cancelled job #${b.dataset.id}`, "warn");
      renderLive(root);
    })
  );
}
