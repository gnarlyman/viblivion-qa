import { apiGet, apiPost, badge, esc, fmtTime, showToast } from "../api.js";

export async function renderBuilds(root) {
  const data = await apiGet("/api/builds");
  const builds = data.builds || [];
  const defaultVib = builds.find((b) => b.engine_kind === "viblivion" && b.status === "ready");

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
      const defTag =
        defaultVib && defaultVib.id === b.id ? ` <span class="badge badge-intentional">Default</span>` : "";
      return `
        <tr>
          <td class="mono">#${b.id}</td>
          <td>${badge(b.engine_kind === "retail" ? "intentional" : "ok", b.engine_kind)}</td>
          <td class="mono">${esc(b.label || "—")}${defTag}</td>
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
        <div>
          <div class="card-title">Tested Builds &amp; PE Dependency Audit</div>
          <div class="muted" style="font-size:12px;">Default viblivion target automatically uses the newest ready x64 build unless overridden in Scenarios / Live Queue</div>
        </div>
        <div class="toolbar">
          <input id="bld-tag" class="input mono" style="width:110px;" value="v0.0.2" placeholder="v0.0.2">
          <button id="bld-fetch" class="btn btn-sm">Fetch Release</button>
          <input id="bld-ref" class="input mono" style="width:130px;" value="HEAD" placeholder="HEAD / branch">
          <button id="bld-build" class="btn btn-sm btn-primary">Build Local Ref</button>
        </div>
      </div>
      ${
        rows
          ? `<div class="table-wrap"><table><thead><tr><th>ID</th><th>Engine</th><th>Label</th><th>Git Ref</th><th>Status</th><th>PE / DLL Audit</th><th>Exe Path</th><th>Created</th></tr></thead><tbody>${rows}</tbody></table></div>`
          : `<div class="empty-state">No builds registered yet. Retail captures and viblivion worktree builds appear here automatically with PE import audit telemetry.</div>`
      }
    </div>
  `;

  document.getElementById("bld-fetch")?.addEventListener("click", async () => {
    const tag = (document.getElementById("bld-tag")?.value || "v0.0.2").trim();
    const res = await apiPost("/api/jobs", { kind: "fetch_release", payload: { tag }, priority: 60 });
    showToast(`Queued release fetch #${res.job_id} (${tag})`, "ok", { label: "Queue →", href: "#live" });
  });

  document.getElementById("bld-build")?.addEventListener("click", async () => {
    const ref = (document.getElementById("bld-ref")?.value || "HEAD").trim();
    const res = await apiPost("/api/jobs", { kind: "viblivion_build", payload: { ref }, priority: 60 });
    showToast(`Queued local build #${res.job_id} (${ref})`, "ok", { label: "Queue →", href: "#live" });
  });
}
