import { apiGet, badge, esc, fmtTime } from "../api.js";

export async function renderBuilds(root) {
  const data = await apiGet("/api/builds");
  const builds = data.builds || [];

  const rows = builds
    .map((b) => {
      const pe = b.pe_audit || {};
      const peBadge =
        b.engine_kind === "retail"
          ? badge("muted", "32-bit retail")
          : pe.ok === true
            ? badge("ok", `x64 clean (${(pe.delay_imports || []).length} delay)`)
            : pe.ok === false
              ? badge("fail", "PE issues")
              : badge("muted", "n/a");
      return `
        <tr>
          <td class="mono">#${b.id}</td>
          <td>${badge(b.engine_kind === "retail" ? "intentional" : "ok", b.engine_kind)}</td>
          <td class="mono">${esc(b.label || "—")}</td>
          <td class="mono">${esc(b.branch || "—")} ${b.git_sha ? `@${esc(b.git_sha.slice(0, 8))}` : ""}</td>
          <td>${badge(b.status)}</td>
          <td>${peBadge}</td>
          <td class="mono muted">${esc(b.exe_path || "—")}</td>
          <td class="muted">${fmtTime(b.created_at)}</td>
        </tr>`;
    })
    .join("");

  root.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div class="card-title">Tested Builds &amp; PE Dependency Audit</div>
      </div>
      ${
        rows
          ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Engine</th><th>Label</th><th>Git Ref</th><th>Status</th><th>PE / DLL Audit</th><th>Exe Path</th><th>Created</th></tr></thead><tbody>${rows}</tbody></table></div>`
          : `<div class="empty-state">No builds registered yet. Retail captures and viblivion worktree builds appear here automatically with PE import audit telemetry.</div>`
      }
    </div>
  `;
}
