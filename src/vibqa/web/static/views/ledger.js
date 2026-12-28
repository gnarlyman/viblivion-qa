/** Annotations: every parity check per comparison, with notes, waivers, and classifications. */
import {
  apiGet,
  badge,
  cmpHref,
  emptyState,
  enginePair,
  esc,
  fmtRelative,
  fmtTime,
  openCommentModal,
  pageHeader,
  parseHash,
  pctSpan,
  statusBar,
  tag,
  trackNumbers,
  verdictBadge,
} from "../api.js";

const ledState = {
  status: "", // "" | NEEDS_TRIAGE | REGRESSION | NEW_DIFF | KNOWN_BUG | INTENTIONAL | MATCH | NOTED
  scenario: "",
  recency: "latest", // latest | all
  expandedKeys: new Set(),
  initializedExpand: false,
  lastHashKey: "",
};

const STATUS_FILTERS = [
  ["", "All checks"],
  ["NEEDS_TRIAGE", "Unclassified + regressions"],
  ["NOTED", "Has note / PR"],
  ["REGRESSION", "Regression"],
  ["NEW_DIFF", "Unclassified"],
  ["KNOWN_BUG", "Known bug"],
  ["INTENTIONAL", "Intentional"],
  ["MATCH", "Match"],
];

const LAYER_NAMES = {
  visual: "Visual",
  save: "Save .ess",
  state: "State",
  config: "Config",
  audio: "Audio",
  stability: "Stability",
};

function matchesStatusFilter(obs, f) {
  if (!f) return true;
  if (f === "NEEDS_TRIAGE") return obs.effective_status === "NEW_DIFF" || obs.effective_status === "REGRESSION";
  if (f === "NOTED") return Boolean(obs.note || obs.pr_url);
  return obs.effective_status === f;
}

function obsRowsHtml(rows, c) {
  return rows
    .map((o) => {
      const checkLabel =
        o.layer === "visual" && o.frame !== null && o.frame !== undefined
          ? `Visual · f${o.frame}`
          : `${LAYER_NAMES[o.layer] || o.layer} · ${o.metric}${o.region_key && o.region_key !== "global" ? ` (${o.region_key})` : ""}`;
      const pctVal = o.match_pct ?? o.comparable_visual_match_pct ?? (o.ssim !== null && o.ssim !== undefined ? o.ssim * 100 : null);
      const detailText =
        o.summary_text ||
        (o.layer === "visual" ? `tile RMSE ${o.observed_value}` : `${o.metric} = ${o.observed_value}`);
      const href =
        o.frame !== null && o.frame !== undefined
          ? cmpHref(c.retail_run_id, c.viblivion_run_id, { frame: o.frame })
          : cmpHref(c.retail_run_id, c.viblivion_run_id);
      return `
        <tr>
          <td class="mono"><a href="${href}">${esc(checkLabel)}</a></td>
          <td>${badge(o.effective_status)}${o.layer === "visual" && o.frame_verdict ? ` ${badge(o.frame_verdict)}` : ""}</td>
          <td class="num">${pctSpan(pctVal)}</td>
          <td class="mono small wrap-cell">${esc(detailText)}</td>
          <td class="mono num">${o.max_delta ?? ""}</td>
          <td class="small wrap-cell">${o.pr_url ? `<a href="${esc(o.pr_url)}" target="_blank" rel="noreferrer">PR</a> ` : ""}${esc(o.note || "")}</td>
          <td class="row-actions"><button type="button" class="btn btn-sm btn-ghost btn-comment" data-cid="${esc(c.id)}" data-sig="${o.signature_id}">Comment</button></td>
        </tr>`;
    })
    .join("");
}

function comparisonCardHtml(c) {
  const isLatest = Boolean(c.is_latest_for_scenario);
  const isExpanded = ledState.expandedKeys.has(c.id);
  const counts = c.status_counts || {};
  const obs = (c.observations || []).filter((o) => matchesStatusFilter(o, ledState.status));
  const unmatched = obs.filter((o) => !o.matched);
  const matched = obs.filter((o) => o.matched);

  let body = "";
  if (isExpanded) {
    if (c.undiffed) {
      body = `<div class="ann-body">${emptyState("Pending diff", `<a href="${cmpHref(c.retail_run_id, c.viblivion_run_id)}">Open in Compare</a> to compute it.`)}</div>`;
    } else {
      const table = (rows) =>
        `<div class="table-wrap"><table class="data-table">
           <thead><tr><th>Check</th><th>Status</th><th class="num">Match</th><th>Detail</th><th class="num">Max Δ</th><th>Note</th><th></th></tr></thead>
           <tbody>${obsRowsHtml(rows, c)}</tbody></table></div>`;
      body = `
        <div class="ann-body">
          ${unmatched.length ? `<div class="ann-section-head is-diff">Differing · ${unmatched.length}</div>${table(unmatched)}` : ""}
          ${matched.length ? `<details class="disclosure"${unmatched.length ? "" : " open"}><summary>Matching · ${matched.length}</summary>${table(matched)}</details>` : ""}
          ${!unmatched.length && !matched.length ? `<div class="muted">No checks match this filter.</div>` : ""}
        </div>`;
    }
  }

  return `
    <article class="ann-card ${isLatest ? "" : "is-older"}">
      <button type="button" class="ann-head led-toggle-btn" data-cid="${esc(c.id)}" aria-expanded="${isExpanded}">
        <span class="ann-chevron">${isExpanded ? "▾" : "▸"}</span>
        <strong class="mono">${esc(c.scenario_name)}</strong>
        ${isLatest ? "" : tag(`older ${Number(c.age_rank || 0) + 1}/${c.scenario_total_comparisons || 1}`)}
        ${enginePair(c.retail_run_id, c.viblivion_run_id, c.viblivion_run?.build_label || "")}
        <span class="spacer"></span>
        ${pctSpan(c.headline_pct, { cls: "pct-lg" })}
        ${verdictBadge(c)}
        <span class="ann-counts mono">${c.matched_count}/${c.total_checks} match</span>
        <span class="ann-bar">${statusBar(counts, c.total_checks || null)}</span>
        <span class="muted small" title="${esc(fmtTime(c.compared_at))}">${esc(fmtRelative(c.compared_at))}</span>
      </button>
      ${isExpanded ? `<div class="ann-tracks">${trackNumbers(c)}<a class="btn btn-sm" href="${cmpHref(c.retail_run_id, c.viblivion_run_id)}">Open in Compare →</a></div>` : ""}
      ${body}
    </article>`;
}

export async function renderLedger(root) {
  const { params } = parseHash();
  const qSc = (params.get("scenario") || "").trim();
  const qBase = Number(params.get("baseline")) || 0;
  const qCand = Number(params.get("candidate")) || 0;
  const hashKey = `${qSc}|${qBase}|${qCand}`;
  if (hashKey !== ledState.lastHashKey) {
    ledState.lastHashKey = hashKey;
    if (qSc) ledState.scenario = qSc;
    if (qBase && qCand) {
      ledState.recency = "all";
      ledState.expandedKeys.add(`${qBase}_${qCand}`);
    }
  }

  const qs = new URLSearchParams({ include_observations: "true", compact: "true", limit: "100" });
  if (qBase && qCand) {
    qs.set("include_baseline", String(qBase));
    qs.set("include_candidate", String(qCand));
  }
  let data = await apiGet(`/api/comparisons?${qs.toString()}`);

  root.innerHTML = `
    ${pageHeader({
      title: "Annotations",
      subtitle: "Inspect every visual, state, save, and subsystem check across comparisons. Add notes, scoped waivers, or issue links on any check.",
    })}
    <section class="card toolbar-card">
      <div class="toolbar-row">
        <input id="led-scenario" class="input grow" type="search" placeholder="Filter scenario, build or run id…" value="${esc(ledState.scenario)}">
        <select id="led-status" class="select">
          ${STATUS_FILTERS.map(([v, l]) => `<option value="${v}" ${ledState.status === v ? "selected" : ""}>${esc(l)}</option>`).join("")}
        </select>
        <div class="segmented" id="led-recency">
          <button type="button" class="${ledState.recency === "latest" ? "active" : ""}" data-recency="latest">Latest per scenario</button>
          <button type="button" class="${ledState.recency === "all" ? "active" : ""}" data-recency="all">All history</button>
        </div>
      </div>
    </section>
    <section id="led-cards-host" class="ann-list"></section>`;

  const drawCards = () => {
    const host = document.getElementById("led-cards-host");
    if (!host) return;
    const needle = ledState.scenario.trim().toLowerCase();
    const list = (data.comparisons || []).filter((c) => {
      if (ledState.recency === "latest" && !c.is_latest_for_scenario) return false;
      if (needle) {
        const hay = `${c.scenario_name} ${c.viblivion_run?.build_label || ""} ${c.retail_run_id} ${c.viblivion_run_id}`.toLowerCase();
        if (!hay.includes(needle)) return false;
      }
      if (ledState.status) return (c.observations || []).some((o) => matchesStatusFilter(o, ledState.status));
      return true;
    });
    host.innerHTML = list.length ? list.map(comparisonCardHtml).join("") : emptyState("Nothing matches these filters.");

    host.querySelectorAll(".led-toggle-btn").forEach((btn) =>
      btn.addEventListener("click", (e) => {
        if (e.target.closest("a")) return;
        const cid = btn.dataset.cid;
        if (ledState.expandedKeys.has(cid)) ledState.expandedKeys.delete(cid);
        else ledState.expandedKeys.add(cid);
        drawCards();
      })
    );
    host.querySelectorAll(".btn-comment").forEach((btn) =>
      btn.addEventListener("click", () => {
        const c = (data.comparisons || []).find((x) => x.id === btn.dataset.cid);
        const o = (c?.observations || []).find((x) => x.signature_id === Number(btn.dataset.sig));
        if (!c || !o) return;
        openCommentModal({
          signatureId: o.signature_id,
          label: `${c.scenario_name} · ${o.metric} (${o.region_key})`,
          status: o.classification_status || o.effective_status || "",
          maxDelta: o.max_delta ?? "",
          note: o.note || "",
          prUrl: o.pr_url || "",
          onSaved: async () => {
            data = await apiGet(`/api/comparisons?${qs.toString()}`);
            drawCards();
          },
        });
      })
    );
  };

  if (!ledState.initializedExpand) {
    ledState.initializedExpand = true;
    for (const c of (data.comparisons || []).filter((x) => x.is_latest_for_scenario).slice(0, 2)) ledState.expandedKeys.add(c.id);
  }
  drawCards();

  document.getElementById("led-scenario")?.addEventListener("input", (e) => {
    ledState.scenario = e.target.value;
    drawCards();
  });
  document.getElementById("led-status")?.addEventListener("change", (e) => {
    ledState.status = e.target.value;
    drawCards();
  });
  document.querySelectorAll("#led-recency [data-recency]").forEach((btn) =>
    btn.addEventListener("click", () => {
      ledState.recency = btn.dataset.recency;
      document.querySelectorAll("#led-recency [data-recency]").forEach((b) => b.classList.toggle("active", b === btn));
      drawCards();
    })
  );
}
