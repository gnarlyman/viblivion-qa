/** Builds: registered Retail / viblivion binaries, PE audit, local exe registration, and Build A vs Build B regression comparison. */
import {
  apiGet,
  apiPost,
  badge,
  cardHead,
  cmpHref,
  deltaSpan,
  emptyState,
  engineTag,
  enqueueJob,
  esc,
  fmtRelative,
  fmtTime,
  pageHeader,
  parseHash,
  pctSpan,
  showToast,
  tag,
} from "../api.js";

const buildState = {
  tag: "latest",
  ref: "HEAD",
  exePath: "",
  exeLabel: "",
  cmpBaseId: "",
  cmpCandId: "",
  cmpFilter: "diff", // "diff" | "all"
  cmpReport: null,
};

function renderBuildCompareBody(rep) {
  if (!rep) {
    return `<div class="muted small">Select two viblivion builds and click <strong>Compare builds</strong> to inspect scenario-by-scenario regressions, fixes, and direct diffs.</div>`;
  }
  const counts = rep.counts || {};
  const summaryBadges = [
    ["REGRESSED_VS_RETAIL", counts.REGRESSED_VS_RETAIL || 0],
    ["NEW_CRASH", counts.NEW_CRASH || 0],
    ["IMPROVED_VS_RETAIL", counts.IMPROVED_VS_RETAIL || 0],
    ["CRASH_FIXED", counts.CRASH_FIXED || 0],
    ["CHANGED", counts.CHANGED || 0],
    ["IDENTICAL", counts.IDENTICAL || 0],
    ["UNDIFFED", counts.UNDIFFED || 0],
    ["MISSING_RUNS", counts.MISSING_RUNS || 0],
  ]
    .filter(([, n]) => n > 0)
    .map(([st, n]) => badge(st, `${st.replaceAll("_", " ").toLowerCase()}: ${n}`))
    .join(" ");

  const items = (rep.scenarios || []).filter((s) => {
    if (buildState.cmpFilter === "all") return true;
    return !["IDENTICAL", "MISSING_RUNS"].includes(s.status);
  });

  const rowsHtml = items
    .map((s) => {
      const pctA = s.retail_a?.headline_pct ?? null;
      const pctB = s.retail_b?.headline_pct ?? null;
      const directPct = s.direct_scorecard?.headline_pct ?? null;
      const canOpenDirect = s.run_a_id && s.run_b_id && s.run_a?.status === "ok" && s.run_b?.status === "ok";
      const openHref = canOpenDirect ? cmpHref(s.run_a_id, s.run_b_id) : `#compare?scenario=${encodeURIComponent(s.scenario_name)}`;
      return `
        <tr class="${["REGRESSED_VS_RETAIL", "NEW_CRASH", "BOTH_FAILED"].includes(s.status) ? "is-bad" : ""}">
          <td class="mono"><a href="${openHref}">${esc(s.scenario_name)}</a></td>
          <td>${s.subsystem ? tag(s.subsystem) : ""}</td>
          <td>${badge(s.status)}</td>
          <td class="mono muted">${s.run_a_id ? `#${s.run_a_id} (${esc(s.run_a?.status || "?")})` : "—"}</td>
          <td class="mono">${s.run_b_id ? `#${s.run_b_id} (${esc(s.run_b?.status || "?")})` : "—"}</td>
          <td class="num">${pctSpan(pctA)}</td>
          <td class="num">${pctSpan(pctB)} ${pctA !== null && pctB !== null ? deltaSpan(pctB, pctA) : ""}</td>
          <td class="num">${pctSpan(directPct)}</td>
          <td class="row-actions">${canOpenDirect ? `<a class="btn btn-sm btn-ghost" href="${openHref}">Diff A↔B</a>` : ""}</td>
        </tr>`;
    })
    .join("");

  return `
    <div class="toolbar-row" style="justify-content:space-between;">
      <div class="toolbar" style="gap:6px;">${summaryBadges || `<span class="muted small">No scenarios compared.</span>`}</div>
      <div class="segmented" id="bld-cmp-filter">
        <button type="button" data-f="diff" class="${buildState.cmpFilter === "diff" ? "active" : ""}">Differences &amp; active</button>
        <button type="button" data-f="all" class="${buildState.cmpFilter === "all" ? "active" : ""}">All ${rep.total_scenarios || 0}</button>
      </div>
    </div>
    ${
      rowsHtml
        ? `<div class="table-wrap is-scroll"><table class="data-table">
             <thead><tr><th>Scenario</th><th>Subsystem</th><th>Outcome</th><th>Build A run</th><th>Build B run</th><th class="num">A vs Retail</th><th class="num">B vs Retail</th><th class="num">Direct A↔B</th><th></th></tr></thead>
             <tbody>${rowsHtml}</tbody></table></div>`
        : emptyState("No differences in this filter", "Switch to All to see identical or unrun scenarios.")
    }`;
}

export async function renderBuilds(root) {
  const data = await apiGet("/api/builds?compact=true");
  const builds = data.builds || [];
  const vibBuilds = builds.filter((b) => b.engine_kind === "viblivion" && b.status === "ready");
  const defaultVib = vibBuilds[0] || null;

  if (vibBuilds.length >= 2) {
    if (!vibBuilds.some((b) => String(b.id) === String(buildState.cmpCandId))) {
      buildState.cmpCandId = String(vibBuilds[0].id);
    }
    if (!vibBuilds.some((b) => String(b.id) === String(buildState.cmpBaseId)) || buildState.cmpBaseId === buildState.cmpCandId) {
      const second = vibBuilds.find((b) => String(b.id) !== String(buildState.cmpCandId)) || vibBuilds[1];
      buildState.cmpBaseId = String(second.id);
    }
  }

  const rows = builds
    .map((b) => {
      const pe = b.pe_audit || {};
      const peCell =
        b.engine_kind === "retail"
          ? `<span class="muted">32-bit retail</span>`
          : pe.ok === true
            ? badge("ok", `x64 clean · ${(pe.delay_imports || []).length} delay`)
            : pe.ok === false
              ? badge("fail", "PE issues")
              : `<span class="muted">—</span>`;
      const exePath = b.exe_path || "—";
      return `
        <tr>
          <td class="mono muted">#${b.id}</td>
          <td>${engineTag(b.engine_kind)}</td>
          <td class="mono">${esc(b.label || "—")} ${defaultVib && defaultVib.id === b.id ? tag("default", { tone: "info" }) : ""}</td>
          <td class="mono">${esc(b.branch || "—")}${b.git_sha ? ` <span class="muted">@${esc(b.git_sha.slice(0, 8))}</span>` : ""}</td>
          <td>${badge(b.status)}</td>
          <td>${peCell}</td>
          <td class="mono muted exe-cell small" title="${esc(exePath)}">${esc(exePath)}</td>
          <td class="muted" title="${esc(fmtTime(b.created_at))}">${esc(fmtRelative(b.created_at))}</td>
        </tr>`;
    })
    .join("");

  const buildOpts = (selId) =>
    vibBuilds
      .map(
        (b) =>
          `<option value="${b.id}" ${String(b.id) === String(selId) ? "selected" : ""}>#${b.id} · ${esc(
            b.label || b.branch || "viblivion"
          )}</option>`
      )
      .join("");

  root.innerHTML = `
    ${pageHeader({
      title: "Builds",
      subtitle: "Manage viblivion releases, local executables, and worktree builds. Launches use the newest ready build unless pinned in Run settings.",
      actions: `
        <div class="inline-form">
          <input id="bld-tag" class="input input-sm mono" style="width:105px;" value="${esc(buildState.tag)}" placeholder="latest / v0.0.2">
          <button id="bld-fetch" class="btn btn-sm">Fetch release</button>
        </div>
        <div class="inline-form">
          <input id="bld-ref" class="input input-sm mono" style="width:120px;" value="${esc(buildState.ref)}" placeholder="HEAD / branch">
          <button id="bld-build" class="btn btn-sm btn-primary" title="Compile from local viblivion source checkout">Build git ref</button>
        </div>`,
    })}

    <section class="card" id="build-stability"></section>

    <section class="card toolbar-card">
      <div class="toolbar-row">
        <span class="field-label">Register local executable</span>
        <input id="bld-exe-path" class="input input-sm mono grow" value="${esc(buildState.exePath)}" placeholder="Path to Oblivion64.exe (e.g. C:\\Builds\\viblivion\\Oblivion64.exe)">
        <input id="bld-exe-label" class="input input-sm mono" style="width:160px;" value="${esc(buildState.exeLabel)}" placeholder="Optional label">
        <button id="bld-register" class="btn btn-sm">Register exe</button>
      </div>
    </section>

    <section class="card">
      ${cardHead(`Registered builds <span class="count">${builds.length}</span>`)}
      ${
        rows
          ? `<div class="table-wrap"><table class="data-table">
               <thead><tr><th>ID</th><th>Engine</th><th>Label</th><th>Git ref</th><th>Status</th><th>PE / DLL audit</th><th>Executable</th><th>Created</th></tr></thead>
               <tbody>${rows}</tbody></table></div>`
          : emptyState("No builds registered yet", "Fetch a GitHub release above or register a local Oblivion64.exe binary.")
      }
    </section>

    ${
      vibBuilds.length >= 2
        ? `<section class="card" id="bld-cmp-card">
             ${cardHead("Compare Builds (A vs B)", {
               sub: "Regression summary across scenarios for any two registered viblivion builds",
               actions: `
                 <div class="inline-form">
                   <span class="muted small">Build A</span>
                   <select id="bld-cmp-a" class="select select-sm mono">${buildOpts(buildState.cmpBaseId)}</select>
                   <span class="muted small">vs Build B</span>
                   <select id="bld-cmp-b" class="select select-sm mono">${buildOpts(buildState.cmpCandId)}</select>
                   <button id="bld-cmp-run" class="btn btn-sm btn-primary">Compare builds</button>
                 </div>`,
             })}
             <div id="bld-cmp-body">${renderBuildCompareBody(buildState.cmpReport)}</div>
           </section>`
        : ""
    }
  `;

  if (builds.length) {
    const { renderStability } = await import("./build_stability.js");
    renderStability(root.querySelector("#build-stability"), builds, parseHash().params.get("build") || defaultVib?.id);
  }

  document.getElementById("bld-tag")?.addEventListener("input", (e) => {
    buildState.tag = e.target.value;
  });
  document.getElementById("bld-ref")?.addEventListener("input", (e) => {
    buildState.ref = e.target.value;
  });
  document.getElementById("bld-exe-path")?.addEventListener("input", (e) => {
    buildState.exePath = e.target.value;
  });
  document.getElementById("bld-exe-label")?.addEventListener("input", (e) => {
    buildState.exeLabel = e.target.value;
  });

  document.getElementById("bld-fetch")?.addEventListener("click", () => {
    const t = (buildState.tag || "latest").trim();
    enqueueJob("fetch_release", { tag: t }, { priority: 60, label: `release fetch ${t}` });
  });
  document.getElementById("bld-build")?.addEventListener("click", () => {
    const ref = (buildState.ref || "HEAD").trim();
    enqueueJob("viblivion_build", { ref }, { priority: 60, label: `build ${ref}` });
  });
  document.getElementById("bld-register")?.addEventListener("click", async (e) => {
    const exePath = buildState.exePath.trim();
    if (!exePath) {
      showToast("Enter the path to Oblivion64.exe", "warn");
      return;
    }
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const res = await apiPost("/api/builds/register", {
        exe_path: exePath,
        label: buildState.exeLabel.trim(),
      });
      buildState.exePath = "";
      buildState.exeLabel = "";
      showToast(`Registered build #${res.build_id} (${res.label})`, res.status === "ready" ? "ok" : "warn");
      renderBuilds(root);
    } catch (err) {
      showToast(err.message || "Failed to register executable", "fail");
      btn.disabled = false;
    }
  });

  const wireCmpBody = () => {
    document.querySelectorAll("#bld-cmp-filter [data-f]").forEach((btn) =>
      btn.addEventListener("click", () => {
        buildState.cmpFilter = btn.dataset.f;
        const body = document.getElementById("bld-cmp-body");
        if (body) {
          body.innerHTML = renderBuildCompareBody(buildState.cmpReport);
          wireCmpBody();
        }
      })
    );
  };
  wireCmpBody();

  document.getElementById("bld-cmp-a")?.addEventListener("change", (e) => {
    buildState.cmpBaseId = e.target.value;
  });
  document.getElementById("bld-cmp-b")?.addEventListener("change", (e) => {
    buildState.cmpCandId = e.target.value;
  });
  document.getElementById("bld-cmp-run")?.addEventListener("click", async (e) => {
    if (!buildState.cmpBaseId || !buildState.cmpCandId) return;
    if (buildState.cmpBaseId === buildState.cmpCandId) {
      showToast("Pick two distinct builds to compare", "warn");
      return;
    }
    const btn = e.currentTarget;
    btn.disabled = true;
    btn.textContent = "Comparing…";
    try {
      buildState.cmpReport = await apiGet(
        `/api/builds/compare?baseline_build_id=${encodeURIComponent(buildState.cmpBaseId)}&candidate_build_id=${encodeURIComponent(buildState.cmpCandId)}`
      );
      const body = document.getElementById("bld-cmp-body");
      if (body) {
        body.innerHTML = renderBuildCompareBody(buildState.cmpReport);
        wireCmpBody();
      }
    } catch (err) {
      showToast(err.message || "Build comparison failed", "fail");
    } finally {
      btn.disabled = false;
      btn.textContent = "Compare builds";
    }
  });
}
