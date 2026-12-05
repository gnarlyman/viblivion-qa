import {
  apiGet,
  apiPost,
  badge,
  closeModal,
  esc,
  fmtPct,
  fmtTime,
  openModal,
  parseHash,
  pctColorVar,
  setHash,
  showToast,
} from "../api.js";

const viewState = {
  mode: 1, // 1: Retail|viblivion, 2: Retail, 3: viblivion, 4: DIFF x4, 5: BLINK, 6: WIPE, 7: OVERLAY
  shotIndex: 0,
  boxIndex: -1,
  showExempt: true,
  zoom: 1.0,
  panX: 0,
  panY: 0,
  blinkOnA: true,
  blinkMs: 450,
  wipePct: 50,
  overlayAlpha: 0.5,
  blinkTimer: null,
  liveRefreshTimer: null,
  imgA: null,
  imgB: null,
  imgDiff: null,
  readCtxA: null,
  readCtxB: null,
  cmpData: null,
  comparisons: [],
  running: [],
  activeItem: null,
  pickerOpen: false,
  pickerQuery: "",
  pickerScenario: "",
  baseId: 0,
  candId: 0,
  keyHandler: null,
  mouseUpHandler: null,
};

function clearListeners() {
  if (viewState.blinkTimer) {
    clearInterval(viewState.blinkTimer);
    viewState.blinkTimer = null;
  }
  if (viewState.liveRefreshTimer) {
    clearTimeout(viewState.liveRefreshTimer);
    viewState.liveRefreshTimer = null;
  }
  if (viewState.keyHandler) {
    window.removeEventListener("keydown", viewState.keyHandler);
    viewState.keyHandler = null;
  }
  if (viewState.mouseUpHandler) {
    window.removeEventListener("mouseup", viewState.mouseUpHandler);
    viewState.mouseUpHandler = null;
  }
}

async function loadImageObj(sha) {
  if (!sha) return null;
  return new Promise((resolve) => {
    const im = new Image();
    im.onload = () => resolve(im);
    im.onerror = () => resolve(null);
    im.src = `/api/artifacts/${sha}`;
  });
}

function buildSampler(img) {
  if (!img || !img.naturalWidth || !img.naturalHeight) return null;
  const off = document.createElement("canvas");
  off.width = img.naturalWidth;
  off.height = img.naturalHeight;
  const ctx = off.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0);
  return { w: img.naturalWidth, h: img.naturalHeight, ctx };
}

function readPixel(sampler, x, y) {
  if (!sampler || x < 0 || y < 0 || x >= sampler.w || y >= sampler.h) return null;
  const d = sampler.ctx.getImageData(x, y, 1, 1).data;
  return [d[0], d[1], d[2]];
}

function resolveComparisonSelection(comparisons, params) {
  if (!comparisons.length) return { item: null, fellBack: false };
  const qBase = Number(params.get("baseline")) || 0;
  const qCand = Number(params.get("candidate")) || 0;
  const qScenario = (params.get("scenario") || "").trim();

  if (qBase && qCand) {
    const hit = comparisons.find(
      (c) => c.retail_run_id === qBase && c.viblivion_run_id === qCand
    );
    if (hit) return { item: hit, fellBack: false };
  }
  if (!qBase && qCand) {
    const hit = comparisons.find((c) => c.viblivion_run_id === qCand);
    if (hit) return { item: hit, fellBack: false };
  }
  if (qScenario) {
    const hit = comparisons.find((c) => c.scenario_name === qScenario);
    if (hit) return { item: hit, fellBack: false };
  }

  return {
    item: comparisons[0],
    fellBack: Boolean(qBase || qCand || qScenario),
  };
}

function renderLiveBannerHtml(running) {
  if (!running || !running.length) return "";
  return running
    .map((item) => {
      const isQueued = item.status === "queued";
      const target = Number(item.target_exit_frame || 0);
      const pct = target > 0 ? Math.min(100, Math.round((item.frames_run * 100) / target)) : 0;
      const engineTxt = item.active_engine ? ` · ${item.active_engine}` : "";
      const progTxt =
        item.active_run_id !== null && item.active_run_id !== undefined
          ? `${item.frames_run} / ${target || "?"} f · ${item.shots_captured} / ${item.expected_shots || "?"} shots (${pct}%)`
          : "Waiting for worker slot";
      return `
        <div class="cmp-live-row ${isQueued ? "is-queued" : ""}">
          <div class="toolbar" style="gap:8px;">
            <span class="cmp-pulse-dot" aria-hidden="true"></span>
            ${badge(isQueued ? "queued" : "running", isQueued ? "QUEUED" : "RUNNING")}
            <strong class="mono">${esc(item.scenario_name)}</strong>
            <span class="badge cmp-badge-live">${esc(item.phase)}${esc(engineTxt)}</span>
            ${item.viblivion_build_label ? `<span class="badge badge-muted">${esc(item.viblivion_build_label)}</span>` : ""}
          </div>
          <div class="toolbar" style="gap:10px;margin-left:auto;">
            <span class="mono muted" style="font-size:12px;">${esc(progTxt)}</span>
            <a class="btn btn-sm btn-ghost" href="#live">Watch Live &rarr;</a>
          </div>
        </div>`;
    })
    .join("");
}

function renderOlderNoticeHtml(activeItem, comparisons) {
  if (!activeItem || activeItem.is_latest_for_scenario) return "";
  const latest =
    comparisons.find((c) => c.scenario_name === activeItem.scenario_name && c.is_latest_for_scenario) ||
    comparisons[0];
  if (!latest) return "";
  const rank = Number(activeItem.age_rank || 0) + 1;
  const total = Number(activeItem.scenario_total_comparisons || comparisons.length);
  return `
    <div class="cmp-older-notice">
      <span>
        Viewing an <strong>older comparison</strong> for
        <span class="mono">${esc(activeItem.scenario_name)}</span>
        (#${rank} of ${total} runs).
      </span>
      <button
        type="button"
        id="cmp-jump-latest"
        class="btn btn-sm btn-primary"
        data-base="${latest.retail_run_id}"
        data-cand="${latest.viblivion_run_id}"
      >
        Jump to Latest (#${latest.retail_run_id} vs #${latest.viblivion_run_id}) &rarr;
      </button>
    </div>`;
}

function renderCompletedCardHtml(c, activeItem) {
  const isActive =
    activeItem &&
    c.retail_run_id === activeItem.retail_run_id &&
    c.viblivion_run_id === activeItem.viblivion_run_id;
  const isLatest = Boolean(c.is_latest_for_scenario);
  const rank = Number(c.age_rank || 0) + 1;
  const total = Number(c.scenario_total_comparisons || 1);
  const headlineTxt =
    c.headline_pct !== null && c.headline_pct !== undefined
      ? `${Number(c.headline_pct).toFixed(1)}% Parity`
      : `SSIM ${c.mean_ssim !== null && c.mean_ssim !== undefined ? Number(c.mean_ssim).toFixed(3) : "—"}`;
  const vBadge = c.undiffed ? "UNDIFFED" : c.verdict_label || c.overall_status;
  const thumbHtml = c.thumb_sha
    ? `<img class="cmp-card-thumb" src="/api/artifacts/${esc(c.thumb_sha)}" alt="${esc(c.scenario_name)}" loading="lazy">`
    : `<div class="cmp-card-thumb mono">no img</div>`;

  return `
    <button
      type="button"
      class="cmp-card ${isActive ? "active" : ""} ${isLatest ? "" : "is-older"}"
      data-pick-base="${c.retail_run_id}"
      data-pick-cand="${c.viblivion_run_id}"
    >
      ${thumbHtml}
      <div class="cmp-card-body">
        <div class="cmp-card-top">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0;">
            <strong class="mono" style="font-size:13px;">${esc(c.scenario_name)}</strong>
            ${
              isLatest
                ? `<span class="badge cmp-badge-latest">LATEST</span>`
                : `<span class="badge cmp-badge-older">OLDER #${rank}/${total}</span>`
            }
            ${c.retail_oracle_stale ? `<span class="badge badge-warn" title="Retail baseline captured before latest oracle parity settings">STALE RETAIL</span>` : ""}
          </div>
          ${isActive ? `<span class="badge badge-intentional">Viewing</span>` : ""}
        </div>
        <div class="cmp-card-mid">
          <span>Retail #${c.retail_run_id} vs viblivion #${c.viblivion_run_id}</span>
          <span class="muted">${esc(c.viblivion_run?.build_label || "viblivion")}</span>
        </div>
        <div class="cmp-card-foot">
          <span style="display:inline-flex;align-items:center;gap:6px;">
            ${badge(c.undiffed ? "queued" : vBadge, vBadge)}
            <span class="mono" style="color:${pctColorVar(c.headline_pct)};font-weight:700;">${esc(headlineTxt)}</span>
          </span>
          <span class="mono">${esc(fmtTime(c.compared_at))}</span>
        </div>
      </div>
    </button>`;
}

function renderRunningCardHtml(item) {
  const isQueued = item.status === "queued";
  const target = Number(item.target_exit_frame || 0);
  const pct = target > 0 ? Math.min(100, Math.round((item.frames_run * 100) / target)) : 0;
  const thumbHtml = item.latest_shot_sha
    ? `<img class="cmp-card-thumb" src="/api/artifacts/${esc(item.latest_shot_sha)}" alt="${esc(item.scenario_name)}">`
    : `<div class="cmp-card-thumb mono">${isQueued ? "queued" : "live"}</div>`;
  return `
    <div class="cmp-card is-live">
      ${thumbHtml}
      <div class="cmp-card-body">
        <div class="cmp-card-top">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <strong class="mono" style="font-size:13px;">${esc(item.scenario_name)}</strong>
            ${badge(isQueued ? "queued" : "running", isQueued ? "QUEUED" : "RUNNING")}
          </div>
          <span class="badge cmp-badge-live">${esc(item.phase)}</span>
        </div>
        <div class="cmp-card-mid">
          <span>Retail vs viblivion</span>
          ${item.viblivion_build_label ? `<span class="muted">${esc(item.viblivion_build_label)}</span>` : ""}
        </div>
        <div class="progress-track" style="height:6px;margin-top:2px;">
          <div class="progress-fill" style="width:${pct}%;"></div>
        </div>
        <div class="cmp-card-foot">
          <span class="mono">${item.frames_run}/${target || "?"}f · ${item.shots_captured}/${item.expected_shots || "?"} shots</span>
          <a class="mono" href="#live">Watch Live &rarr;</a>
        </div>
      </div>
    </div>`;
}

function renderPickerGroupsHtml() {
  const host = document.getElementById("cmp-picker-groups");
  if (!host) return;

  const q = viewState.pickerQuery.trim().toLowerCase();
  const scFilter = viewState.pickerScenario;
  const matchesFilter = (item) => {
    if (scFilter && item.scenario_name !== scFilter) return false;
    if (!q) return true;
    const hay = [
      item.scenario_name,
      item.subsystem,
      item.viblivion_build_label || item.viblivion_run?.build_label,
      item.retail_run_id ? `retail #${item.retail_run_id}` : "",
      item.viblivion_run_id ? `viblivion #${item.viblivion_run_id}` : "",
      item.phase,
    ]
      .join(" ")
      .toLowerCase();
    return hay.includes(q);
  };

  const liveFiltered = viewState.running.filter(matchesFilter);
  const compFiltered = viewState.comparisons.filter(matchesFilter);
  const latestFiltered = compFiltered.filter((c) => c.is_latest_for_scenario);
  const olderFiltered = compFiltered.filter((c) => !c.is_latest_for_scenario);

  const sections = [];
  if (liveFiltered.length) {
    sections.push(`
      <div class="cmp-picker-group">
        <div class="cmp-picker-group-head">
          <span>Running &amp; Queued (${liveFiltered.length})</span>
          <span class="muted">Live execution updates automatically</span>
        </div>
        <div class="cmp-picker-grid">
          ${liveFiltered.map((r) => renderRunningCardHtml(r)).join("")}
        </div>
      </div>`);
  }

  if (latestFiltered.length) {
    sections.push(`
      <div class="cmp-picker-group">
        <div class="cmp-picker-group-head">
          <span>Latest Comparisons (${latestFiltered.length})</span>
          <span class="muted">Most recent Retail vs viblivion run per scenario</span>
        </div>
        <div class="cmp-picker-grid">
          ${latestFiltered.map((c) => renderCompletedCardHtml(c, viewState.activeItem)).join("")}
        </div>
      </div>`);
  }

  if (olderFiltered.length) {
    sections.push(`
      <div class="cmp-picker-group">
        <div class="cmp-picker-group-head">
          <span>Older Comparisons (${olderFiltered.length})</span>
          <span class="muted">Historical baselines &amp; prior builds</span>
        </div>
        <div class="cmp-picker-grid">
          ${olderFiltered.map((c) => renderCompletedCardHtml(c, viewState.activeItem)).join("")}
        </div>
      </div>`);
  }

  host.innerHTML =
    sections.join("") ||
    `<div class="empty-state" style="padding:20px;">No comparisons match the current filter.</div>`;

  host.querySelectorAll("[data-pick-base][data-pick-cand]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const b = Number(btn.dataset.pickBase);
      const c = Number(btn.dataset.pickCand);
      viewState.pickerOpen = false;
      setHash("compare", { baseline: b, candidate: c });
    });
  });
}

function wireOlderJumpHandler() {
  document.getElementById("cmp-jump-latest")?.addEventListener("click", (e) => {
    const b = Number(e.currentTarget.dataset.base);
    const c = Number(e.currentTarget.dataset.cand);
    viewState.pickerOpen = false;
    setHash("compare", { baseline: b, candidate: c });
  });
}

function updateTriggerSummary() {
  const trig = document.getElementById("cmp-picker-toggle");
  if (!trig || !viewState.activeItem) return;
  const active = viewState.activeItem;
  const isLatest = Boolean(active.is_latest_for_scenario);
  const rank = Number(active.age_rank || 0) + 1;
  const total = Number(active.scenario_total_comparisons || 1);
  const scPct = viewState.cmpData?.scorecard?.headline_pct ?? active.headline_pct;
  const pctTxt =
    scPct !== null && scPct !== undefined
      ? `${Number(scPct).toFixed(1)}% Parity`
      : `SSIM ${active.mean_ssim !== null && active.mean_ssim !== undefined ? Number(active.mean_ssim).toFixed(4) : "—"}`;

  trig.setAttribute("aria-expanded", viewState.pickerOpen ? "true" : "false");
  trig.innerHTML = `
    <strong class="mono">${esc(active.scenario_name)}</strong>
    ${
      isLatest
        ? `<span class="badge cmp-badge-latest">LATEST</span>`
        : `<span class="badge badge-warn">OLDER #${rank}/${total}</span>`
    }
    <span class="mono" style="color:${pctColorVar(scPct)};font-weight:700;">${esc(pctTxt)}</span>
    <span class="mono" style="color:var(--accent);font-size:12px;">
      Switch Comparison ${viewState.pickerOpen ? "&#9652;" : "&#9662;"} (${viewState.comparisons.length})
    </span>`;
}

export function patchCompareLive(topic, payload = {}) {
  if (topic === "compare_finished" && payload.baseline_run_id && payload.candidate_run_id) {
    showToast(
      `New comparison ready (#${payload.baseline_run_id} Retail vs #${payload.candidate_run_id} viblivion)`,
      "ok",
      {
        label: "View Latest \u2192",
        href: `#compare?baseline=${payload.baseline_run_id}&candidate=${payload.candidate_run_id}`,
      }
    );
  }

  if (viewState.liveRefreshTimer) return;
  viewState.liveRefreshTimer = setTimeout(async () => {
    viewState.liveRefreshTimer = null;
    if (!document.getElementById("cmp-stage")) return;
    try {
      const data = await apiGet("/api/comparisons?limit=150");
      viewState.running = data.running || [];
      viewState.comparisons = data.comparisons || [];
      if (viewState.activeItem) {
        const refreshed = viewState.comparisons.find(
          (c) =>
            c.retail_run_id === viewState.activeItem.retail_run_id &&
            c.viblivion_run_id === viewState.activeItem.viblivion_run_id
        );
        if (refreshed) viewState.activeItem = refreshed;
      }
      const bannerEl = document.getElementById("cmp-live-banner");
      if (bannerEl) bannerEl.innerHTML = renderLiveBannerHtml(viewState.running);
      const olderSlot = document.getElementById("cmp-older-slot");
      if (olderSlot) {
        olderSlot.innerHTML = renderOlderNoticeHtml(viewState.activeItem, viewState.comparisons);
        wireOlderJumpHandler();
      }
      updateTriggerSummary();
      if (viewState.pickerOpen) {
        renderPickerGroupsHtml();
      }
    } catch {
      // Transient poll failure; next SSE event will refresh cleanly.
    }
  }, 300);
}

function renderSemanticState(stateCmp) {
  if (!stateCmp?.comparable) {
    const refN = stateCmp?.ref_count ?? 0;
    const candN = stateCmp?.cand_count ?? 0;
    return `
      <div class="empty-state" style="padding:20px;">
        Semantic state alignment unavailable for this pair
        <span class="mono">(Retail samples: ${refN}, viblivion samples: ${candN})</span>.
      </div>`;
  }

  const m = stateCmp.metrics || {};
  const maxYawDeg = ((Number(m.max_yaw_drift || 0) * 180) / Math.PI).toFixed(1);
  const maxPitchDeg = ((Number(m.max_pitch_drift || 0) * 180) / Math.PI).toFixed(1);
  const rows = stateCmp.matched_samples || [];

  const tableHtml = rows.length
    ? `<div class="table-wrap" style="margin-top:10px;">
         <table class="state-table">
           <thead>
             <tr>
               <th>World Frame</th>
               <th>Retail / viblivion Frame</th>
               <th>Cells (Retail / viblivion)</th>
               <th>Retail Pos (X, Y, Z)</th>
               <th>viblivion Pos (X, Y, Z)</th>
               <th>Pos Δ</th>
               <th>Yaw Retail / viblivion</th>
               <th>Yaw Δ</th>
             </tr>
           </thead>
           <tbody>
             ${rows
               .map((row) => {
                 const rp = row.ref_pos.map((v) => v.toFixed(1)).join(", ");
                 const cp = row.cand_pos.map((v) => v.toFixed(1)).join(", ");
                 const gapStr =
                   row.frame_gap === 0 ? "0" : `${row.frame_gap > 0 ? "+" : ""}${row.frame_gap}`;
                 const posCls =
                   row.pos_drift > 1.0
                     ? "style='color:var(--amber)'"
                     : "style='color:var(--emerald)'";
                 return `
                   <tr>
                     <td class="mono">wf=${row.key} <span class="muted">(Δ${gapStr})</span></td>
                     <td class="mono">${row.ref_frame} / ${row.cand_frame}</td>
                     <td class="mono">${esc(row.ref_cell)} / ${esc(row.cand_cell)}</td>
                     <td class="mono muted">${rp}</td>
                     <td class="mono">${cp}</td>
                     <td class="mono" ${posCls}>${row.pos_drift.toFixed(3)}</td>
                     <td class="mono">${row.ref_yaw_deg.toFixed(1)}° / ${row.cand_yaw_deg.toFixed(1)}°</td>
                     <td class="mono">${row.yaw_drift_deg.toFixed(1)}°</td>
                   </tr>`;
               })
               .join("")}
           </tbody>
         </table>
       </div>`
    : "";

  const findingsHtml = (stateCmp.findings || []).length
    ? `<div class="toolbar" style="margin-top:8px;">
         <span class="field-label">Findings:</span>
         ${(stateCmp.findings || [])
           .map(
             (f) =>
               `<span class="badge badge-known_bug">${esc(f.metric)}=${esc(f.value)} (thresh ${esc(f.threshold)})</span>`
           )
           .join("")}
       </div>`
    : `<div style="margin-top:8px;">${badge("match", `NO STATE FINDINGS (${stateCmp.track_match_pct !== undefined ? `${stateCmp.track_match_pct}%` : "100%"})`)}</div>`;

  return `
    <div class="state-grid">
      <div class="state-stat">
        <div class="state-stat-k">Aligned By</div>
        <div class="state-stat-v">${esc(stateCmp.aligned_by)} (${stateCmp.shared_samples})</div>
        <div class="muted" style="font-size:11px;">src: ${esc(stateCmp.cand_source || "state")} · gap≤${m.max_frame_gap_used ?? 0}</div>
      </div>
      <div class="state-stat">
        <div class="state-stat-k">Start / Max Pos Drift</div>
        <div class="state-stat-v">${m.start_pos_drift ?? "—"} / ${m.max_pos_drift} u</div>
        <div class="muted" style="font-size:11px;">world entry Retail f${stateCmp.ref_world_entry ?? "?"} · viblivion f${stateCmp.cand_world_entry ?? "?"}</div>
      </div>
      <div class="state-stat">
        <div class="state-stat-k">Cell / Mode Mismatches</div>
        <div class="state-stat-v">${m.cell_mismatches} / ${m.mode_mismatches}</div>
        <div class="muted" style="font-size:11px;">across ${stateCmp.shared_samples} paired samples</div>
      </div>
      <div class="state-stat">
        <div class="state-stat-k">Max Yaw / Pitch Drift</div>
        <div class="state-stat-v">${maxYawDeg}° / ${maxPitchDeg}°</div>
        <div class="muted" style="font-size:11px;">${m.max_yaw_drift} / ${m.max_pitch_drift} rad</div>
      </div>
    </div>
    ${findingsHtml}
    ${tableHtml}`;
}

function renderTrackCard(title, pct, subHtml) {
  const pctText = pct === null || pct === undefined ? "—" : `${Number(pct).toFixed(1)}%`;
  const barWidth = pct === null || pct === undefined ? 0 : Math.max(0, Math.min(100, Number(pct)));
  const color = pctColorVar(pct);
  return `
    <div class="track-card">
      <div class="track-card-top">
        <span class="track-card-title">${esc(title)}</span>
        <span class="track-card-pct" style="color:${color};">${esc(pctText)}</span>
      </div>
      <div class="track-bar">
        <div class="track-bar-fill" style="width:${barWidth}%;background:${color};"></div>
      </div>
      <div class="track-card-sub">${subHtml}</div>
    </div>`;
}

function renderScorecardSectionHtml(cmp) {
  const sc = cmp?.scorecard;
  if (!sc) return "";
  const tracks = sc.tracks || {};
  const vis = tracks.visual || {};
  const sm = tracks.state_memory || {};
  const ac = tracks.audio_config || {};
  const sr = tracks.stability_rhi || {};

  const visSub =
    vis.pct !== null && vis.pct !== undefined
      ? `Scene ${fmtPct(vis.scene_pct)} &middot; HUD ${fmtPct(vis.hud_pct)} &middot; Worst ${fmtPct(vis.worst_pct)} (${vis.shots || 0} shots)`
      : "No paired screenshots";
  const smSub =
    sm.pct !== null && sm.pct !== undefined
      ? `Track ${fmtPct(sm.track_pct)} (${sm.shared_samples || 0} pts) &middot; Saves ${fmtPct(sm.save_pct)} (${sm.save_checkpoints || 0})`
      : "No paired telemetry or save files";
  const acSub =
    ac.pct !== null && ac.pct !== undefined
      ? `RendererInfo ${fmtPct(ac.renderer_pct)} &middot; Audio ${fmtPct(ac.audio_pct)} (${ac.audio_errors || 0} err)`
      : "Logs unavailable";
  const srSub = `RHI ${sr.rhi_errors || 0} err &middot; Vk ${sr.vk_errors || 0} err &middot; ${sr.hard_gate_ok ? "Clean host/exit" : "Gate failed"}`;

  const whatItems = (cmp.what_was_compared || [])
    .map(
      (item) => `
      <div class="scope-row">
        <div>
          <strong>${esc(item.label)}</strong>
          <div class="muted" style="font-size:11px;">${esc(item.detail)}</div>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
          ${item.pct !== null && item.pct !== undefined ? `<span class="mono" style="color:${pctColorVar(item.pct)};font-weight:700;">${Number(item.pct).toFixed(1)}%</span>` : ""}
          ${badge(item.status)}
        </div>
      </div>`
    )
    .join("");

  const excl = cmp.excluded_non_comparable || {};
  const structItems = (excl.structural || [])
    .map(
      (x) => `
      <div class="scope-row">
        <div>
          <strong>${esc(x.label)}</strong>
          <div class="muted" style="font-size:11px;">${esc(x.reason)}</div>
        </div>
        ${badge("muted", x.category || "EXCLUDED")}
      </div>`
    )
    .join("");

  const visExItems = (excl.visual_exemptions || [])
    .map(
      (x) => `
      <div class="scope-row">
        <div>
          <strong class="mono">f${x.frame}: ${esc(x.label)}</strong>
          <div class="muted" style="font-size:11px;">Rect (${x.x},${x.y} ${x.w}x${x.h}) &middot; ${esc(x.reason)}</div>
        </div>
        ${badge("intentional", x.category || "STOCHASTIC_VFX")}
      </div>`
    )
    .join("");

  const gateHtml = sc.hard_gate_failed
    ? `<div class="hard-gate-banner">
         <strong>HARD GATE TRIGGERED:</strong> ${esc((sc.hard_gate_reasons || []).join(" · "))}.
         Overall verdict capped at <strong>STATE/SYSTEM FAILURE</strong> even if visuals look close.
       </div>`
    : "";

  const profLabel = sc.parity_profile === "62hz_parity" ? "62 Hz Parity Profile" : sc.parity_profile || "Standard";

  return `
    <section class="card">
      <div class="scorecard-hero">
        <div class="scorecard-headline-group">
          <div class="scorecard-pct-pill" style="color:${pctColorVar(sc.headline_pct)};">
            ${fmtPct(sc.headline_pct)}
          </div>
          <div class="scorecard-meta-col">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              ${badge(sc.verdict_label)}
              <span class="badge badge-muted">${esc(profLabel)}</span>
              ${
                sc.comparable_coverage_pct !== null && sc.comparable_coverage_pct !== undefined
                  ? `<span class="badge badge-intentional">Comparable Pixels: ${Number(sc.comparable_coverage_pct).toFixed(2)}%</span>`
                  : ""
              }
            </div>
            <div class="muted" style="font-size:12px;">
              Composite Parity = 50% Visual + 35% State &amp; Save Memory + 15% Audio/Config (gated by Stability &amp; Discrete Invariants)
            </div>
          </div>
        </div>
        <div class="toolbar">
          <button type="button" id="cmp-recompute-btn" class="btn btn-sm btn-ghost" title="Re-run scorecard & save diffs and persist to Ledger">
            &#8635; Recompute Scorecard
          </button>
        </div>
      </div>

      ${gateHtml}

      <div class="track-grid">
        ${renderTrackCard("Visual Parity", vis.pct, visSub)}
        ${renderTrackCard("State & Save Memory", sm.pct, smSub)}
        ${renderTrackCard("Audio & Config", ac.pct, acSub)}
        ${renderTrackCard("Stability & Vulkan RHI", sr.pct, srSub)}
      </div>

      <div class="scope-grid">
        <div class="scope-box">
          <div class="scope-box-title">
            <span>What Was Compared (Passes Included)</span>
            <span class="mono">${(cmp.what_was_compared || []).length} dimensions</span>
          </div>
          <div class="scope-list">${whatItems}</div>
        </div>
        <div class="scope-box">
          <div class="scope-box-title">
            <span>Excluded (Non-Comparable Engine Differences)</span>
            <span class="mono">${(excl.visual_exemptions || []).length} masked ROI(s)</span>
          </div>
          <div class="scope-list">
            ${visExItems}
            ${structItems}
          </div>
        </div>
      </div>
    </section>`;
}

function formatCoreCheckValue(val) {
  if (Array.isArray(val)) return val.join(", ");
  if (val && typeof val === "object") return JSON.stringify(val);
  return String(val);
}

function renderPluginsCoreRows(c) {
  const refList = Array.isArray(c.ref) ? c.ref : [];
  const candList = Array.isArray(c.cand) ? c.cand : [];
  const refSet = new Set(refList);
  const candSet = new Set(candList);
  const missing = refList.filter((p) => !candSet.has(p));
  const extra = candList.filter((p) => !refSet.has(p));
  const maxLen = Math.max(refList.length, candList.length);
  let slotDiffs = 0;
  for (let i = 0; i < maxLen; i += 1) {
    if (refList[i] !== candList[i]) slotDiffs += 1;
  }

  let deltaText;
  if (c.passed) {
    deltaText = "Count & order match";
  } else if (missing.length === 0 && extra.length === 0 && refList.length === candList.length) {
    deltaText = `Order differs (${slotDiffs} slot${slotDiffs === 1 ? "" : "s"})`;
  } else {
    const parts = [];
    if (missing.length) parts.push(`-${missing.length} missing`);
    if (extra.length) parts.push(`+${extra.length} extra`);
    if (slotDiffs) parts.push(`${slotDiffs} slot(s) differ`);
    deltaText = parts.join(", ") || "Differs";
  }

  let detailBodyHtml;
  if (c.passed) {
    const chips = refList
      .map((p, idx) => {
        const slotHex = idx.toString(16).toUpperCase().padStart(2, "0");
        return `<span class="plugin-chip"><span class="muted">${slotHex}</span> ${esc(p)}</span>`;
      })
      .join("");
    detailBodyHtml = chips
      ? `<div class="plugins-grid">${chips}</div>`
      : `<div class="muted" style="margin-top:6px;font-size:11.5px;">No active plugins recorded.</div>`;
  } else {
    const pills = [
      ...missing.map((p) => `<span class="badge badge-fail">- ${esc(p)}</span>`),
      ...extra.map((p) => `<span class="badge badge-warn">+ ${esc(p)}</span>`),
    ].join("");
    const pillsHtml = pills ? `<div class="plugins-diff-pills">${pills}</div>` : "";
    const diffRows = [];
    for (let i = 0; i < maxLen; i += 1) {
      const rName = refList[i];
      const cName = candList[i];
      const slotHex = i.toString(16).toUpperCase().padStart(2, "0");
      const same = rName === cName && rName !== undefined;
      let stBadge;
      if (same) {
        stBadge = badge("pass", "MATCH");
      } else if (rName === undefined) {
        stBadge = badge("warn", "EXTRA");
      } else if (cName === undefined) {
        stBadge = badge("fail", "MISSING");
      } else if (candSet.has(rName) || refSet.has(cName)) {
        stBadge = badge("warn", "MOVED");
      } else {
        stBadge = badge("fail", "DIFF");
      }
      diffRows.push(`
        <tr class="${same ? "" : "is-diff"}">
          <td class="mono muted">${slotHex}</td>
          <td class="mono">${rName !== undefined ? esc(rName) : `<span class="muted">—</span>`}</td>
          <td class="mono">${cName !== undefined ? esc(cName) : `<span class="muted">—</span>`}</td>
          <td>${stBadge}</td>
        </tr>`);
    }
    detailBodyHtml = `
      ${pillsHtml}
      <table class="plugins-diff-table">
        <thead><tr><th>#</th><th>Retail</th><th>viblivion</th><th>Status</th></tr></thead>
        <tbody>${diffRows.join("")}</tbody>
      </table>`;
  }

  const summaryText = c.passed
    ? `Show load order (${refList.length} plugins — count & order match)`
    : `Inspect plugin differences (${deltaText})`;

  return `
    <tr>
      <td class="mono">${esc(c.name)}</td>
      <td class="mono muted">${refList.length} plugins</td>
      <td class="mono">${candList.length} plugins</td>
      <td class="mono">${esc(deltaText)}</td>
      <td>${badge(c.passed ? "pass" : "fail", c.passed ? "MATCH" : "DIFF")}</td>
    </tr>
    <tr class="plugins-detail-row">
      <td colspan="5">
        <details class="plugins-disclosure"${c.passed ? "" : " open"}>
          <summary>${esc(summaryText)}</summary>
          ${detailBodyHtml}
        </details>
      </td>
    </tr>`;
}

function renderSaveComparisonsHtml(saveCmps) {
  if (!saveCmps || !saveCmps.length) {
    return `
      <div class="empty-state" style="padding:20px;">
        No \`.ess\` save checkpoints captured in one or both runs yet (re-run the scenario to capture <code>qa_start.ess</code> / <code>qa_end.ess</code> and diff invisible memory state).
      </div>`;
  }

  return saveCmps
    .map((sc) => {
      if (!sc.comparable) {
        return `
          <div class="save-cp-card">
            <div class="toolbar" style="justify-content:space-between;">
              <strong class="mono">Checkpoint: ${esc(sc.checkpoint)}</strong>
              ${badge("fail", sc.reason || "UNCOMPARABLE")}
            </div>
          </div>`;
      }
      const gl = sc.globals_summary || {};
      const rc = sc.records_summary || {};
      const dyn = rc.dynamic_ref_count || {};
      const catEntries = Object.entries(rc.by_category || {})
        .map(([k, v]) => `${k}: ${v.matched}/${v.total}`)
        .join(" · ");

      const coreRows = (sc.core_checks || [])
        .map((c) => {
          if (c.name === "plugins") return renderPluginsCoreRows(c);
          return `
          <tr>
            <td class="mono">${esc(c.name)}</td>
            <td class="mono muted wrap-cell">${esc(formatCoreCheckValue(c.ref))}</td>
            <td class="mono wrap-cell">${esc(formatCoreCheckValue(c.cand))}</td>
            <td class="mono">${c.delta !== undefined ? esc(c.delta) : "—"}</td>
            <td>${badge(c.passed ? "pass" : "fail", c.passed ? "MATCH" : "DIFF")}</td>
          </tr>`;
        })
        .join("");

      const globalDiffRows = (gl.diffs || [])
        .map(
          (g) => `
          <tr>
            <td class="mono">${esc(g.form_id)} (${esc(g.name)})</td>
            <td class="mono muted">${esc(g.ref)}</td>
            <td class="mono">${esc(g.cand)}</td>
            <td class="mono">${esc(g.delta ?? "—")}</td>
            <td>${badge(g.reason === "time_phase" ? "warn" : "new_diff", g.reason)}</td>
          </tr>`
        )
        .join("");

      const playerRows = (rc.player_checks || [])
        .map(
          (p) => `
          <tr>
            <td class="mono">${esc(p.form_id)} (${esc(p.type)})</td>
            <td class="mono">${esc(p.ref_flags)} / ${esc(p.cand_flags)}</td>
            <td class="mono">${esc(p.ref_size)}B / ${esc(p.cand_size)}B</td>
            <td>${badge(p.matched ? "pass" : "fail", p.matched ? "MATCH" : "DIFF")}</td>
          </tr>`
        )
        .join("");

      const ds = sc.delta_summary || null;
      const dg = ds ? (ds.delta_globals || {}) : {};
      const dr = ds ? (ds.delta_records || {}) : {};
      const ddyn = ds ? (ds.dynamic_ref_delta || {}) : {};
      const deltaBadgeHtml = ds
        ? `<span class="badge ${ds.delta_match_pct >= 98 ? "badge-pass" : ds.delta_match_pct >= 80 ? "badge-warn" : "badge-fail"}" title="Mutated state vs ${esc(ds.seed_name || "weye.ess")}">Delta ${Number(ds.delta_match_pct).toFixed(2)}% (${ds.total_mutated} mut)</span>`
        : "";
      const deltaRows = ds
        ? (dr.mutated_records_sample || [])
            .map(
              (r) => `
              <tr>
                <td class="mono">${esc(r.form_id)} (${esc(r.type)})</td>
                <td>${esc(r.category)}</td>
                <td class="mono muted">${esc(r.ref_flags || "—")} / ${esc(r.cand_flags || "—")}</td>
                <td class="mono">${r.ref_size ?? "—"}B / ${r.cand_size ?? "—"}B${r.bytes_identical ? " · exact" : ""}</td>
                <td>${badge(r.matched ? "pass" : "fail", r.reason || (r.matched ? "matched" : "diff"))}</td>
              </tr>`
            )
            .join("")
        : "";
      const deltaBlockHtml = ds
        ? `<div class="scope-box" style="margin:6px 0;">
             <div class="scope-box-title">
               <span>Scenario Delta vs ${esc(ds.seed_name || "weye.ess")}</span>
               <span class="mono" style="color:${pctColorVar(ds.delta_match_pct)};font-weight:700;">
                 ${Number(ds.delta_match_pct).toFixed(2)}% · Globals ${dg.matched ?? 0}/${dg.total ?? 0} · Records ${dr.matched ?? 0}/${dr.total ?? 0} · Dyn ${ddyn.ref_added >= 0 ? "+" : ""}${ddyn.ref_added ?? 0} vs ${ddyn.cand_added >= 0 ? "+" : ""}${ddyn.cand_added ?? 0}${
                   (dr.mutated_quests || []).length ? ` · Quests ${dr.mutated_quests.length}` : ""
                 }
               </span>
             </div>
             ${
               deltaRows
                 ? `<div class="table-wrap" style="max-height:220px;overflow:auto;">
                      <table class="state-table">
                        <thead><tr><th>Mutated Record</th><th>Cat</th><th>Flags (Retail / vib)</th><th>Size</th><th>Status</th></tr></thead>
                        <tbody>${deltaRows}</tbody>
                      </table>
                    </div>`
                 : `<div class="muted" style="font-size:11.5px;">No static record mutations vs seed save.</div>`
             }
           </div>`
        : "";

      return `
        <div class="save-cp-card">
          <div class="toolbar" style="justify-content:space-between;">
            <div class="toolbar" style="gap:8px;flex-wrap:wrap;">
              <strong class="mono" style="font-size:14px;">Save Checkpoint: ${esc(sc.checkpoint)}.ess</strong>
              <span class="mono" style="font-size:15px;font-weight:700;color:${pctColorVar(sc.save_match_pct)};">${Number(sc.save_match_pct).toFixed(2)}%</span>
              ${deltaBadgeHtml}
              ${badge(sc.discrete_failures === 0 ? "pass" : "fail", sc.discrete_failures === 0 ? "0 Discrete Failures" : `${sc.discrete_failures} Discrete Fail(s)`)}
            </div>
            <span class="mono muted" style="font-size:11.5px;">Retail ${(sc.ref_size_bytes / 1024).toFixed(1)} KB · viblivion ${(sc.cand_size_bytes / 1024).toFixed(1)} KB</span>
          </div>

          ${deltaBlockHtml}

          <div class="state-grid" style="margin-bottom:4px;">
            <div class="state-stat">
              <div class="state-stat-k">Canonical Globals</div>
              <div class="state-stat-v">${gl.matched}/${gl.total} (${gl.score_pct}%)</div>
              <div class="muted" style="font-size:11px;">FormID-resolved (iref order excluded)</div>
            </div>
            <div class="state-stat">
              <div class="state-stat-k">Static Change Records</div>
              <div class="state-stat-v">${rc.matched}/${rc.total} (${rc.score_pct}%)</div>
              <div class="muted" style="font-size:11px;">missing ${rc.missing_in_cand || 0} · extra ${rc.extra_in_cand || 0} · flag diffs ${rc.flag_diffs || 0}</div>
            </div>
            <div class="state-stat">
              <div class="state-stat-k">Dynamic Refs (0xFF…)</div>
              <div class="state-stat-v">${dyn.ref ?? 0} vs ${dyn.cand ?? 0}</div>
              <div class="muted" style="font-size:11px;">${dyn.matched ? "Exact count match" : "Count mismatch"}</div>
            </div>
            <div class="state-stat">
              <div class="state-stat-k">Categories</div>
              <div class="state-stat-v" style="font-size:12px;">${esc(catEntries || "—")}</div>
            </div>
          </div>

          <div class="table-wrap">
            <table class="state-table">
              <thead><tr><th>Core Save Invariant</th><th>Retail</th><th>viblivion</th><th>Delta</th><th>Status</th></tr></thead>
              <tbody>${coreRows}</tbody>
            </table>
          </div>

          ${
            playerRows
              ? `<div class="table-wrap">
                   <table class="state-table">
                     <thead><tr><th>Player Record</th><th>Change Flags (Retail / viblivion)</th><th>Payload Size</th><th>Status</th></tr></thead>
                     <tbody>${playerRows}</tbody>
                   </table>
                 </div>`
              : ""
          }

          ${
            globalDiffRows
              ? `<div class="table-wrap">
                   <table class="state-table">
                     <thead><tr><th>Global Diffs</th><th>Retail</th><th>viblivion</th><th>Delta</th><th>Class</th></tr></thead>
                     <tbody>${globalDiffRows}</tbody>
                   </table>
                 </div>`
              : ""
          }
        </div>`;
    })
    .join("<div style='height:10px;'></div>");
}

function renderSubsystemSectionHtml(subsys) {
  if (!subsys) return "";
  const ri = subsys.renderer_info || {};
  const au = subsys.audio_and_stats || {};
  const sr = subsys.stability_rhi || {};

  const srRows = (sr.checks || [])
    .map(
      (c) => `
      <tr>
        <td class="mono">${esc(c.name)}</td>
        <td class="mono muted">${esc(c.detail)}</td>
        <td>${badge(c.passed ? "pass" : "fail", c.passed ? "PASS" : "FAIL")}</td>
      </tr>`
    )
    .join("");

  const auCnt = au.counters || {};
  const auText = au.available
    ? `created ${auCnt.created} · loadfail ${auCnt.loadfail} · played ${auCnt.played} · playfail ${auCnt.playfail} · voices ${auCnt.voices} · music ${auCnt.music} · musicfail ${auCnt.musicfail} · backenderr ${auCnt.backenderr}`
    : "No audio summary line in Harness.log";

  const statsText = (au.player_stats || []).length
    ? (au.player_stats || [])
        .map((ps) => `run=${ps.run_speed}, walk=${ps.walk_speed}, magicEff=${ps.magic_effectiveness}`)
        .join(" | ")
    : "None recorded";

  const conLines = au.console_output || [];
  const conHtml = conLines.length
    ? `<details style="margin-top:6px;">
         <summary class="mono muted" style="font-size:11.5px;cursor:pointer;">Console Output (${conLines.length} lines)</summary>
         <pre class="mono" style="font-size:11px;max-height:160px;overflow:auto;margin:6px 0 0;white-space:pre-wrap;">${esc(conLines.join("\n"))}</pre>
       </details>`
    : "";

  return `
    <div class="grid-2">
      <div class="scope-box">
        <div class="scope-box-title">
          <span>Stability &amp; Vulkan RHI Health</span>
          <span class="mono" style="color:${pctColorVar(sr.match_pct)};font-weight:700;">${fmtPct(sr.match_pct)}</span>
        </div>
        <div class="table-wrap">
          <table class="state-table">
            <thead><tr><th>Check</th><th>Detail</th><th>Status</th></tr></thead>
            <tbody>${srRows}</tbody>
          </table>
        </div>
        ${
          sr.rhi_summary?.gpu
            ? `<div class="mono muted" style="font-size:11px;">${esc(sr.rhi_summary.gpu)} · ${esc(sr.rhi_summary.swapchain || "")}</div>`
            : ""
        }
      </div>

      <div class="scope-box">
        <div class="scope-box-title">
          <span>RendererInfo &amp; Audio Subsystems</span>
          <span class="mono">${ri.comparable ? `Caps ${ri.matched_keys}/${ri.total_keys}` : "No RendererInfo"}</span>
        </div>
        <div class="mono" style="font-size:12px;"><strong>Audio:</strong> ${esc(auText)}</div>
        <div class="mono muted" style="font-size:12px;"><strong>LogPlayerStats:</strong> ${esc(statsText)}</div>
        ${
          (ri.diffs || []).length
            ? `<div class="mono" style="color:var(--coral);font-size:12px;">RendererInfo diffs: ${esc(JSON.stringify(ri.diffs))}</div>`
            : `<div class="mono" style="color:var(--emerald);font-size:12px;">All ${ri.total_keys || 0} comparable shader/render capabilities match Retail (${esc((ri.excluded_keys || []).join(", "))} excluded).</div>`
        }
        ${conHtml}
      </div>
    </div>`;
}

export async function renderCompare(root) {
  clearListeners();
  const { params } = parseHash();
  const qBase = Number(params.get("baseline")) || 0;
  const qCand = Number(params.get("candidate")) || 0;
  const qFrame = Number(params.get("frame")) || 0;
  const cmpQs = new URLSearchParams({ limit: "150" });
  if (qBase && qCand) {
    cmpQs.set("include_baseline", String(qBase));
    cmpQs.set("include_candidate", String(qCand));
  }
  const payload = await apiGet(`/api/comparisons?${cmpQs.toString()}`);
  const running = payload.running || [];
  const comparisons = payload.comparisons || [];
  viewState.running = running;
  viewState.comparisons = comparisons;

  if (!comparisons.length) {
    viewState.activeItem = null;
    root.innerHTML = `
      <div class="compare-shell">
        ${
          running.length
            ? `<section class="card compare-controls">
                 <div class="card-header">
                   <div class="card-title">Running &amp; Queued Scenario Comparisons</div>
                   <a class="btn btn-sm btn-primary" href="#live">Open Live Queue &rarr;</a>
                 </div>
                 <div class="cmp-live-banner">${renderLiveBannerHtml(running)}</div>
               </section>`
            : ""
        }
        <div class="card">
          <div class="card-header"><div class="card-title">Retail vs viblivion Comparison Inspector</div></div>
          <div class="empty-state">
            <p><strong>No completed Retail vs viblivion scenario comparisons yet.</strong></p>
            <p>Launch a live A/B test in <a href="#scenarios">Scenarios</a> or <a href="#live">Live Queue</a> to generate paired captures.</p>
          </div>
        </div>
      </div>`;
    return;
  }

  const { item: activeItem, fellBack } = resolveComparisonSelection(comparisons, params);
  viewState.activeItem = activeItem;
  viewState.baseId = activeItem.retail_run_id;
  viewState.candId = activeItem.viblivion_run_id;
  if (fellBack) {
    showToast("Requested comparison unavailable; showing latest comparison.", "info");
  }

  let cmp = null;
  try {
    cmp = await apiGet(
      `/api/compare?baseline_run_id=${viewState.baseId}&candidate_run_id=${viewState.candId}`
    );
  } catch (err) {
    showToast(err.message || "Failed to load comparison details", "fail");
    cmp = null;
  }
  viewState.cmpData = cmp;
  const shots = cmp?.shots || [];
  if (qFrame) {
    const fIdx = shots.findIndex((s) => Number(s.frame) === qFrame);
    if (fIdx >= 0) {
      viewState.shotIndex = fIdx;
      viewState.boxIndex = -1;
    }
  }
  if (viewState.shotIndex >= shots.length) viewState.shotIndex = 0;

  const modes = [
    [1, "1: Retail | viblivion"],
    [2, "2: Retail"],
    [3, "3: viblivion"],
    [4, "4: DIFF ×4"],
    [5, "5: BLINK"],
    [6, "6: WIPE"],
    [7, "7: OVERLAY"],
  ];

  const distinctScenarios = Array.from(
    new Set([
      ...running.map((r) => r.scenario_name),
      ...comparisons.map((c) => c.scenario_name),
    ])
  ).sort();

  const scenarioChipsHtml =
    distinctScenarios.length > 1
      ? `<div class="chip-row" id="cmp-scenario-chips">
           <button type="button" class="chip ${viewState.pickerScenario === "" ? "active" : ""}" data-sc="">
             All Scenarios (${comparisons.length})
           </button>
           ${distinctScenarios
             .map(
               (sc) =>
                 `<button type="button" class="chip ${viewState.pickerScenario === sc ? "active" : ""}" data-sc="${esc(sc)}">${esc(sc)}</button>`
             )
             .join("")}
         </div>`
      : "";

  const shotSelectOptions = shots
    .map((s, idx) => {
      const m = s.metrics;
      const summary = m
        ? `${Number(m.comparable_visual_match_pct ?? m.ssim * 100).toFixed(1)}% (Scene ${Number(m.scene_match_pct ?? 0).toFixed(1)}% · HUD ${Number(m.hud_match_pct ?? 100).toFixed(1)}%) · ${m.frame_verdict || s.effective_status}`
        : `missing side · ${s.effective_status}`;
      return `<option value="${idx}" ${idx === viewState.shotIndex ? "selected" : ""}>f${String(
        s.frame
      ).padStart(5, "0")} — ${summary}</option>`;
    })
    .join("");

  const railHtml = shots
    .map((s, idx) => {
      const m = s.metrics;
      const thumbSha = s.cand_sha256 || s.ref_sha256;
      const fv = m?.frame_verdict || s.effective_status || "muted";
      const normStatus = String(fv).toLowerCase();
      const pctStr = m ? `${Number(m.comparable_visual_match_pct ?? m.ssim * 100).toFixed(1)}%` : "—";
      return `
        <button class="shot-card ${idx === viewState.shotIndex ? "active" : ""}" data-sidx="${idx}" title="Frame ${s.frame} · ${pctStr} (${fv})">
          ${
            thumbSha
              ? `<img class="shot-card-thumb" src="/api/artifacts/${esc(thumbSha)}" alt="f${s.frame}" loading="lazy">`
              : `<div class="shot-card-thumb"></div>`
          }
          <div class="shot-card-meta">
            <span class="shot-card-frame">f${s.frame}</span>
            <span class="shot-card-ssim" style="color:${pctColorVar(m?.comparable_visual_match_pct)};font-weight:700;">${pctStr}</span>
          </div>
          <div class="shot-card-bar status-${esc(normStatus)}"></div>
        </button>`;
    })
    .join("");

  const buildLbl = activeItem.viblivion_run?.build_label || "viblivion";
  const topHeadline = cmp?.scorecard?.headline_pct ?? activeItem.headline_pct;
  const topVerdict = cmp?.scorecard?.verdict_label || activeItem.verdict_label || activeItem.overall_status;

  root.innerHTML = `
    <div class="compare-shell">
      <section class="card compare-controls">
        <div class="cmp-header-bar">
          <div class="toolbar" style="gap:10px;">
            <button
              type="button"
              id="cmp-picker-toggle"
              class="cmp-picker-trigger"
              aria-expanded="${viewState.pickerOpen ? "true" : "false"}"
              aria-controls="cmp-picker-panel"
            ></button>

            <div class="cmp-engine-pair" title="Locked side assignment: Retail is always Left and viblivion is always Right">
              <span class="cmp-engine-chip cmp-engine-left">
                <span class="cmp-side-tag">LEFT</span>
                Retail 32-bit #${activeItem.retail_run_id}
              </span>
              ${
                activeItem.retail_oracle_stale
                  ? `<span class="badge badge-warn" title="Retail baseline captured before latest oracle settings">Stale Oracle</span>`
                  : ""
              }
              <span class="cmp-vs">vs</span>
              <span class="cmp-engine-chip cmp-engine-right">
                <span class="cmp-side-tag">RIGHT</span>
                viblivion 64-bit #${activeItem.viblivion_run_id} (${esc(buildLbl)})
              </span>
            </div>
          </div>

          <div class="toolbar" style="margin-left:auto;">
            ${
              topHeadline !== null && topHeadline !== undefined
                ? `<span class="mono" style="font-size:15px;font-weight:800;color:${pctColorVar(topHeadline)};">${Number(topHeadline).toFixed(1)}%</span>`
                : ""
            }
            ${badge(activeItem.undiffed ? "queued" : topVerdict, activeItem.undiffed ? "UNDIFFED" : topVerdict)}
            <button id="cmp-rerun-live" class="btn btn-sm btn-primary" title="Launch real Retail &amp; viblivion binaries for this scenario">
              &#9654; Re-run Scenario Live
            </button>
          </div>
        </div>

        <div id="cmp-older-slot">${renderOlderNoticeHtml(activeItem, comparisons)}</div>
        <div id="cmp-live-banner" class="cmp-live-banner">${renderLiveBannerHtml(running)}</div>

        <div id="cmp-picker-panel" class="cmp-picker-panel ${viewState.pickerOpen ? "" : "hidden"}">
          <div class="cmp-picker-toolbar">
            <input
              id="cmp-picker-search"
              class="input"
              type="search"
              placeholder="Filter comparisons by scenario, build, or run #..."
              value="${esc(viewState.pickerQuery)}"
              style="min-width:260px;flex:1 1 260px;max-width:440px;"
            >
            ${scenarioChipsHtml}
          </div>
          <div id="cmp-picker-groups"></div>
        </div>

        <div class="compare-action-bar">
          <div class="segmented" role="tablist" aria-label="Comparison view mode">
            ${modes
              .map(
                ([id, lbl]) =>
                  `<button type="button" class="cmp-mode ${viewState.mode === id ? "active" : ""}" data-mode="${id}">${lbl}</button>`
              )
              .join("")}
          </div>

          <div class="toolbar">
            <label class="muted ${viewState.mode === 5 ? "" : "hidden"}" id="blink-ctl">Blink <input id="blink-ms" type="range" min="120" max="1200" step="40" value="${viewState.blinkMs}"> <span id="blink-ms-val" class="mono">${viewState.blinkMs}ms</span></label>
            <label class="muted ${viewState.mode === 6 ? "" : "hidden"}" id="wipe-ctl">Wipe <input id="wipe-pct" type="range" min="0" max="100" value="${viewState.wipePct}"> <span id="wipe-pct-val" class="mono">${viewState.wipePct}%</span></label>
            <label class="muted ${viewState.mode === 7 ? "" : "hidden"}" id="overlay-ctl">Alpha <input id="overlay-alpha" type="range" min="0" max="100" value="${Math.round(viewState.overlayAlpha * 100)}"> <span id="overlay-alpha-val" class="mono">${Math.round(viewState.overlayAlpha * 100)}%</span></label>

            <label class="exempt-toggle" title="Toggle dashed cyan overlays showing audited non-comparable regions">
              <input type="checkbox" id="cmp-show-exempt" ${viewState.showExempt ? "checked" : ""}>
              Show Exempt Regions
            </label>
            <button id="cmp-next-box" class="btn btn-sm" title="Highlight next diff box (N)">Next Box (N)</button>
            <div class="segmented" aria-label="Zoom controls">
              <button type="button" id="zoom-out" title="Zoom out (Ctrl+Wheel down)">&minus;</button>
              <button type="button" id="zoom-fit" title="Reset zoom &amp; pan (0)"><span id="zoom-readout" class="mono">Fit (100%)</span></button>
              <button type="button" id="zoom-in" title="Zoom in (Ctrl+Wheel up)">+</button>
            </div>
          </div>
        </div>
      </section>

      ${renderScorecardSectionHtml(cmp)}

      <section class="card compare-controls">
        <div class="shot-nav-bar">
          <div class="shot-nav-group">
            <button id="shot-prev" class="btn btn-sm" ${shots.length <= 1 ? "disabled" : ""}>&#9664; Prev</button>
            <select id="shot-select" class="select mono" aria-label="Select capture frame">
              ${shotSelectOptions || `<option>No shots</option>`}
            </select>
            <button id="shot-next" class="btn btn-sm" ${shots.length <= 1 ? "disabled" : ""}>Next &#9654;</button>
            <span id="shot-pos" class="mono muted" style="font-size:12px;">${
              shots.length ? `${viewState.shotIndex + 1} / ${shots.length}` : "0 / 0"
            }</span>
          </div>

          <div class="shot-nav-group">
            <div id="cmp-metrics-strip" class="compare-metrics-strip"></div>
            <button id="cmp-classify-btn" class="btn btn-sm btn-primary" ${
              shots[viewState.shotIndex]?.signature_id ? "" : "disabled"
            }>Classify Finding</button>
          </div>
        </div>

        <div class="shot-rail" id="shot-rail">
          ${railHtml || `<span class="muted">No captured screenshots in this comparison.</span>`}
        </div>

        <div class="compare-stage-wrap" id="cmp-stage-wrap">
          <div class="compare-stage ${viewState.mode === 1 ? "side-by-side" : "single-pane"}" id="cmp-stage">
            <div class="pane" id="pane-primary">
              <div class="pane-label">
                <span id="label-primary">LEFT &middot; RETAIL 32-BIT</span>
                <span id="res-primary"></span>
              </div>
              <div class="pane-canvas-box">
                <canvas id="canvas-primary" class="shot-canvas"></canvas>
              </div>
            </div>
            <div class="pane ${viewState.mode === 1 ? "" : "hidden"}" id="pane-secondary">
              <div class="pane-label">
                <span id="label-secondary">RIGHT &middot; VIBLIVION 64-BIT</span>
                <span id="res-secondary"></span>
              </div>
              <div class="pane-canvas-box">
                <canvas id="canvas-secondary" class="shot-canvas"></canvas>
              </div>
            </div>
          </div>
        </div>

        <div class="pixel-hud" id="pixel-hud">
          <span>Hover image for dual Retail / viblivion RGB telemetry</span>
          <span class="muted" style="margin-left:auto;">Scroll page normally &middot; Ctrl+Wheel to zoom &middot; &larr;/&rarr; frames &middot; 1-7 modes</span>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div class="card-title">Semantic Game-State Track Comparison</div>
          <span class="mono muted" style="font-size:12px;">
            ${cmp?.state_comparison?.comparable ? `Aligned on ${esc(cmp.state_comparison.aligned_by)}` : ""}
          </span>
        </div>
        ${renderSemanticState(cmp?.state_comparison)}
      </section>

      <section class="card">
        <div class="card-header">
          <div class="card-title">Save-State (.ess) Memory Comparison</div>
          <span class="mono muted" style="font-size:12px;">
            ${(cmp?.save_comparisons || []).length} checkpoint(s)
          </span>
        </div>
        ${renderSaveComparisonsHtml(cmp?.save_comparisons)}
      </section>

      <section class="card">
        <div class="card-header">
          <div class="card-title">Config, Audio &amp; Vulkan RHI Subsystems</div>
        </div>
        ${renderSubsystemSectionHtml(cmp?.subsystem_checks)}
      </section>
    </div>`;

  updateTriggerSummary();
  renderPickerGroupsHtml();
  wireOlderJumpHandler();

  document.getElementById("cmp-recompute-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    btn.textContent = "Recomputing...";
    try {
      await apiPost(`/api/comparisons/${viewState.baseId}/${viewState.candId}/recompute`, {});
      showToast("Scorecard recomputed and persisted to Ledger", "ok");
      await renderCompare(root);
    } catch (err) {
      showToast(err.message || "Recompute failed", "fail");
      btn.disabled = false;
      btn.textContent = "\u21BB Recompute Scorecard";
    }
  });

  document.getElementById("cmp-show-exempt")?.addEventListener("change", (e) => {
    viewState.showExempt = Boolean(e.target.checked);
    drawActiveShot();
  });

  document.getElementById("cmp-picker-toggle")?.addEventListener("click", () => {
    viewState.pickerOpen = !viewState.pickerOpen;
    document.getElementById("cmp-picker-panel")?.classList.toggle("hidden", !viewState.pickerOpen);
    updateTriggerSummary();
    if (viewState.pickerOpen) {
      renderPickerGroupsHtml();
    }
  });

  document.getElementById("cmp-picker-search")?.addEventListener("input", (e) => {
    viewState.pickerQuery = e.target.value;
    renderPickerGroupsHtml();
  });

  document.querySelectorAll("#cmp-scenario-chips .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      viewState.pickerScenario = chip.dataset.sc || "";
      document.querySelectorAll("#cmp-scenario-chips .chip").forEach((c) => {
        c.classList.toggle("active", (c.dataset.sc || "") === viewState.pickerScenario);
      });
      renderPickerGroupsHtml();
    });
  });

  document.getElementById("cmp-rerun-live")?.addEventListener("click", async (e) => {
    const scenarioName = activeItem.scenario_name;
    if (!scenarioName) return;
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const res = await apiPost("/api/jobs", {
        kind: "scenario_ab_test",
        payload: { scenario: scenarioName, refresh_retail: false },
        priority: 75,
      });
      showToast(`Started live A/B test #${res.job_id} for ${scenarioName}`, "ok", {
        label: "Watch Live \u2192",
        href: "#live",
      });
      patchCompareLive("job_queued", { job_id: res.job_id, scenario: scenarioName });
    } finally {
      setTimeout(() => {
        btn.disabled = false;
      }, 1500);
    }
  });

  root.querySelectorAll(".cmp-mode").forEach((b) =>
    b.addEventListener("click", () => setMode(Number(b.dataset.mode)))
  );

  const selectEl = document.getElementById("shot-select");
  selectEl?.addEventListener("change", (e) => switchShot(Number(e.target.value)));
  document.getElementById("shot-prev")?.addEventListener("click", () => {
    if (viewState.shotIndex > 0) switchShot(viewState.shotIndex - 1);
  });
  document.getElementById("shot-next")?.addEventListener("click", () => {
    if (viewState.shotIndex < shots.length - 1) switchShot(viewState.shotIndex + 1);
  });
  root.querySelectorAll(".shot-card").forEach((b) =>
    b.addEventListener("click", () => switchShot(Number(b.dataset.sidx)))
  );

  document.getElementById("zoom-out")?.addEventListener("click", () => applyZoom(viewState.zoom / 1.25));
  document.getElementById("zoom-in")?.addEventListener("click", () => applyZoom(viewState.zoom * 1.25));
  document.getElementById("zoom-fit")?.addEventListener("click", () => resetZoom());
  document.getElementById("cmp-next-box")?.addEventListener("click", () => jumpNextBox());
  document.getElementById("blink-ms")?.addEventListener("input", (e) => {
    viewState.blinkMs = Number(e.target.value);
    const v = document.getElementById("blink-ms-val");
    if (v) v.textContent = `${viewState.blinkMs}ms`;
    restartBlink();
  });
  document.getElementById("wipe-pct")?.addEventListener("input", (e) => {
    viewState.wipePct = Number(e.target.value);
    const v = document.getElementById("wipe-pct-val");
    if (v) v.textContent = `${viewState.wipePct}%`;
    drawActiveShot();
  });
  document.getElementById("overlay-alpha")?.addEventListener("input", (e) => {
    viewState.overlayAlpha = Number(e.target.value) / 100.0;
    const v = document.getElementById("overlay-alpha-val");
    if (v) v.textContent = `${Math.round(viewState.overlayAlpha * 100)}%`;
    drawActiveShot();
  });
  document.getElementById("cmp-classify-btn")?.addEventListener("click", () => openClassifyModal(root));

  updateShotChrome();
  bindCanvasEvents();
  await loadActiveShotImages(shots[viewState.shotIndex]);

  viewState.keyHandler = (ev) => {
    if (!document.getElementById("cmp-stage")) {
      clearListeners();
      return;
    }
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    if (ev.key >= "1" && ev.key <= "7") {
      setMode(Number(ev.key));
    } else if (ev.key.toLowerCase() === "n") {
      jumpNextBox();
    } else if (ev.key === "ArrowRight" && viewState.shotIndex < shots.length - 1) {
      ev.preventDefault();
      switchShot(viewState.shotIndex + 1);
    } else if (ev.key === "ArrowLeft" && viewState.shotIndex > 0) {
      ev.preventDefault();
      switchShot(viewState.shotIndex - 1);
    } else if (ev.key === "0") {
      resetZoom();
    } else if (ev.key === "+" || ev.key === "=") {
      applyZoom(viewState.zoom * 1.25);
    } else if (ev.key === "-") {
      applyZoom(viewState.zoom / 1.25);
    }
  };
  window.addEventListener("keydown", viewState.keyHandler);
}

function setMode(nextMode) {
  viewState.mode = nextMode;
  document.querySelectorAll(".cmp-mode").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.mode) === nextMode);
  });
  document.getElementById("blink-ctl")?.classList.toggle("hidden", nextMode !== 5);
  document.getElementById("wipe-ctl")?.classList.toggle("hidden", nextMode !== 6);
  document.getElementById("overlay-ctl")?.classList.toggle("hidden", nextMode !== 7);

  const stage = document.getElementById("cmp-stage");
  const p2 = document.getElementById("pane-secondary");
  if (stage) {
    stage.classList.toggle("side-by-side", nextMode === 1);
    stage.classList.toggle("single-pane", nextMode !== 1);
  }
  if (p2) p2.classList.toggle("hidden", nextMode !== 1);

  restartBlink();
  drawActiveShot();
}

async function switchShot(nextIdx) {
  const shots = viewState.cmpData?.shots || [];
  if (!shots.length || nextIdx < 0 || nextIdx >= shots.length) return;
  viewState.shotIndex = nextIdx;
  viewState.boxIndex = -1;
  updateShotChrome();
  const activeCard = document.querySelector(`.shot-card[data-sidx="${nextIdx}"]`);
  activeCard?.scrollIntoView({ inline: "nearest", block: "nearest" });
  await loadActiveShotImages(shots[nextIdx]);
}

function updateShotChrome() {
  const shots = viewState.cmpData?.shots || [];
  const shot = shots[viewState.shotIndex];

  document.querySelectorAll(".shot-card").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.sidx) === viewState.shotIndex);
  });
  const sel = document.getElementById("shot-select");
  if (sel) sel.value = String(viewState.shotIndex);
  const posEl = document.getElementById("shot-pos");
  if (posEl) posEl.textContent = shots.length ? `${viewState.shotIndex + 1} / ${shots.length}` : "0 / 0";
  const prevBtn = document.getElementById("shot-prev");
  const nextBtn = document.getElementById("shot-next");
  if (prevBtn) prevBtn.disabled = viewState.shotIndex <= 0;
  if (nextBtn) nextBtn.disabled = viewState.shotIndex >= shots.length - 1;

  const strip = document.getElementById("cmp-metrics-strip");
  if (strip) {
    if (!shot) {
      strip.innerHTML = "";
    } else if (!shot.metrics) {
      strip.innerHTML = `${badge(shot.effective_status)} <span class="metric-pill"><span class="metric-pill-k">Frame</span>f${shot.frame} (single side)</span>`;
    } else {
      const m = shot.metrics;
      const verdict = m.frame_verdict || shot.effective_status;
      const compPct = m.comparable_visual_match_pct ?? m.ssim * 100;
      const shiftHtml =
        m.shift_compensated_match_pct !== null && m.shift_compensated_match_pct !== undefined
          ? `<span class="metric-pill" title="Best match after camera/timing offset dx=${m.shift_best_dx} dy=${m.shift_best_dy}"><span class="metric-pill-k">Shift (${m.shift_best_dx >= 0 ? "+" : ""}${m.shift_best_dx}px)</span>${Number(m.shift_compensated_match_pct).toFixed(1)}%</span>`
          : "";
      const exHtml =
        Number(m.exempt_area_pct || 0) > 0
          ? `<span class="metric-pill" style="border-color:rgba(56,189,248,0.4);"><span class="metric-pill-k">Exempt</span>${Number(m.exempt_area_pct).toFixed(2)}%</span>`
          : "";
      strip.innerHTML = `
        ${badge(verdict)}
        <span class="metric-pill"><span class="metric-pill-k">Match</span><strong style="color:${pctColorVar(compPct)};">${Number(compPct).toFixed(1)}%</strong></span>
        <span class="metric-pill"><span class="metric-pill-k">Scene</span>${Number(m.scene_match_pct ?? 0).toFixed(1)}%</span>
        <span class="metric-pill"><span class="metric-pill-k">HUD</span><span style="color:${pctColorVar(m.hud_match_pct)};">${Number(m.hud_match_pct ?? 100).toFixed(1)}%</span></span>
        ${shiftHtml}
        <span class="metric-pill"><span class="metric-pill-k">Tile RMSE</span>${Number(m.tile_max_rmse ?? 0).toFixed(2)}</span>
        <span class="metric-pill"><span class="metric-pill-k">Boxes</span>${(m.diff_boxes || []).length}</span>
        ${exHtml}
        <span class="metric-pill"><span class="metric-pill-k">Ledger</span>${badge(shot.effective_status)}</span>
      `;
    }
  }

  const clsBtn = document.getElementById("cmp-classify-btn");
  if (clsBtn) clsBtn.disabled = !shot?.signature_id;
}

async function loadActiveShotImages(shot) {
  if (!shot) {
    viewState.imgA = null;
    viewState.imgB = null;
    viewState.imgDiff = null;
    viewState.readCtxA = null;
    viewState.readCtxB = null;
    drawActiveShot();
    return;
  }
  const [imA, imB, imDiff] = await Promise.all([
    loadImageObj(shot.ref_sha256),
    loadImageObj(shot.cand_sha256),
    loadImageObj(shot.diff_sha256),
  ]);
  viewState.imgA = imA;
  viewState.imgB = imB;
  viewState.imgDiff = imDiff;
  viewState.readCtxA = buildSampler(imA);
  viewState.readCtxB = buildSampler(imB);
  restartBlink();
  drawActiveShot();
}

function clampPan(w, h) {
  if (viewState.zoom <= 1.0) {
    viewState.panX = 0;
    viewState.panY = 0;
    return;
  }
  const minPanX = w * (1.0 - viewState.zoom);
  const minPanY = h * (1.0 - viewState.zoom);
  viewState.panX = Math.min(0, Math.max(minPanX, viewState.panX));
  viewState.panY = Math.min(0, Math.max(minPanY, viewState.panY));
}

function applyZoom(nextZoom, pivotX = null, pivotY = null) {
  const base = viewState.imgA || viewState.imgB;
  const w = base?.naturalWidth || 640;
  const h = base?.naturalHeight || 480;
  const oldZoom = viewState.zoom;
  const clamped = Math.max(1.0, Math.min(8.0, nextZoom));
  if (clamped <= 1.01) {
    resetZoom();
    return;
  }
  if (pivotX !== null && pivotY !== null) {
    const imgX = (pivotX - viewState.panX) / oldZoom;
    const imgY = (pivotY - viewState.panY) / oldZoom;
    viewState.panX = pivotX - imgX * clamped;
    viewState.panY = pivotY - imgY * clamped;
  } else {
    const cx = w / 2;
    const cy = h / 2;
    const imgX = (cx - viewState.panX) / oldZoom;
    const imgY = (cy - viewState.panY) / oldZoom;
    viewState.panX = cx - imgX * clamped;
    viewState.panY = cy - imgY * clamped;
  }
  viewState.zoom = clamped;
  clampPan(w, h);
  drawActiveShot();
}

function resetZoom() {
  viewState.zoom = 1.0;
  viewState.panX = 0;
  viewState.panY = 0;
  drawActiveShot();
}

function restartBlink() {
  if (viewState.blinkTimer) {
    clearInterval(viewState.blinkTimer);
    viewState.blinkTimer = null;
  }
  if (viewState.mode === 5) {
    viewState.blinkTimer = setInterval(() => {
      if (!document.getElementById("cmp-stage")) {
        clearListeners();
        return;
      }
      viewState.blinkOnA = !viewState.blinkOnA;
      drawActiveShot();
    }, viewState.blinkMs);
  }
}

function jumpNextBox() {
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  const boxes = shot?.metrics?.diff_boxes || [];
  if (!boxes.length) {
    showToast("No differing bounding boxes in this shot.", "info");
    return;
  }
  viewState.boxIndex = (viewState.boxIndex + 1) % boxes.length;
  drawActiveShot();
}

function updatePaneLabels(w, h) {
  const base = viewState.cmpData?.baseline_run;
  const cand = viewState.cmpData?.candidate_run;
  const baseId = base?.id ?? viewState.baseId;
  const candId = cand?.id ?? viewState.candId;
  const buildLbl = viewState.activeItem?.viblivion_run?.build_label || "viblivion";
  const lbl1 = document.getElementById("label-primary");
  const lbl2 = document.getElementById("label-secondary");
  const res1 = document.getElementById("res-primary");
  const res2 = document.getElementById("res-secondary");

  const retailHeader = `LEFT \u00b7 RETAIL 32-BIT (#${baseId})`;
  const vibHeader = `RIGHT \u00b7 VIBLIVION 64-BIT (#${candId} \u00b7 ${buildLbl})`;
  const modeNames = {
    1: retailHeader,
    2: retailHeader,
    3: vibHeader,
    4: `DIFF \u00d74 AMPLIFIED (Retail #${baseId} vs viblivion #${candId})`,
    5: viewState.blinkOnA ? `BLINK \u00b7 RETAIL (#${baseId})` : `BLINK \u00b7 VIBLIVION (#${candId})`,
    6: `WIPE \u00b7 ${viewState.wipePct}% (Retail #${baseId} | viblivion #${candId})`,
    7: `OVERLAY \u00b7 ${Math.round(viewState.overlayAlpha * 100)}%`,
  };
  if (lbl1) lbl1.textContent = modeNames[viewState.mode] || "VIEW";
  if (lbl2) lbl2.textContent = vibHeader;
  const resText = `${w}\u00d7${h}`;
  if (res1) res1.textContent = resText;
  if (res2) res2.textContent = resText;

  const zReadout = document.getElementById("zoom-readout");
  if (zReadout) {
    const pct = Math.round(viewState.zoom * 100);
    zReadout.textContent = viewState.zoom <= 1.01 ? "Fit (100%)" : `${pct}%`;
  }
}

function drawActiveShot() {
  const c1 = document.getElementById("canvas-primary");
  const c2 = document.getElementById("canvas-secondary");
  if (!c1 || !c2) return;
  const ref = viewState.imgA;
  const cand = viewState.imgB;
  const diff = viewState.imgDiff;
  const base = ref || cand;
  if (!base) {
    c1.width = 640;
    c1.height = 360;
    const ctx = c1.getContext("2d");
    ctx.fillStyle = "#050912";
    ctx.fillRect(0, 0, c1.width, c1.height);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "13px sans-serif";
    ctx.fillText("No captured image for this frame", 20, 32);
    return;
  }

  const w = base.naturalWidth || 640;
  const h = base.naturalHeight || 480;
  clampPan(w, h);
  updatePaneLabels(w, h);

  const isZoomed = viewState.zoom > 1.01;
  c1.classList.toggle("zoomed", isZoomed);
  c2.classList.toggle("zoomed", isZoomed);

  c1.width = w;
  c1.height = h;
  const ctx1 = c1.getContext("2d");
  ctx1.save();
  ctx1.clearRect(0, 0, w, h);
  ctx1.translate(viewState.panX, viewState.panY);
  ctx1.scale(viewState.zoom, viewState.zoom);

  if (viewState.mode === 1) {
    if (ref) ctx1.drawImage(ref, 0, 0);
    c2.width = w;
    c2.height = h;
    const ctx2 = c2.getContext("2d");
    ctx2.save();
    ctx2.clearRect(0, 0, w, h);
    ctx2.translate(viewState.panX, viewState.panY);
    ctx2.scale(viewState.zoom, viewState.zoom);
    if (cand) ctx2.drawImage(cand, 0, 0);
    drawHighlightBox(ctx2);
    ctx2.restore();
  } else {
    if (viewState.mode === 2 && ref) ctx1.drawImage(ref, 0, 0);
    else if (viewState.mode === 3 && cand) ctx1.drawImage(cand, 0, 0);
    else if (viewState.mode === 4 && diff) ctx1.drawImage(diff, 0, 0);
    else if (viewState.mode === 5) {
      const pic = viewState.blinkOnA ? ref || cand : cand || ref;
      if (pic) ctx1.drawImage(pic, 0, 0);
    } else if (viewState.mode === 6) {
      if (cand) ctx1.drawImage(cand, 0, 0);
      if (ref) {
        const splitX = Math.round((w * viewState.wipePct) / 100);
        ctx1.save();
        ctx1.beginPath();
        ctx1.rect(0, 0, splitX, h);
        ctx1.clip();
        ctx1.drawImage(ref, 0, 0);
        ctx1.restore();
        ctx1.strokeStyle = "#38bdf8";
        ctx1.lineWidth = Math.max(1.5, 2 / viewState.zoom);
        ctx1.beginPath();
        ctx1.moveTo(splitX, 0);
        ctx1.lineTo(splitX, h);
        ctx1.stroke();
      }
    } else if (viewState.mode === 7) {
      if (ref) ctx1.drawImage(ref, 0, 0);
      if (cand) {
        ctx1.globalAlpha = viewState.overlayAlpha;
        ctx1.drawImage(cand, 0, 0);
        ctx1.globalAlpha = 1.0;
      }
    }
  }
  drawHighlightBox(ctx1);
  ctx1.restore();
}

function drawExemptBoxes(ctx) {
  if (!viewState.showExempt) return;
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  const exList = shot?.metrics?.applied_exemptions || [];
  if (!exList.length) return;
  ctx.save();
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = Math.max(1.25, 1.5 / viewState.zoom);
  ctx.setLineDash([4, 3]);
  ctx.font = "10px monospace";
  ctx.fillStyle = "rgba(56, 189, 248, 0.9)";
  for (const ex of exList) {
    ctx.strokeRect(ex.x, ex.y, ex.w, ex.h);
    ctx.fillText("EXEMPT", ex.x + 2, Math.max(10, ex.y - 3));
  }
  ctx.restore();
}

function drawHighlightBox(ctx) {
  drawExemptBoxes(ctx);
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  const boxes = shot?.metrics?.diff_boxes || [];
  if (viewState.boxIndex < 0 || viewState.boxIndex >= boxes.length) return;
  const b = boxes[viewState.boxIndex];
  ctx.save();
  ctx.strokeStyle = "#f59e0b";
  ctx.lineWidth = Math.max(1.5, 2 / viewState.zoom);
  ctx.setLineDash([5, 3]);
  ctx.strokeRect(b.x, b.y, b.w, b.h);
  ctx.restore();
}

function bindCanvasEvents() {
  const c1 = document.getElementById("canvas-primary");
  const c2 = document.getElementById("canvas-secondary");
  const hud = document.getElementById("pixel-hud");
  if (!c1 || !c2 || !hud) return;

  let dragging = false;
  let lastX = 0;
  let lastY = 0;

  viewState.mouseUpHandler = () => {
    dragging = false;
    c1.classList.remove("dragging");
    c2.classList.remove("dragging");
  };
  window.addEventListener("mouseup", viewState.mouseUpHandler);

  const wireCanvas = (canvas) => {
    canvas.onmousedown = (e) => {
      if (viewState.zoom <= 1.01) return;
      dragging = true;
      lastX = e.clientX;
      lastY = e.clientY;
      canvas.classList.add("dragging");
    };

    canvas.onmousemove = (e) => {
      const rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;

      if (dragging && viewState.zoom > 1.01) {
        const dx = ((e.clientX - lastX) * canvas.width) / rect.width;
        const dy = ((e.clientY - lastY) * canvas.height) / rect.height;
        viewState.panX += dx;
        viewState.panY += dy;
        lastX = e.clientX;
        lastY = e.clientY;
        drawActiveShot();
      }

      const canvasX = ((e.clientX - rect.left) * canvas.width) / rect.width;
      const canvasY = ((e.clientY - rect.top) * canvas.height) / rect.height;
      const imgX = Math.max(
        0,
        Math.min(canvas.width - 1, Math.floor((canvasX - viewState.panX) / viewState.zoom))
      );
      const imgY = Math.max(
        0,
        Math.min(canvas.height - 1, Math.floor((canvasY - viewState.panY) / viewState.zoom))
      );

      const rgbA = readPixel(viewState.readCtxA, imgX, imgY);
      const rgbB = readPixel(viewState.readCtxB, imgX, imgY);
      const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
      const m = shot?.metrics;

      const swatchA = rgbA
        ? `<span class="rgb-swatch" style="background:rgb(${rgbA.join(",")});"></span>Retail=(${rgbA.join(",")})`
        : "Retail=\u2014";
      const swatchB = rgbB
        ? `<span class="rgb-swatch" style="background:rgb(${rgbB.join(",")});"></span>viblivion=(${rgbB.join(",")})`
        : "viblivion=\u2014";
      const deltaStr =
        rgbA && rgbB
          ? `\u0394RGB=(${Math.abs(rgbA[0] - rgbB[0])},${Math.abs(rgbA[1] - rgbB[1])},${Math.abs(rgbA[2] - rgbB[2])})`
          : "";

      hud.innerHTML = `
        <span>xy=(${imgX}, ${imgY})</span>
        <span>${swatchA}</span>
        <span>${swatchB}</span>
        ${deltaStr ? `<span>${deltaStr}</span>` : ""}
        <span>Zoom=${Math.round(viewState.zoom * 100)}%</span>
        ${m ? `<span>SSIM=${m.ssim.toFixed(4)}</span>` : ""}
        <span class="muted" style="margin-left:auto;">Scroll page normally \u00b7 Ctrl+Wheel to zoom</span>
      `;
    };

    // CRITICAL: Plain wheel MUST scroll the page normally; zoom only with Ctrl or Alt modifier
    canvas.addEventListener(
      "wheel",
      (e) => {
        if (!(e.ctrlKey || e.altKey)) return;
        e.preventDefault();
        const rect = canvas.getBoundingClientRect();
        const cx = ((e.clientX - rect.left) * canvas.width) / Math.max(1, rect.width);
        const cy = ((e.clientY - rect.top) * canvas.height) / Math.max(1, rect.height);
        const factor = e.deltaY < 0 ? 1.2 : 1 / 1.2;
        applyZoom(viewState.zoom * factor, cx, cy);
      },
      { passive: false }
    );
  };

  wireCanvas(c1);
  wireCanvas(c2);
}

function openClassifyModal(root) {
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  if (!shot?.signature_id) return;
  const statuses = ["INTENTIONAL", "KNOWN_BUG", "MATCH", "NEW_DIFF", "REGRESSION"];
  openModal(`
    <div class="card-header">
      <div class="card-title">Classify Visual Finding \u2014 Frame f${shot.frame}</div>
      <button type="button" class="btn btn-sm btn-ghost" id="mdl-cancel-top">Close</button>
    </div>
    <div style="display:flex;flex-direction:column;gap:10px;">
      <div class="field-col">
        <label class="field-label" for="mdl-status">Classification</label>
        <select id="mdl-status" class="select">
          ${statuses
            .map((s) => `<option value="${s}" ${s === "INTENTIONAL" ? "selected" : ""}>${s}</option>`)
            .join("")}
        </select>
      </div>
      <div class="field-col">
        <label class="field-label" for="mdl-delta">Scoped Waiver Threshold (max_delta, optional)</label>
        <input id="mdl-delta" class="input mono" type="number" step="0.1" placeholder="Leave blank for none">
      </div>
      <div class="field-col">
        <label class="field-label" for="mdl-note">Note (cause / PR details)</label>
        <textarea id="mdl-note" class="textarea" rows="3" placeholder="e.g., 1-px HUD health/magicka/fatigue bar top-edge clip"></textarea>
      </div>
      <div class="field-col">
        <label class="field-label" for="mdl-pr">PR / Issue URL (optional)</label>
        <input id="mdl-pr" class="input mono" type="url" placeholder="https://github.com/...">
      </div>
      <div class="toolbar" style="justify-content:flex-end;margin-top:6px;">
        <button type="button" class="btn btn-ghost" id="mdl-cancel">Cancel</button>
        <button type="button" class="btn btn-primary" id="mdl-save">Save Classification</button>
      </div>
    </div>
  `);

  document.getElementById("mdl-cancel-top")?.addEventListener("click", closeModal);
  document.getElementById("mdl-cancel")?.addEventListener("click", closeModal);
  document.getElementById("mdl-save")?.addEventListener("click", async () => {
    const status = document.getElementById("mdl-status")?.value || "INTENTIONAL";
    const maxDeltaStr = document.getElementById("mdl-delta")?.value?.trim() || "";
    const note = document.getElementById("mdl-note")?.value?.trim() || "";
    const prUrl = document.getElementById("mdl-pr")?.value?.trim() || "";
    try {
      await apiPost(`/api/ledger/${shot.signature_id}/classify`, {
        status,
        max_delta: maxDeltaStr ? Number(maxDeltaStr) : null,
        note,
        pr_url: prUrl,
      });
      closeModal();
      showToast("Finding classification saved", "ok");
      await renderCompare(root);
    } catch (err) {
      showToast(err.message || "Failed to save classification", "fail");
    }
  });
}
