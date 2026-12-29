/** System: environment and dependency preflight (vibqa doctor). */
import { apiGet, apiPost, badge, esc, fmtRelative, fmtTime, pageHeader, showToast, statTile, toneFor } from "../api.js";

const CHECK_LABELS = {
  python_venv: "Python Environment",
  disk_space: "Disk Space",
  interactive_session: "Interactive Desktop Session",
  sandbox_config_hashes: "Sandbox Templates & Hashes",
  game_data_manifest: "Oblivion Data Archives",
  game_data_loose: "Oblivion Loose Data Files",
  retail_exe: "Retail Oblivion.exe (1.2.0416)",
  retail_standins: "Retail 32-bit Stand-in DLLs",
  viblivion_repo: "viblivion Source Checkout (Optional)",
  shaderc_dll: "Shaderc Compiler (Source Builds)",
  viblivion_deps: "viblivion Toolchain Dependencies",
  sdl2_proxy_shim: "Tier-2 SDL2 Proxy Shim",
  vulkan_runtime: "Vulkan Runtime",
  vs2022_toolchain: "Visual Studio C++ Build Tools",
};

function humanCheckName(name) {
  const s = String(name || "");
  if (CHECK_LABELS[s]) return CHECK_LABELS[s];
  if (s.startsWith("service_port_")) return `Web Service Port (${s.slice("service_port_".length)})`;
  return s.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function diskSize(bytes) {
  if (bytes == null) return "Unknown size";
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let i = 0;
  while (bytes >= 1000 && i < units.length - 1) { bytes /= 1000; i++; }
  return bytes.toLocaleString("en-US", {maximumFractionDigits: i >= 4 ? 2 : 1}) + " " + units[i];
}

function volumeUsage({label, free, total}) {
  if (!total) return `<div><strong>${esc(label)}</strong> · Usage unavailable</div>`;
  const used = total - free;
  const pct = 100 * used / total;
  const tone = pct >= 95 ? "coral" : pct >= 85 ? "amber" : "accent";
  return `<div class="disk-volume">
    <div><strong>${esc(label)}</strong><span>${pct.toFixed(1)}% used</span></div>
    <meter min="0" max="${total}" value="${used}" aria-label="${esc(label)} space used"
      style="--disk-color:var(--${tone})"></meter>
    <div class="card-meta"><span>${diskSize(used)} of ${diskSize(total)} used</span>
      <span>${diskSize(free)} free</span></div>
  </div>`;
}

function diskCard(disk) {
  const info = [`Disk ${disk.number}`, disk.model, disk.bus].filter(Boolean).join(" · ");
  const empty = disk.offline ? "Offline" : "No data volumes";
  return `<article class="disk-device">
    <div class="card-meta">${esc(info)}</div>
    ${disk.volumes.length ? disk.volumes.map(volumeUsage).join("") : `<div>${empty} · ${diskSize(disk.size)}</div>`}
  </article>`;
}

async function refreshDisks(panel) {
  if (!panel.isConnected) return;
  const status = panel.querySelector(".card-meta");
  const grid = panel.querySelector(".disk-grid");
  try {
    if (document.hidden) return;
    const data = await apiGet("/api/doctor/disks");
    if (data.error) {
      status.textContent = data.error;
      return;
    }
    status.textContent = "Updated " + new Date(data.sampled_at * 1000).toLocaleTimeString();
    grid.innerHTML = data.disks.map(diskCard).join("") || "No physical disks detected.";
  } catch {
    status.textContent = "Disk usage unavailable. Retrying automatically.";
  } finally {
    if (panel.isConnected) setTimeout(() => refreshDisks(panel), 30000);
  }
}

export async function renderDoctor(root) {
  const rep = await apiGet("/api/doctor");
  const checks = rep.checks || [];
  const byTone = (t) => checks.filter((c) => toneFor(c.status) === t).length;
  const failing = byTone("danger");
  const warns = byTone("warning");

  const sorted = [...checks].sort((a, b) => {
    const rank = { danger: 0, warning: 1, review: 1, neutral: 2, info: 3, live: 3, success: 4 };
    return (rank[toneFor(a.status)] ?? 2) - (rank[toneFor(b.status)] ?? 2);
  });

  root.innerHTML = `
    ${pageHeader({
      title: "System",
      subtitle: `Environment and dependency preflight · last checked <span title="${esc(fmtTime(rep.created_at))}">${esc(
        fmtRelative(rep.created_at)
      )}</span>`,
      actions: `<button id="doc-refresh" class="btn btn-sm btn-primary">Re-run checks</button>`,
    })}

    <section class="stat-row system-stats">
      ${statTile("Overall", rep.ok ? "Healthy" : "Action needed", "", { color: rep.ok ? "var(--emerald)" : "var(--coral)" })}
      ${statTile("Passing", String(byTone("success")), `of ${checks.length} checks`)}
      ${statTile("Warnings", String(warns), "", { color: warns ? "var(--amber)" : "" })}
      ${statTile("Failing", String(failing), "", { color: failing ? "var(--coral)" : "" })}
    </section>

    <section class="card system-disks" aria-label="Physical disks">
      <div class="card-head">
        <h2 class="card-title">Physical disks</h2>
        <span class="card-meta">Reading disk usage…</span>
      </div>
      <div class="disk-grid"></div>
    </section>

    <section class="card">
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Check</th><th>Status</th><th>Summary</th><th>Action / Fix hint</th></tr></thead>
        <tbody>${sorted
          .map(
            (c) => `
            <tr>
              <td><strong>${esc(humanCheckName(c.name))}</strong><div class="mono muted small">${esc(c.name)}</div></td>
              <td>${badge(c.status)}</td>
              <td class="wrap-cell">${esc(c.summary)}</td>
              <td class="muted wrap-cell">${esc(c.status === "ok" ? "" : c.fix_hint || "")}</td>
            </tr>`
          )
          .join("")}</tbody>
      </table></div>
    </section>
  `;

  refreshDisks(root.querySelector(".system-disks"));
  root.querySelector("#doc-refresh")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    btn.textContent = "Checking…";
    try {
      await apiPost("/api/doctor/refresh");
      showToast("Checks refreshed", "ok");
    } catch (err) {
      showToast(err.message || "Doctor failed", "fail");
    }
    renderDoctor(root);
  });
}
