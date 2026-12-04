import { apiGet, apiPost, badge, esc, fmtTime, showToast } from "../api.js";

export async function renderDoctor(root) {
  const rep = await apiGet("/api/doctor");
  const checks = rep.checks || [];

  const rows = checks
    .map(
      (c) => `
      <tr>
        <td class="mono">${esc(c.name)}</td>
        <td>${badge(c.status)}</td>
        <td>${esc(c.summary)}</td>
        <td class="muted">${esc(c.fix_hint || "—")}</td>
      </tr>`
    )
    .join("");

  root.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Environment &amp; Dependency Preflight (vibqa doctor)</div>
          <div class="muted" style="font-size:12px;">Last checked: ${fmtTime(rep.created_at)} · ${badge(rep.ok ? "ok" : "fail", rep.ok ? "ALL REQUIRED CHECKS PASS" : "ACTION NEEDED")}</div>
        </div>
        <button id="doc-refresh" class="btn btn-primary">Re-run Doctor</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Check</th><th>Status</th><th>Summary</th><th>Fix Hint</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("doc-refresh")?.addEventListener("click", async () => {
    const btn = document.getElementById("doc-refresh");
    btn.disabled = true;
    await apiPost("/api/doctor/refresh");
    showToast("Doctor checks refreshed", "ok");
    renderDoctor(root);
  });
}
