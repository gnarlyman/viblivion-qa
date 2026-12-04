import { apiGet, apiPost, badge, esc, parseHash, setHash, showToast } from "../api.js";

const viewState = {
  mode: 1, // 1: A|B, 2: A, 3: B, 4: DIFF x4, 5: BLINK, 6: WIPE, 7: OVERLAY
  shotIndex: 0,
  boxIndex: -1,
  zoom: 1.0,
  panX: 0,
  panY: 0,
  blinkOnA: true,
  blinkMs: 400,
  wipePct: 50,
  overlayAlpha: 0.5,
  blinkTimer: null,
  imgA: null,
  imgB: null,
  imgDiff: null,
  cmpData: null,
  keyHandler: null,
};

function clearTimersAndKeys() {
  if (viewState.blinkTimer) {
    clearInterval(viewState.blinkTimer);
    viewState.blinkTimer = null;
  }
  if (viewState.keyHandler) {
    window.removeEventListener("keydown", viewState.keyHandler);
    viewState.keyHandler = null;
  }
}

async function loadImageObj(sha) {
  if (!sha) return null;
  return new Promise((resolve) => {
    const im = new Image();
    im.crossOrigin = "anonymous";
    im.onload = () => resolve(im);
    im.onerror = () => resolve(null);
    im.src = `/api/artifacts/${sha}`;
  });
}

export async function renderCompare(root) {
  clearTimersAndKeys();
  const { params } = parseHash();
  const runsResp = await apiGet("/api/runs?limit=200");
  const runs = runsResp.runs || [];

  const baseId = Number(params.get("baseline")) || (runs[1]?.id || runs[0]?.id || 0);
  const candId = Number(params.get("candidate")) || (runs[0]?.id || 0);

  const runOptions = (selectedId) =>
    runs
      .map(
        (r) =>
          `<option value="${r.id}" ${r.id === selectedId ? "selected" : ""}>#${r.id} · ${esc(
            r.engine_kind
          )} · ${esc(r.scenario_name)} (${esc(r.status)})</option>`
      )
      .join("");

  if (runs.length === 0) {
    root.innerHTML = `
      <div class="card">
        <div class="card-header"><div class="card-title">Visual &amp; State Differential Inspector</div></div>
        <div class="empty-state">
          <p><strong>No captured runs available yet.</strong></p>
          <p>Queue a Retail Golden capture in <strong>Scenarios</strong> or <strong>Live Queue</strong>, then pick any two runs here to inspect pixels (A|B, DIFF x4, BLINK, WIPE, OVERLAY), bounding-box jumps (<code>N</code>), RGB crosshair values, and semantic state tracks.</p>
        </div>
      </div>`;
    return;
  }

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

  const modes = [
    [1, "1: A|B"],
    [2, "2: A (Ref)"],
    [3, "3: B (Cand)"],
    [4, "4: DIFF x4"],
    [5, "5: BLINK"],
    [6, "6: WIPE"],
    [7, "7: OVERLAY"],
  ];

  const filmstrip = shots
    .map((s, idx) => {
      const m = s.metrics;
      return `
        <button class="shot-pill ${idx === viewState.shotIndex ? "active" : ""}" data-sidx="${idx}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
            <span class="mono">f${s.frame}</span>
            ${badge(s.effective_status)}
          </div>
          <div class="mono muted" style="font-size:11px;margin-top:3px;">
            ${m ? `SSIM ${m.ssim.toFixed(3)} · tile ${m.tile_max_rmse.toFixed(1)}` : "single/missing"}
          </div>
        </button>`;
    })
    .join("");

  const stateCmp = cmp?.state_comparison;
  const stateHtml = stateCmp?.comparable
    ? `<div class="grid-4" style="margin-top:8px;">
         <div class="card"><div class="kpi-label">Aligned By</div><div class="mono">${esc(stateCmp.aligned_by)} (${stateCmp.shared_samples} samples)</div></div>
         <div class="card"><div class="kpi-label">Cell / Mode Mismatches</div><div class="mono">${stateCmp.metrics.cell_mismatches} / ${stateCmp.metrics.mode_mismatches}</div></div>
         <div class="card"><div class="kpi-label">Max Position Drift</div><div class="mono">${stateCmp.metrics.max_pos_drift} units</div></div>
         <div class="card"><div class="kpi-label">Max Yaw / Pitch Drift</div><div class="mono">${stateCmp.metrics.max_yaw_drift} / ${stateCmp.metrics.max_pitch_drift} rad</div></div>
       </div>`
    : `<div class="muted" style="font-size:12px;">Semantic state alignment unavailable for this pair (one or both runs have no state log yet).</div>`;

  root.innerHTML = `
    <div class="card">
      <div class="toolbar" style="justify-content:space-between;">
        <div class="toolbar">
          <label class="muted">A (Ref):</label>
          <select id="cmp-base" class="select">${runOptions(baseId)}</select>
          <button id="cmp-swap" class="btn btn-sm btn-ghost" title="Swap A and B">A↔B</button>
          <label class="muted">B (Cand):</label>
          <select id="cmp-cand" class="select">${runOptions(candId)}</select>
        </div>
        <div class="chip-row">
          ${modes
            .map(
              ([id, lbl]) =>
                `<button class="chip cmp-mode ${viewState.mode === id ? "active" : ""}" data-mode="${id}">${lbl}</button>`
            )
            .join("")}
        </div>
      </div>

      <div class="toolbar" style="margin-top:10px;justify-content:space-between;">
        <div class="toolbar">
          <button id="cmp-fit" class="btn btn-sm btn-ghost">Fit (0)</button>
          <button id="cmp-1to1" class="btn btn-sm btn-ghost">1:1</button>
          <button id="cmp-next-box" class="btn btn-sm">Next Diff Box (N)</button>
          <label class="muted ${viewState.mode === 5 ? "" : "hidden"}" id="blink-ctl">Blink ms <input id="blink-ms" type="range" min="120" max="1200" step="40" value="${viewState.blinkMs}"></label>
          <label class="muted ${viewState.mode === 6 ? "" : "hidden"}" id="wipe-ctl">Wipe % <input id="wipe-pct" type="range" min="0" max="100" value="${viewState.wipePct}"></label>
          <label class="muted ${viewState.mode === 7 ? "" : "hidden"}" id="overlay-ctl">Opacity <input id="overlay-alpha" type="range" min="0" max="100" value="${Math.round(viewState.overlayAlpha * 100)}"></label>
        </div>
        <button id="cmp-classify-btn" class="btn btn-sm btn-primary" ${shots[viewState.shotIndex]?.signature_id ? "" : "disabled"}>Classify Current Finding</button>
      </div>
    </div>

    <div class="card">
      <div class="filmstrip">${filmstrip || `<span class="muted">No shot frames in this comparison.</span>`}</div>
      <div class="compare-stage-wrap" id="cmp-stage" style="margin-top:10px;">
        <div class="compare-canvas-row" id="cmp-canvas-row">
          <canvas id="canvas-primary" class="shot-canvas"></canvas>
          <canvas id="canvas-secondary" class="shot-canvas hidden"></canvas>
        </div>
      </div>
      <div class="pixel-hud" id="pixel-hud" style="margin-top:10px;">
        <span>Hover image to inspect RGB</span>
      </div>
    </div>

    <div class="card">
      <div class="card-title">Semantic Game-State Track Comparison</div>
      ${stateHtml}
    </div>
  `;

  document.getElementById("cmp-base")?.addEventListener("change", (e) => {
    setHash("compare", { baseline: e.target.value, candidate: candId });
  });
  document.getElementById("cmp-cand")?.addEventListener("change", (e) => {
    setHash("compare", { baseline: baseId, candidate: e.target.value });
  });
  document.getElementById("cmp-swap")?.addEventListener("click", () => {
    setHash("compare", { baseline: candId, candidate: baseId });
  });
  root.querySelectorAll(".cmp-mode").forEach((b) =>
    b.addEventListener("click", () => {
      viewState.mode = Number(b.dataset.mode);
      renderCompare(root);
    })
  );
  root.querySelectorAll(".shot-pill").forEach((b) =>
    b.addEventListener("click", () => {
      viewState.shotIndex = Number(b.dataset.sidx);
      viewState.boxIndex = -1;
      renderCompare(root);
    })
  );

  document.getElementById("cmp-fit")?.addEventListener("click", () => {
    viewState.zoom = 1.0;
    viewState.panX = 0;
    viewState.panY = 0;
    drawActiveShot();
  });
  document.getElementById("cmp-1to1")?.addEventListener("click", () => {
    viewState.zoom = 1.0;
    viewState.panX = 0;
    viewState.panY = 0;
    drawActiveShot();
  });
  document.getElementById("cmp-next-box")?.addEventListener("click", () => jumpNextBox());
  document.getElementById("blink-ms")?.addEventListener("input", (e) => {
    viewState.blinkMs = Number(e.target.value);
    restartBlink();
  });
  document.getElementById("wipe-pct")?.addEventListener("input", (e) => {
    viewState.wipePct = Number(e.target.value);
    drawActiveShot();
  });
  document.getElementById("overlay-alpha")?.addEventListener("input", (e) => {
    viewState.overlayAlpha = Number(e.target.value) / 100.0;
    drawActiveShot();
  });
  document.getElementById("cmp-classify-btn")?.addEventListener("click", () => classifyActiveShot(root));

  await loadAndBindActiveShot(shots[viewState.shotIndex]);

  viewState.keyHandler = (ev) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    if (ev.key >= "1" && ev.key <= "7") {
      viewState.mode = Number(ev.key);
      renderCompare(root);
    } else if (ev.key.toLowerCase() === "n") {
      jumpNextBox();
    } else if (ev.key === "ArrowRight" && viewState.shotIndex < shots.length - 1) {
      viewState.shotIndex++;
      viewState.boxIndex = -1;
      renderCompare(root);
    } else if (ev.key === "ArrowLeft" && viewState.shotIndex > 0) {
      viewState.shotIndex--;
      viewState.boxIndex = -1;
      renderCompare(root);
    } else if (ev.key === "0") {
      viewState.zoom = 1.0;
      viewState.panX = 0;
      viewState.panY = 0;
      drawActiveShot();
    }
  };
  window.addEventListener("keydown", viewState.keyHandler);
}

async function loadAndBindActiveShot(shot) {
  if (!shot) return;
  const [imA, imB, imDiff] = await Promise.all([
    loadImageObj(shot.ref_sha256),
    loadImageObj(shot.cand_sha256),
    loadImageObj(shot.diff_sha256),
  ]);
  viewState.imgA = imA;
  viewState.imgB = imB;
  viewState.imgDiff = imDiff;
  bindCanvasEvents();
  restartBlink();
  drawActiveShot();
}

function restartBlink() {
  if (viewState.blinkTimer) clearInterval(viewState.blinkTimer);
  if (viewState.mode === 5) {
    viewState.blinkTimer = setInterval(() => {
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

function drawActiveShot() {
  const c1 = document.getElementById("canvas-primary");
  const c2 = document.getElementById("canvas-secondary");
  if (!c1 || !c2) return;
  const ref = viewState.imgA;
  const cand = viewState.imgB;
  const diff = viewState.imgDiff;
  const base = ref || cand;
  if (!base) return;

  const w = base.naturalWidth || 640;
  const h = base.naturalHeight || 480;
  c1.width = w;
  c1.height = h;
  const ctx1 = c1.getContext("2d");
  ctx1.save();
  ctx1.clearRect(0, 0, w, h);
  ctx1.translate(viewState.panX, viewState.panY);
  ctx1.scale(viewState.zoom, viewState.zoom);

  if (viewState.mode === 1) {
    if (ref) ctx1.drawImage(ref, 0, 0);
    c2.classList.remove("hidden");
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
    c2.classList.add("hidden");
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
        ctx1.lineWidth = 2;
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
  ctx.lineWidth = 2;
  ctx.setLineDash([5, 3]);
  ctx.strokeRect(b.x, b.y, b.w, b.h);
  ctx.restore();
}

function bindCanvasEvents() {
  const c1 = document.getElementById("canvas-primary");
  const hud = document.getElementById("pixel-hud");
  if (!c1 || !hud) return;

  let dragging = false;
  let lastX = 0;
  let lastY = 0;
  c1.onmousedown = (e) => {
    dragging = true;
    lastX = e.clientX;
    lastY = e.clientY;
  };
  window.onmouseup = () => {
    dragging = false;
  };
  c1.onmousemove = (e) => {
    if (dragging) {
      viewState.panX += e.clientX - lastX;
      viewState.panY += e.clientY - lastY;
      lastX = e.clientX;
      lastY = e.clientY;
      drawActiveShot();
    }
    const rect = c1.getBoundingClientRect();
    const x = Math.floor(((e.clientX - rect.left) * c1.width) / rect.width);
    const y = Math.floor(((e.clientY - rect.top) * c1.height) / rect.height);
    const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
    const m = shot?.metrics;
    const ctx = c1.getContext("2d");
    const px = ctx.getImageData(Math.max(0, Math.min(c1.width - 1, x)), Math.max(0, Math.min(c1.height - 1, y)), 1, 1).data;
    hud.innerHTML = `
      <span>xy=(${x}, ${y})</span>
      <span>RGB=(${px[0]}, ${px[1]}, ${px[2]})</span>
      <span>Zoom=${viewState.zoom.toFixed(2)}x</span>
      ${m ? `<span>SSIM=${m.ssim.toFixed(4)}</span><span>tile_max=${m.tile_max_rmse.toFixed(2)}</span><span>boxes=${m.diff_boxes.length}</span>` : ""}
    `;
  };
  c1.onwheel = (e) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.15 : 0.87;
    viewState.zoom = Math.max(0.5, Math.min(8.0, viewState.zoom * factor));
    drawActiveShot();
  };
}

async function classifyActiveShot(root) {
  const shot = viewState.cmpData?.shots?.[viewState.shotIndex];
  if (!shot?.signature_id) return;
  const status = prompt("Classification (MATCH | INTENTIONAL | KNOWN_BUG | NEW_DIFF | REGRESSION):", "INTENTIONAL");
  if (!status) return;
  const maxDeltaStr = prompt("Optional scoped max_delta threshold (leave empty for none):", "");
  const note = prompt("Note (why intentional or bug details):", "") || "";
  const prUrl = prompt("Optional PR / Issue URL:", "") || "";
  await apiPost(`/api/ledger/${shot.signature_id}/classify`, {
    status: status.trim().toUpperCase(),
    max_delta: maxDeltaStr ? Number(maxDeltaStr) : null,
    note,
    pr_url: prUrl,
  });
  showToast("Finding classification saved", "ok");
  renderCompare(root);
}
