import {
  apiGet,
  apiPost,
  badge,
  closeModal,
  esc,
  openModal,
  parseHash,
  setHash,
  showToast,
} from "../api.js";

const viewState = {
  mode: 1, // 1: A|B, 2: A, 3: B, 4: DIFF x4, 5: BLINK, 6: WIPE, 7: OVERLAY
  shotIndex: 0,
  boxIndex: -1,
  zoom: 1.0,
  panX: 0,
  panY: 0,
  blinkOnA: true,
  blinkMs: 450,
  wipePct: 50,
  overlayAlpha: 0.5,
  blinkTimer: null,
  imgA: null,
  imgB: null,
  imgDiff: null,
  readCtxA: null,
  readCtxB: null,
  cmpData: null,
  runs: [],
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

function resolveDefaultPair(runs, qBase, qCand) {
  const byId = new Map(runs.map((r) => [r.id, r]));
  const findPartner = (run, wantEngine) => {
    if (!run) return null;
    return (
      runs.find(
        (x) =>
          x.id !== run.id &&
          x.scenario_name === run.scenario_name &&
          x.engine_kind === wantEngine &&
          x.status === "ok"
      ) ||
      runs.find(
        (x) => x.id !== run.id && x.scenario_name === run.scenario_name && x.engine_kind === wantEngine
      )
    );
  };

  if (qBase && qCand && byId.has(qBase) && byId.has(qCand)) {
    return [qBase, qCand];
  }
  if (qCand && byId.has(qCand)) {
    const cand = byId.get(qCand);
    if (cand.engine_kind === "retail") {
      const vib = findPartner(cand, "viblivion");
      return [cand.id, vib ? vib.id : cand.id];
    }
    const ret = findPartner(cand, "retail");
    return [ret ? ret.id : cand.id, cand.id];
  }
  if (qBase && byId.has(qBase)) {
    const base = byId.get(qBase);
    const vib = findPartner(base, base.engine_kind === "retail" ? "viblivion" : "retail");
    return [base.id, vib ? vib.id : base.id];
  }

  for (const r of runs) {
    if (r.engine_kind === "viblivion" && r.status === "ok") {
      const ret = findPartner(r, "retail");
      if (ret) return [ret.id, r.id];
    }
  }
  return [runs[1]?.id || runs[0]?.id || 0, runs[0]?.id || 0];
}

function renderSemanticState(stateCmp) {
  if (!stateCmp?.comparable) {
    const refN = stateCmp?.ref_count ?? 0;
    const candN = stateCmp?.cand_count ?? 0;
    return `
      <div class="empty-state" style="padding:20px;">
        Semantic state alignment unavailable for this pair
        <span class="mono">(ref samples: ${refN}, candidate samples: ${candN})</span>.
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
               <th>Ref / Cand Frame</th>
               <th>Cells (Ref / Cand)</th>
               <th>Ref Pos (X, Y, Z)</th>
               <th>Cand Pos (X, Y, Z)</th>
               <th>Pos Δ</th>
               <th>Yaw Ref / Cand</th>
               <th>Yaw Δ</th>
             </tr>
           </thead>
           <tbody>
             ${rows
               .map((row) => {
                 const rp = row.ref_pos.map((v) => v.toFixed(1)).join(", ");
                 const cp = row.cand_pos.map((v) => v.toFixed(1)).join(", ");
                 const gapStr = row.frame_gap === 0 ? "0" : `${row.frame_gap > 0 ? "+" : ""}${row.frame_gap}`;
                 const posCls = row.pos_drift > 1.0 ? "style='color:var(--amber)'" : "style='color:var(--emerald)'";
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
    : `<div style="margin-top:8px;">${badge("match", "NO STATE FINDINGS")}</div>`;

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
        <div class="muted" style="font-size:11px;">world entry ref f${stateCmp.ref_world_entry ?? "?"} · cand f${stateCmp.cand_world_entry ?? "?"}</div>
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

export async function renderCompare(root) {
  clearListeners();
  const { params } = parseHash();
  const runsResp = await apiGet("/api/runs?limit=200");
  const runs = runsResp.runs || [];
  viewState.runs = runs;

  if (runs.length === 0) {
    root.innerHTML = `
      <div class="card">
        <div class="card-header"><div class="card-title">Visual &amp; State Differential Inspector</div></div>
        <div class="empty-state">
          <p><strong>No captured runs available yet.</strong></p>
          <p>Queue a Retail Golden capture in <strong>Scenarios</strong> or <strong>Live Queue</strong>, then pick any two runs here.</p>
        </div>
      </div>`;
    return;
  }

  const [baseId, candId] = resolveDefaultPair(
    runs,
    Number(params.get("baseline")),
    Number(params.get("candidate"))
  );
  viewState.baseId = baseId;
  viewState.candId = candId;

  let cmp = null;
  if (baseId && candId) {
    try {
      cmp = await apiGet(`/api/compare?baseline_run_id=${baseId}&candidate_run_id=${candId}`);
    } catch {
      cmp = null;
    }
  }
  viewState.cmpData = cmp;
  const shots = cmp?.shots || [];
  if (viewState.shotIndex >= shots.length) viewState.shotIndex = 0;

  const runOptions = (selectedId) =>
    runs
      .map(
        (r) =>
          `<option value="${r.id}" ${r.id === selectedId ? "selected" : ""}>#${r.id} · ${esc(
            r.engine_kind
          )} · ${esc(r.scenario_name)} (${esc(r.status)})</option>`
      )
      .join("");

  const modes = [
    [1, "1: A | B"],
    [2, "2: A (Ref)"],
    [3, "3: B (Cand)"],
    [4, "4: DIFF ×4"],
    [5, "5: BLINK"],
    [6, "6: WIPE"],
    [7, "7: OVERLAY"],
  ];

  const shotSelectOptions = shots
    .map((s, idx) => {
      const m = s.metrics;
      const summary = m ? `SSIM ${m.ssim.toFixed(3)} · tile ${m.tile_max_rmse.toFixed(1)}` : "missing side";
      return `<option value="${idx}" ${idx === viewState.shotIndex ? "selected" : ""}>f${String(
        s.frame
      ).padStart(5, "0")} — ${summary} · ${s.effective_status}</option>`;
    })
    .join("");

  const railHtml = shots
    .map((s, idx) => {
      const m = s.metrics;
      const thumbSha = s.cand_sha256 || s.ref_sha256;
      const normStatus = String(s.effective_status || "muted").toLowerCase();
      return `
        <button class="shot-card ${idx === viewState.shotIndex ? "active" : ""}" data-sidx="${idx}" title="Frame ${s.frame} (${s.effective_status})">
          ${
            thumbSha
              ? `<img class="shot-card-thumb" src="/api/artifacts/${esc(thumbSha)}" alt="f${s.frame}" loading="lazy">`
              : `<div class="shot-card-thumb"></div>`
          }
          <div class="shot-card-meta">
            <span class="shot-card-frame">f${s.frame}</span>
            <span class="shot-card-ssim">${m ? m.ssim.toFixed(3) : "—"}</span>
          </div>
          <div class="shot-card-bar status-${esc(normStatus)}"></div>
        </button>`;
    })
    .join("");

  const pairTag = cmp
    ? `${badge(cmp.is_cross_engine ? "intentional" : "ok", cmp.is_cross_engine ? "CROSS-ENGINE" : "SAME-ENGINE")}
       <span class="pill-info" title="Inspects saved captures on disk; changing dropdowns never launches a game.">Saved Captures (Offline Inspector)</span>
       <span class="mono muted">${esc(cmp.candidate_run?.scenario_name || "")}</span>
       ${cmp.candidate_run?.scenario_name ? `<button id="cmp-rerun-live" class="btn btn-sm btn-primary" title="Launch real engines to re-run and re-diff this scenario">&#9654; Re-run Scenario Live</button>` : ""}`
    : "";

  root.innerHTML = `
    <div class="compare-shell">
      <section class="card compare-controls">
        <div class="run-pair-bar">
          <div class="field-col" style="flex:1 1 280px;">
            <label class="field-label" for="cmp-base">A · Baseline (Reference)</label>
            <select id="cmp-base" class="select mono">${runOptions(baseId)}</select>
          </div>
          <button id="cmp-swap" class="btn btn-sm" title="Swap Baseline & Candidate" style="margin-bottom:2px;">A ↔ B</button>
          <div class="field-col" style="flex:1 1 280px;">
            <label class="field-label" for="cmp-cand">B · Candidate (Test)</label>
            <select id="cmp-cand" class="select mono">${runOptions(candId)}</select>
          </div>
          <div class="toolbar" style="margin-left:auto;margin-bottom:4px;">${pairTag}</div>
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

            <button id="cmp-next-box" class="btn btn-sm" title="Highlight next diff box (N)">Next Box (N)</button>
            <div class="segmented" aria-label="Zoom controls">
              <button type="button" id="zoom-out" title="Zoom out (Ctrl+Wheel down)">−</button>
              <button type="button" id="zoom-fit" title="Reset zoom & pan (0)"><span id="zoom-readout" class="mono">Fit (100%)</span></button>
              <button type="button" id="zoom-in" title="Zoom in (Ctrl+Wheel up)">+</button>
            </div>
          </div>
        </div>
      </section>

      <section class="card compare-controls">
        <div class="shot-nav-bar">
          <div class="shot-nav-group">
            <button id="shot-prev" class="btn btn-sm" ${shots.length <= 1 ? "disabled" : ""}>◀ Prev</button>
            <select id="shot-select" class="select mono" aria-label="Select capture frame">
              ${shotSelectOptions || `<option>No shots</option>`}
            </select>
            <button id="shot-next" class="btn btn-sm" ${shots.length <= 1 ? "disabled" : ""}>Next ▶</button>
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
                <span id="label-primary">A · BASELINE</span>
                <span id="res-primary"></span>
              </div>
              <div class="pane-canvas-box">
                <canvas id="canvas-primary" class="shot-canvas"></canvas>
              </div>
            </div>
            <div class="pane ${viewState.mode === 1 ? "" : "hidden"}" id="pane-secondary">
              <div class="pane-label">
                <span id="label-secondary">B · CANDIDATE</span>
                <span id="res-secondary"></span>
              </div>
              <div class="pane-canvas-box">
                <canvas id="canvas-secondary" class="shot-canvas"></canvas>
              </div>
            </div>
          </div>
        </div>

        <div class="pixel-hud" id="pixel-hud">
          <span>Hover image for dual A/B RGB telemetry</span>
          <span class="muted" style="margin-left:auto;">Scroll page normally · Ctrl+Wheel to zoom · ←/→ frames · 1-7 modes</span>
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
    </div>`;

  // Wire run selectors
  document.getElementById("cmp-base")?.addEventListener("change", (e) => {
    setHash("compare", { baseline: e.target.value, candidate: candId });
  });
  document.getElementById("cmp-cand")?.addEventListener("change", (e) => {
    setHash("compare", { baseline: baseId, candidate: e.target.value });
  });
  document.getElementById("cmp-swap")?.addEventListener("click", () => {
    setHash("compare", { baseline: candId, candidate: baseId });
  });
  document.getElementById("cmp-rerun-live")?.addEventListener("click", async (e) => {
    const scenarioName = cmp?.candidate_run?.scenario_name;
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
        label: "Watch Live →",
        href: "#live",
      });
    } finally {
      setTimeout(() => {
        btn.disabled = false;
      }, 1500);
    }
  });

  // In-place mode switching without scroll reset
  root.querySelectorAll(".cmp-mode").forEach((b) =>
    b.addEventListener("click", () => setMode(Number(b.dataset.mode)))
  );

  // In-place capture switching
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

  // Zoom / Pan / Sliders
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
      strip.innerHTML = `
        ${badge(shot.effective_status)}
        <span class="metric-pill"><span class="metric-pill-k">SSIM</span>${Number(m.ssim ?? 0).toFixed(4)}</span>
        <span class="metric-pill"><span class="metric-pill-k">MAE</span>${Number(m.mean_abs_diff ?? 0).toFixed(2)}</span>
        <span class="metric-pill"><span class="metric-pill-k">Tile RMSE</span>${Number(m.tile_max_rmse ?? 0).toFixed(2)}</span>
        <span class="metric-pill"><span class="metric-pill-k">Boxes</span>${(m.diff_boxes || []).length}</span>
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
  const baseLbl = base ? `${base.engine_kind} #${base.id}` : "A";
  const candLbl = cand ? `${cand.engine_kind} #${cand.id}` : "B";
  const lbl1 = document.getElementById("label-primary");
  const lbl2 = document.getElementById("label-secondary");
  const res1 = document.getElementById("res-primary");
  const res2 = document.getElementById("res-secondary");

  const modeNames = {
    1: `A · BASELINE (${baseLbl})`,
    2: `A · BASELINE (${baseLbl})`,
    3: `B · CANDIDATE (${candLbl})`,
    4: `DIFF ×4 AMPLIFIED (${baseLbl} vs ${candLbl})`,
    5: viewState.blinkOnA ? `BLINK · A (${baseLbl})` : `BLINK · B (${candLbl})`,
    6: `WIPE · ${viewState.wipePct}% (${baseLbl} | ${candLbl})`,
    7: `OVERLAY · ${Math.round(viewState.overlayAlpha * 100)}%`,
  };
  if (lbl1) lbl1.textContent = modeNames[viewState.mode] || "VIEW";
  if (lbl2) lbl2.textContent = `B · CANDIDATE (${candLbl})`;
  const resText = `${w}×${h}`;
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

function drawHighlightBox(ctx) {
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
      const imgX = Math.max(0, Math.min(canvas.width - 1, Math.floor((canvasX - viewState.panX) / viewState.zoom)));
      const imgY = Math.max(0, Math.min(canvas.height - 1, Math.floor((canvasY - viewState.panY) / viewState.zoom)));

      const rgbA = readPixel(viewState.readCtxA, imgX, imgY);
      const rgbB = readPixel(viewState.readCtxB, imgX, imgY);
      const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
      const m = shot?.metrics;

      const swatchA = rgbA
        ? `<span class="rgb-swatch" style="background:rgb(${rgbA.join(",")});"></span>A=(${rgbA.join(",")})`
        : "A=—";
      const swatchB = rgbB
        ? `<span class="rgb-swatch" style="background:rgb(${rgbB.join(",")});"></span>B=(${rgbB.join(",")})`
        : "B=—";
      const deltaStr =
        rgbA && rgbB
          ? `ΔRGB=(${Math.abs(rgbA[0] - rgbB[0])},${Math.abs(rgbA[1] - rgbB[1])},${Math.abs(rgbA[2] - rgbB[2])})`
          : "";

      hud.innerHTML = `
        <span>xy=(${imgX}, ${imgY})</span>
        <span>${swatchA}</span>
        <span>${swatchB}</span>
        ${deltaStr ? `<span>${deltaStr}</span>` : ""}
        <span>Zoom=${Math.round(viewState.zoom * 100)}%</span>
        ${m ? `<span>SSIM=${m.ssim.toFixed(4)}</span>` : ""}
        <span class="muted" style="margin-left:auto;">Scroll page normally · Ctrl+Wheel to zoom</span>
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
      <div class="card-title">Classify Visual Finding — Frame f${shot.frame}</div>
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
        <textarea id="mdl-note" class="textarea" rows="3" placeholder="e.g., HairShader tint discrepancy or expected shader fix"></textarea>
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
