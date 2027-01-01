/** System: environment and dependency preflight (vibqa doctor). */
import { apiGet, apiPost, badge, esc, fmtRelative, fmtTime, pageHeader, showToast, statTile, toneFor } from "../api.js";
import { getPerfSnapshot, resetPerfTelemetry } from "../perf_telemetry.js";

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

const amount = value => Number.isFinite(value) ? value.toLocaleString("en-US", { maximumFractionDigits: 1 }) : "—";

// Older servers only report 304s and bytes globally. Match path segments against
// the server's route templates and mark any per-tab estimates in the table.
function tabRouteStats(route, resources) {
  const parts = route.split("/");
  const samples = resources.filter(({ path }) => {
    const segments = path.split("/");
    return segments.length === parts.length && parts.every((p, i) => p === segments[i] || p.startsWith("{"));
  });
  const statuses = samples.filter(s => s.status > 0);
  const bytes = samples.filter(s => Number.isFinite(s.bytes));
  return {
    hit: 100 * statuses.filter(s => s.status === 304).length / statuses.length,
    avg: bytes.reduce((total, s) => total + s.bytes, 0) / bytes.length,
  };
}

function routeTable(perf, resources) {
  const routes = Object.entries(perf.routes || {}).map(([key, r]) => ({
    ...r, route: r.route || key, count: r.count ?? r.total ?? r.samples,
  }));
  if (!routes.length) return "";
  routes.sort((a, b) => b.p95_ms - a.p95_ms || b.count - a.count);
  const busy = [...routes].sort((a, b) => b.count - a.count);
  const top = [...new Set([...routes.slice(0, 3), ...busy.slice(0, 3)])];
  if (perf.requests?.total) top.push({ ...perf.requests, route: "All requests", count: perf.requests.total });
  let usedTab = false;
  const metric = (server, tab) => {
    if (Number.isFinite(server)) return amount(server);
    if (!Number.isFinite(tab)) return "—";
    usedTab = true;
    return amount(tab) + "*";
  };
  return `<div class="table-wrap"><table class="data-table" aria-label="Slowest and busiest API routes">
    <thead><tr><th>API route</th><th class="num">p50 ms</th><th class="num">p95 ms</th>
      <th class="num">304 hit %</th><th class="num">Count</th><th class="num">Avg bytes</th></tr></thead>
    <tbody>${top.map(r => {
      const tab = tabRouteStats(r.route, resources);
      const hit = r.hit_304_pct ?? (100 * r["304"] / r.count);
      const bytes = r.avg_bytes ?? (r.bytes_sent / r.count);
      return `<tr><td class="mono wrap-cell">${esc(r.route)}</td><td class="num">${amount(r.p50_ms)}</td>
        <td class="num">${amount(r.p95_ms)}</td><td class="num">${metric(hit, tab.hit)}</td>
        <td class="num">${amount(r.count)}</td><td class="num">${metric(Math.round(bytes), Math.round(tab.avg))}</td></tr>`;
    }).join("")}</tbody></table></div>
    ${usedTab ? '<div class="card-meta">* Based on recent requests in this tab. All other measurements are from the server.</div>' : ""}`;
}

function serverHealth(perf, resources) {
  if (!perf) return '<p class="muted small">Server metrics unavailable. Showing browser measurements only.</p>';
  const { event_loop: loop = {}, video_relay: relay = {}, storage = {} } = perf;
  const database = name => {
    const db = storage[name] || {};
    return statTile(name, esc(diskSize(db.size_bytes)),
      `${esc(diskSize(db.free_bytes))} on freelist<br>Event ID span ${amount(db.event_id_span)}`);
  };
  return `<div class="stat-row system-stats">
    ${statTile("Event loop · p95", amount(loop.p95_ms) + " ms",
      `p50 ${amount(loop.p50_ms)} ms · max ${amount(loop.max_ms)} ms<br>${amount(loop.stalls_50ms)} stalls ≥ 50 ms`)}
    ${statTile("Video relay · viewers", amount(relay.active_viewers),
      `${amount(relay.frames_relayed)} frames · ${amount(relay.audio_packets_relayed)} audio packets<br>
      Max send stall ${amount(relay.max_send_stall_ms)} ms`)}
    ${database("vibqa.sqlite")}${database("ops.sqlite")}
  </div><div class="card-meta">Runtime exports <strong>${amount(storage.runtime_exports_count)}</strong></div>
  ${routeTable(perf, resources)}`;
}

function browserHealth({ api, longtasks, interactions, video }) {
  const duration = list => `${list.length} (max ${amount(Math.max(0, ...list.map(s => s.duration_ms)))} ms)`;
  const count = name => video.filter(s => s.event === name).length;
  const stalls = api.filter(s => s.stall_or_queue_ms >= 50).slice(-3).reverse();
  const sample = video.findLast(s => s.event === "sample");
  return `<div class="disk-grid">
    <div class="disk-device small"><strong>This tab · recent samples</strong>
      <div>Long tasks ${duration(longtasks)} · Slow interactions ${duration(interactions)}</div>
      <div class="muted">API stalls ≥ 50 ms${stalls.length ? "" : " · none measured"}</div>
      ${stalls.map(s => `<div class="mono">${amount(s.stall_or_queue_ms)} ms · ${esc(s.method)} ${esc(s.url)}</div>`).join("")}
    </div>
    <div class="disk-device small"><strong>Browser video · MSE</strong>
      <div>Seeks ${count("seek")} · Reconnects ${count("reconnect")} · Queue drops ${count("queue_drop")}</div>
      <div class="muted">${sample ? `Latency ${amount(sample.latency_ms)} ms · Target ${amount(sample.target_ms)} ms` : "No recent video sample"}</div>
    </div></div>`;
}

function paintPerf(card, perf) {
  const snapshot = getPerfSnapshot();
  card.innerHTML = `<div class="card-head">
      <h2 class="card-title card-head-text">WebUI Performance &amp; Storage Health</h2>
      <button class="btn btn-sm" type="button">Reset WebUI metrics</button>
    </div>${serverHealth(perf, snapshot.resources)}${browserHealth(snapshot)}`;
  card.querySelector("button").addEventListener("click", async event => {
    event.currentTarget.disabled = true;
    try {
      if (perf) await apiPost("/api/perf/webui/reset");
    } catch {
      showToast("Server metrics could not be reset", "fail");
    }
    resetPerfTelemetry();
    const fresh = await apiGet("/api/perf/webui").catch(() => null);
    if (card.isConnected) paintPerf(card, fresh);
  });
}

export async function renderDoctor(root) {
  const [rep, perf] = await Promise.all([
    apiGet("/api/doctor"), apiGet("/api/perf/webui").catch(() => null),
  ]);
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

    <section class="card" id="webui-perf"></section>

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

  paintPerf(root.querySelector("#webui-perf"), perf);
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
