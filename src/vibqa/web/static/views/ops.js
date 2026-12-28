/**
 * Multi-Team Operations Command Center (`#ops`) + Global Hybrid Slide-Over Chat Drawer.
 * Shares one normalized in-memory state across both surfaces so switching between the
 * docked right-hand drawer (on `#compare`, `#ai`, `#live`, etc.) and full-screen `#ops`
 * requires zero reload and preserves live streaming tokens, tool calls, and drafts.
 */

import { apiGet, apiPost, badge, esc, openModal, parseHash, tag } from "../api.js";
import { installMarkdownCopyHandler, renderMarkdown } from "../markdown.js";

const STATE = {
  overview: null,
  activeLeadId: localStorage.getItem("vibqa.ops.lead") || "agy-lead",
  messagesByLead: new Map(),
  draftByLead: new Map(),
  submitting: new Set(),
  leftTab: localStorage.getItem("vibqa.ops.ltab") || "pools",
  rightTab: localStorage.getItem("vibqa.ops.rtab") || "queues",
  drawerOpen: localStorage.getItem("vibqa.ops.drawer") === "1",
  attachContext: true,
  currentRouteTab: "overview",
  orderStatus: "hide-done",
  orderQueue: "",
  trackerQuery: "",
  trackerPrefix: "",
  trackerRows: null,
  selectedIssue: null,
  selectedWorker: null,
  pageRoot: null,
  rafScheduled: false,
  pendingMsgs: new Map(),
  scrollByLead: new Map(),
};

let programmaticScrollDepth = 0;

function getScrollState(leadId) {
  let st = STATE.scrollByLead.get(leadId);
  if (!st) {
    st = { scrollTop: 0, pinnedBottom: true };
    STATE.scrollByLead.set(leadId, st);
  }
  return st;
}

function applyTranscriptScroll(box, leadId, { forceBottom = false } = {}) {
  if (!box) return;
  const lid = leadId || box.dataset?.opsTranscript || STATE.activeLeadId;
  const st = getScrollState(lid);
  if (forceBottom) st.pinnedBottom = true;
  programmaticScrollDepth += 1;
  try {
    box.scrollTop = st.pinnedBottom ? box.scrollHeight : st.scrollTop;
    st.scrollTop = box.scrollTop;
  } finally {
    programmaticScrollDepth -= 1;
  }
}

const HARNESS_META = {
  agy: {
    label: "Antigravity",
    color: "info",
    models: [
      "Orchestrator (Carbon)",
      "Orchestrator (Neon)",
      "Gemini Carbon (High)",
      "Gemini Neon (High)",
      "Gemini Hydrogen (High)",
      "Gemini Helium (High)",
      "Claude Opus 5.5 (High)",
      "Claude Sonnet 5.5 (High)",
    ],
  },
  claude: { label: "Claude Code", color: "review", models: ["opus", "sonnet", "haiku"] },
  codex: { label: "Codex CLI", color: "success", models: ["gpt-6.3-astra", "gpt-6.1-sol"] },
};

function currentRouteContext() {
  const parsed = parseHash();
  const tab = parsed.tab || STATE.currentRouteTab || "overview";
  const params = parsed.params ? Object.fromEntries(parsed.params.entries()) : {};
  if (tab === "ops") return null;
  const labelParts = [`#${tab}`];
  for (const [k, v] of Object.entries(params)) {
    if (v) labelParts.push(`${k}=${v}`);
  }
  return {
    route: tab,
    hash: window.location.hash || `#${tab}`,
    params,
    label: labelParts.join(" · "),
  };
}

async function ensureOverview(refreshQuotas = false) {
  const url = refreshQuotas ? "/api/ops/overview?refresh_quotas=true" : "/api/ops/overview";
  STATE.overview = await apiGet(url);
  updateOpsNavBadges();
  return STATE.overview;
}

async function ensureLeadHistory(leadId) {
  const data = await apiGet(`/api/ops/chat/${encodeURIComponent(leadId)}`);
  // A delta can arrive while the history request is in flight.
  const history = new Map((data.messages || []).map(m => [m.id, m]));
  const newest = data.messages?.at(-1)?.id || 0;
  for (const msg of STATE.messagesByLead.get(leadId) || []) {
    if (msg.id > newest || history.get(msg.id)?.updated_at < msg.updated_at) history.set(msg.id, msg);
  }
  STATE.messagesByLead.set(leadId, [...history.values()]);
  if (STATE.overview && Array.isArray(STATE.overview.leads)) {
    const idx = STATE.overview.leads.findIndex((l) => l.lead_id === leadId);
    if (idx >= 0 && data.lead) STATE.overview.leads[idx] = { ...STATE.overview.leads[idx], ...data.lead };
  }
  return data;
}

function updateOpsNavBadges() {
  const ov = STATE.overview;
  if (!ov) return;
  const runningLeads = (ov.leads || []).filter((l) => l.status === "running").length;
  const openOrders = (ov.work_orders || []).filter((w) => w.status === "open" || w.status === "claimed").length;
  const navBadge = document.getElementById("nav-badge-ops");
  if (navBadge) {
    const total = runningLeads + openOrders;
    navBadge.textContent = String(total);
    navBadge.className = total > 0 ? `nav-count ${runningLeads ? "is-live" : ""}` : "nav-count hidden";
  }
  renderDrawerTogglePill();
}

function formatPctBar(pct, label, sub = "") {
  const n = typeof pct === "number" && Number.isFinite(pct) ? Math.max(0, Math.min(100, pct)) : null;
  const tone = n === null ? "muted" : n < 20 ? "bad" : n < 45 ? "warn" : "ok";
  return `
    <div class="ops-quota-row">
      <div class="ops-quota-head">
        <span class="ops-quota-name">${esc(label)}</span>
        <span class="mono small ${tone === "bad" ? "val-bad" : tone === "warn" ? "val-warn" : "val-ok"}">
          ${n !== null ? `${n.toFixed(0)}%` : esc(sub || "—")}
        </span>
      </div>
      ${n !== null ? `<div class="ops-bar"><div class="ops-bar-fill is-${tone}" style="width:${n}%"></div></div>` : ""}
      ${sub && n !== null ? `<div class="muted small ops-quota-sub">${esc(sub)}</div>` : ""}
    </div>`;
}

function renderQuotasBody(ov) {
  const pools = ov?.quotas?.pools || {};
  const cb = ov?.quotas?.circuit_breakers || {};
  const assign = cb.active_assignments || {};
  const dsBal = pools.deepseek_pi?.balance_usd;
  return `
    <div class="ops-section-head">
      <span class="small muted">5-Pool Limits &amp; Active Routing</span>
      <button type="button" class="btn btn-sm" data-ops-do="refresh-quotas" title="Poll live 5-pool limits">Refresh</button>
    </div>
    <div class="ops-quotas-list">
      ${formatPctBar(pools.gemini?.weekly_remaining_pct ?? null, "AGY Gemini (Weekly)", pools.gemini?.five_hour_remaining_pct != null ? `5h: ${pools.gemini.five_hour_remaining_pct.toFixed(0)}% left` : "")}
      ${formatPctBar(pools.agy_claude?.weekly_remaining_pct ?? null, "AGY 3P Claude", pools.agy_claude?.five_hour_remaining_pct != null ? `5h: ${pools.agy_claude.five_hour_remaining_pct.toFixed(0)}% left` : "")}
      ${formatPctBar(pools.codex_cli?.weekly_remaining_pct ?? null, "Codex CLI (Pro 7d)", "Primary QA/UI & Gate")}
      ${formatPctBar(pools.claude_cli?.weekly_remaining_pct ?? null, "Claude CLI (7d)", pools.claude_cli?.five_hour_remaining_pct != null ? `5h: ${pools.claude_cli.five_hour_remaining_pct.toFixed(0)}% left` : "")}
      <div class="ops-quota-row">
        <div class="ops-quota-head">
          <span class="ops-quota-name">DeepSeek Fallback</span>
          <span class="mono small val-ok">${typeof dsBal === "number" ? `$${dsBal.toFixed(2)}` : "ready"}</span>
        </div>
      </div>
    </div>
    <div class="ops-routing-box small">
      <div><span class="muted">Watchers:</span> <code>${esc(assign.session_watchers || "claude-sonnet")}</code></div>
      <div><span class="muted">QA/UI Builder:</span> <code>${esc(assign.qa_webui_builder || "Codex")}</code></div>
      <div><span class="muted">Planner:</span> <code>${esc(assign.rt_play_planner || "gpt-6.2-sol (low)")}</code></div>
      <div><span class="muted">PR Verifier:</span> <code>${esc(assign.pr_verifier || "AGY 3P Opus 5.5")}</code></div>
    </div>`;
}

function renderLeasesBody(ov) {
  const leases = ov?.leases || [];
  return `
    <div class="ops-lease-list" style="margin-top:0">
      ${leases.map((l) => `
        <div class="ops-lease-item ${l.status === "leased" ? "is-leased" : ""}">
          <div class="ops-lease-top">
            <span class="mono ops-slot-name">${esc(l.slot_name)}</span>
            ${badge(l.status === "leased" ? "running" : "ready", l.status === "leased" ? `leased · ${l.owner}` : "free")}
          </div>
          <div class="muted small">${esc(l.purpose)}</div>
          ${l.branch ? `<div class="small mono">branch: ${esc(l.branch)}</div>` : ""}
          ${(l.write_scope || []).length ? `<div class="small mono muted">scope: ${esc(l.write_scope.join(", "))}</div>` : ""}
          ${l.status === "leased" ? `<div class="ops-lease-actions"><button type="button" class="btn btn-sm" data-ops-do="release-slot" data-slot="${esc(l.slot_name)}">Force Release</button></div>` : ""}
        </div>`).join("")}
    </div>`;
}

function renderLeftPane(ov) {
  const ltab = STATE.leftTab === "worktrees" ? "worktrees" : "pools";
  const leases = ov?.leases || [];
  const leasedCount = leases.filter((l) => l.status === "leased").length;
  const body = ltab === "worktrees" ? renderLeasesBody(ov) : renderQuotasBody(ov);
  return `
    <section class="card ops-card ops-left-card">
      <div class="ops-subtabs is-2">
        <button type="button" class="ops-subtab ${ltab === "pools" ? "is-active" : ""}"
          data-ops-do="select-ltab" data-ltab="pools">Pools &amp; Routing</button>
        <button type="button" class="ops-subtab ${ltab === "worktrees" ? "is-active" : ""}"
          data-ops-do="select-ltab" data-ltab="worktrees">Worktrees (${leasedCount}/${leases.length})</button>
      </div>
      <div class="ops-left-body">${body}</div>
    </section>`;
}

function formatDurationSec(sec) {
  const s = Math.max(0, Math.floor(sec));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const rem = s % 60;
  if (m < 60) return `${m}m ${String(rem).padStart(2, "0")}s`;
  const h = Math.floor(m / 60);
  return `${h}h ${String(m % 60).padStart(2, "0")}m`;
}

function formatHeartbeatInner(createdIso, updatedIso, toolCount, lastTool) {
  const now = Date.now();
  const cMs = createdIso ? Date.parse(createdIso) : now;
  const uMs = updatedIso ? Date.parse(updatedIso) : cMs;
  const elapsedSec = Number.isFinite(cMs) ? (now - cMs) / 1000 : 0;
  const idleSec = Number.isFinite(uMs) ? (now - uMs) / 1000 : 0;
  const quiet = idleSec >= 90;
  const parts = [
    quiet ? "Long step running" : "Working",
    `${formatDurationSec(elapsedSec)} elapsed`,
    `last event ${formatDurationSec(idleSec)} ago`,
  ];
  if (toolCount > 0) parts.push(`${toolCount} tool step${toolCount === 1 ? "" : "s"}`);
  if (lastTool) parts.push(lastTool);
  return `
    <span class="ops-dot is-running ${quiet ? "is-quiet" : ""}"></span>
    <span class="mono small">${esc(parts.join(" · "))}</span>`;
}

function renderToolChip(t) {
  return `
    <div class="ops-tool-chip is-${esc(t.status || "done")}">
      <span class="mono small">${esc(t.name)}</span>
      ${t.args ? `<span class="muted small mono">${esc(t.args.slice(0, 90))}</span>` : ""}
      <span class="ops-tool-state small">${esc(t.status || "done")}</span>
    </div>`;
}

function deliveryBadge(m) {
  switch (m.delivery || m.status) {
    case "pending":
    case "sending": return badge("running", "Sending");
    case "delivered": return tag("Delivered", { tone: "success", title: "Accepted by the active session" });
    case "unconfirmed": return tag("Delivery unconfirmed", { tone: "danger", title: "Check before resending" });
    case "priority": return badge("queued", "Next after stop");
    case "queued": return badge("queued", "Queued");
    case "streaming": return badge("running", "Responding");
    case "done": return "";
    default: return badge(m.status, m.status);
  }
}

function emptySegment(m) {
  return m.role === "assistant" && m.status === "done" && !m.content && !m.thoughts && !m.tool_calls?.length;
}

function renderMessageInner(m, { thoughtsOpen = false, toolsFoldOpen = false } = {}) {
  const tools = Array.isArray(m.tool_calls) ? m.tool_calls : [];
  const ctx = m.context && Object.keys(m.context).length ? m.context : null;
  const peerFrom = ctx?.peer_from || "";
  const isStreaming = m.status === "streaming";
  const olderTools = tools.length > 5 ? tools.slice(0, -5) : [];
  const recentTools = tools.length > 5 ? tools.slice(-5) : tools;
  const lastToolObj = tools.length ? tools[tools.length - 1] : null;
  const lastToolLabel = lastToolObj
    ? `${lastToolObj.status === "running" ? "running " : ""}${lastToolObj.name}`
    : "";
  const authorLabel = peerFrom
    ? `Peer · ${peerFrom}`
    : m.role === "user"
      ? "You"
      : m.role === "system"
        ? "System"
        : "Lead Agent";

  return `
      <header class="ops-msg-head">
        <span class="ops-msg-author">${esc(authorLabel)}</span>
        <span class="muted small mono">${esc((m.created_at || "").slice(11, 19))}</span>
        ${deliveryBadge(m)}
      </header>
      ${ctx && !peerFrom ? `<div class="ops-ctx-badge small mono">Attached: ${esc(ctx.label || ctx.hash || JSON.stringify(ctx))}</div>` : ""}
      ${m.thoughts ? `
        <details class="ops-thoughts" ${thoughtsOpen ? "open" : ""}>
          <summary class="small muted">Reasoning / Thinking (${m.thoughts.length} chars)</summary>
          <pre class="ops-pre">${esc(m.thoughts)}</pre>
        </details>` : ""}
      ${tools.length ? `
        <div class="ops-tools">
          ${olderTools.length ? `
            <details class="ops-tools-fold" ${toolsFoldOpen ? "open" : ""}>
              <summary class="small muted mono">${olderTools.length} earlier tool step${olderTools.length === 1 ? "" : "s"} completed</summary>
              <div class="ops-tools-older">${olderTools.map(renderToolChip).join("")}</div>
            </details>` : ""}
          ${recentTools.map(renderToolChip).join("")}
        </div>` : ""}
      <div class="ops-msg-body">${m.content ? `<div class="ops-md">${renderMarkdown(m.content, { streaming: isStreaming })}</div>` : isStreaming ? `<span class="muted small">Thinking / running initial tools…</span>` : ""}</div>
      ${isStreaming ? `
        <footer class="ops-live-activity"
          data-ops-heartbeat
          data-created="${esc(m.created_at || "")}"
          data-updated="${esc(m.updated_at || m.created_at || "")}"
          data-tool-count="${tools.length}"
          data-last-tool="${esc(lastToolLabel)}">
          ${formatHeartbeatInner(m.created_at, m.updated_at || m.created_at, tools.length, lastToolLabel)}
        </footer>` : ""}`;
}

function renderMessageBubble(m) {
  if (emptySegment(m)) return "";
  const isStreaming = m.status === "streaming";
  const isPeer = Boolean(m.context?.peer_from);
  return `
    <article class="ops-msg is-${esc(m.role)} ${isPeer ? "is-peer" : ""} ${isStreaming ? "is-streaming" : ""}" data-msg-id="${m.id}">
      ${renderMessageInner(m)}
    </article>`;
}

function updateMessageElementInPlace(el, m) {
  if (emptySegment(m)) return el.remove();
  const isStreaming = m.status === "streaming";
  const isPeer = Boolean(m.context?.peer_from);
  const thoughtsOpen = Boolean(el.querySelector("details.ops-thoughts")?.open);
  const toolsFoldOpen = Boolean(el.querySelector("details.ops-tools-fold")?.open);
  const thoughtsPre = el.querySelector("details.ops-thoughts > pre.ops-pre");
  const thoughtsScroll = thoughtsPre ? thoughtsPre.scrollTop : 0;
  const openMdDetails = [];
  el.querySelectorAll(".ops-md details").forEach((d, idx) => {
    if (d.open) openMdDetails.push(idx);
  });

  el.className = `ops-msg is-${m.role} ${isPeer ? "is-peer" : ""} ${isStreaming ? "is-streaming" : ""}`;
  el.innerHTML = renderMessageInner(m, { thoughtsOpen, toolsFoldOpen });

  if (openMdDetails.length) {
    const nextDetails = el.querySelectorAll(".ops-md details");
    for (const idx of openMdDetails) {
      if (nextDetails[idx]) nextDetails[idx].open = true;
    }
  }
  if (thoughtsOpen && thoughtsScroll > 0) {
    const newPre = el.querySelector("details.ops-thoughts > pre.ops-pre");
    if (newPre) newPre.scrollTop = thoughtsScroll;
  }
}

function resolveActiveLead(ov) {
  const leads = ov?.leads || [];
  return leads.find((l) => l.lead_id === STATE.activeLeadId) || leads[0] || {
    lead_id: "agy-lead",
    title: "@agy-lead",
    role: "Engine, PR Stacks & Ops Desk",
    harness: "agy",
    model: "Gemini Carbon (High)",
    effort: "high",
    status: "idle",
  };
}

function renderChatTabsInner(leads, lead, compact) {
  return `
        ${leads.map((l) => {
          const active = l.lead_id === lead.lead_id;
          return `
            <button type="button" role="tab" aria-selected="${active}"
              class="ops-lead-tab ${active ? "is-active" : ""}"
              data-ops-do="select-lead" data-lead="${esc(l.lead_id)}">
              <span class="ops-dot is-${l.status === "running" ? "running" : "idle"}"></span>
              <span class="mono">${esc(l.title)}</span>
              ${l.status === "running" && !compact ? `<span class="ops-tab-working">working</span>` : ""}
              ${l.queued_count ? `<span class="count">${l.queued_count}</span>` : ""}
            </button>`;
        }).join("")}
        ${compact ? `
          <div class="spacer"></div>
          <button type="button" class="icon-btn" data-ops-do="expand-ops" title="Open full #ops Command Center">⤢</button>
          <button type="button" class="icon-btn" data-ops-do="close-drawer" title="Close drawer (Ctrl+.)">✕</button>
        ` : ""}`;
}

function renderChatLeadBarInner(ov, lead) {
  const meta = HARNESS_META[lead.harness] || HARNESS_META.agy;
  const bins = ov?.cli_binaries || {};
  const binReady = Boolean(bins[lead.harness]);
  const modelOpts = [...new Set([lead.model, ...meta.models])].filter(Boolean);
  return `
        <div>
          <strong>${esc(lead.role)}</strong>
          ${tag(meta.label, { tone: meta.color })}
          ${binReady ? "" : tag("CLI missing", { tone: "danger" })}
          ${lead.native_session_id ? `<span class="mono muted" title="Persistent session ID">${esc(lead.native_session_id.slice(0, 10))}…</span>` : `<span class="muted">fresh thread</span>`}
        </div>
        <div class="ops-lead-controls">
          <select class="ops-select" data-ops-field="model" aria-label="Lead model">
            ${modelOpts.map((m) => `<option value="${esc(m)}" ${m === lead.model ? "selected" : ""}>${esc(m)}</option>`).join("")}
          </select>
          <select class="ops-select" data-ops-field="effort" aria-label="Reasoning effort">
            ${["low", "medium", "high", "xhigh"].map((e) => `<option value="${e}" ${e === lead.effort ? "selected" : ""}>${e}</option>`).join("")}
          </select>
          ${lead.status === "running"
            ? `<button type="button" class="btn btn-sm text-danger" data-ops-do="interrupt-lead" data-lead="${esc(lead.lead_id)}" data-turn="${lead.active_turn_id}" title="Cancel the current task">Stop</button>`
            : `<button type="button" class="btn btn-sm" data-ops-do="reset-lead" data-lead="${esc(lead.lead_id)}" title="Start a clean session">New</button>`}
        </div>`;
}

function renderEmptyChat(lead) {
  const help = lead.harness === "agy"
    ? "While Antigravity is busy, Enter queues your message. Force send stops the current task."
    : "While the agent is busy, send a follow-up to the current task or queue a separate task for later.";
  return `<div class="ops-empty muted"><strong>${esc(lead.title)}</strong><p>${help}</p>
    <p class="small">Use <code>/ticket &lt;title&gt;</code> to create a work order.</p></div>`;
}

function renderSendActions(lead) {
  const busy = lead.status === "running";
  const agy = busy && lead.harness === "agy";
  const hint = agy ? "Enter queues. Force send stops this task."
    : busy ? "Enter sends to the active task." : "Enter to send.";
  return `
    <span class="small muted">${hint} Shift+Enter for a new line.</span>
    <div class="ops-send-buttons">
      ${agy ? `<button type="submit" value="force" class="btn text-danger" data-turn="${lead.active_turn_id}">Force send</button>` : ""}
      ${busy && !agy ? `<button type="submit" value="queue" class="btn">Queue for later</button>` : ""}
      <button type="submit" value="auto" class="btn btn-primary">${agy ? "Queue" : busy ? "Send now" : "Send"}</button>
    </div>`;
}

function patchChatShellInPlace(shell, ov, { compact = false } = {}) {
  const leads = ov?.leads || [];
  const lead = resolveActiveLead(ov);
  const tabsEl = shell.querySelector(".ops-lead-tabs");
  if (tabsEl) tabsEl.innerHTML = renderChatTabsInner(leads, lead, compact);

  const barEl = shell.querySelector(".ops-lead-bar");
  const active = document.activeElement;
  if (barEl && (!active || !barEl.contains(active))) {
    barEl.innerHTML = renderChatLeadBarInner(ov, lead);
  }

  const actions = shell.querySelector(".ops-send-actions");
  if (actions && actions.dataset.turn !== String(lead.active_turn_id || "")) {
    actions.dataset.turn = lead.active_turn_id || "";
    actions.innerHTML = renderSendActions(lead);
  }

  const box = shell.querySelector(".ops-transcript");
  if (box) {
    const msgs = STATE.messagesByLead.get(lead.lead_id) || [];
    syncTranscriptMessagesInPlace(box, lead.lead_id, msgs);
  }
}

function syncTranscriptMessagesInPlace(box, leadId, msgs) {
  const st = getScrollState(leadId);
  const savedTop = st.pinnedBottom ? box.scrollTop : st.scrollTop;
  programmaticScrollDepth += 1;
  try {
    if (!msgs.length) {
      if (!box.querySelector(".ops-empty")) {
        const lead = resolveActiveLead(STATE.overview);
        box.innerHTML = renderEmptyChat(lead);
      }
      return;
    }
    box.querySelector(".ops-empty")?.remove();
    const validIds = new Set(msgs.map((m) => String(m.id)));
    box.querySelectorAll("[data-msg-id]").forEach((node) => {
      if (!validIds.has(node.getAttribute("data-msg-id"))) node.remove();
    });
    for (const m of msgs) {
      const existing = box.querySelector(`[data-msg-id="${m.id}"]`);
      if (existing) {
        updateMessageElementInPlace(existing, m);
      } else {
        box.insertAdjacentHTML("beforeend", renderMessageBubble(m));
      }
    }
    box.scrollTop = st.pinnedBottom ? box.scrollHeight : savedTop;
    st.scrollTop = box.scrollTop;
  } finally {
    programmaticScrollDepth -= 1;
  }
}

function renderChatPane(ov, { compact = false } = {}) {
  const leads = ov?.leads || [];
  const lead = resolveActiveLead(ov);
  const msgs = STATE.messagesByLead.get(lead.lead_id) || [];
  const draft = STATE.draftByLead.get(lead.lead_id) || "";
  const routeCtx = compact ? currentRouteContext() : null;

  return `
    <div class="ops-chat-shell ${compact ? "is-compact" : ""}" data-chat-lead="${esc(lead.lead_id)}">
      <div class="ops-lead-tabs" role="tablist">
        ${renderChatTabsInner(leads, lead, compact)}
      </div>

      <div class="ops-lead-bar small">
        ${renderChatLeadBarInner(ov, lead)}
      </div>

      <div class="ops-transcript" data-ops-transcript="${esc(lead.lead_id)}">
        ${msgs.length
          ? msgs.map(renderMessageBubble).join("")
          : renderEmptyChat(lead)}
      </div>

      <form class="ops-composer" data-ops-form="${esc(lead.lead_id)}">
        ${routeCtx ? `
          <label class="ops-ctx-chip small">
            <input type="checkbox" data-ops-field="attach-ctx" ${STATE.attachContext ? "checked" : ""}>
            <span>Attach view context: <code class="mono">${esc(routeCtx.label)}</code></span>
          </label>` : ""}
        <div class="ops-composer-row">
          <textarea class="ops-input" rows="${compact ? 2 : 3}"
            placeholder="Message ${esc(lead.title)} or use /ticket to create a work order"
            aria-label="Message ${esc(lead.title)}"
            data-ops-input="${esc(lead.lead_id)}">${esc(draft)}</textarea>
        </div>
        <div class="ops-send-actions" data-turn="${lead.active_turn_id || ""}">${renderSendActions(lead)}</div>
        <div class="text-danger small" role="alert" hidden></div>
      </form>
    </div>`;
}

function queueResults(ov) {
  const all = ov?.work_orders || [];
  const orders = all.filter((w) =>
    (!STATE.orderQueue || w.queue === STATE.orderQueue) &&
    (STATE.orderStatus === "hide-done" ? w.status !== "done" : !STATE.orderStatus || w.status === STATE.orderStatus)
  );
  const incidents = ov?.incidents || [];
  const total = all.length;
  const count = orders.length === total ? String(total) : `${orders.length} of ${total}`;
  const html = `
      <div class="ops-list">
        ${orders.length ? orders.map((w) => `
          <div class="ops-item">
            <div class="ops-item-head">
              <span class="mono small">#${w.id}</span>
              ${badge(w.status === "claimed" ? "running" : w.status === "open" ? "queued" : w.status, w.status)}
              ${tag(w.queue.replace("queue:", ""), { tone: "info" })}
              ${w.issue_id ? tag(w.issue_id, { tone: "warning" }) : ""}
              ${w.hit_count > 1 ? `<span class="count">×${w.hit_count}</span>` : ""}
            </div>
            <div class="ops-item-title">${esc(w.title)}</div>
            ${w.summary ? `<div class="small muted">${esc(w.summary.slice(0, 180))}</div>` : ""}
            ${w.claimed_by ? `<div class="small mono muted">claimed by ${esc(w.claimed_by)}${w.claimed_slot ? ` (${esc(w.claimed_slot)})` : ""}</div>` : ""}
          </div>`).join("") : `<div class="muted small">${total ? "No work orders match these filters." : "No work orders queued yet."}</div>`}
      </div>
      <div class="ops-section-head" style="margin-top:12px">
        <span class="small muted">Unreviewed Raw Incidents — Noise Gate (${incidents.length})</span>
      </div>
      <div class="ops-list">
        ${incidents.length ? incidents.map((inc) => `
          <div class="ops-item">
            <div class="ops-item-head">
              ${tag(inc.source, { tone: "review" })}
              ${tag(inc.kind, { tone: inc.severity === "high" ? "danger" : "warning" })}
              ${inc.hit_count > 1 ? `<span class="count">×${inc.hit_count}</span>` : ""}
            </div>
            <div class="small">${esc(inc.summary)}</div>
            <div class="ops-lease-actions">
              <button type="button" class="btn btn-sm" data-ops-do="dismiss-inc" data-inc="${inc.id}">Dismiss</button>
            </div>
          </div>`).join("") : `<div class="muted small">0 unreviewed watchdog / planner incidents.</div>`}
      </div>`;
  return { count, html };
}

function updateQueueResults(pane, ov) {
  const { count, html } = queueResults(ov);
  pane.querySelector("[data-order-count]").textContent = count;
  pane.querySelector("[data-queue-results]").innerHTML = html;
}

function renderRightPane(ov) {
  const rtab = STATE.rightTab;
  const stacks = ov?.stacks || {};
  const workers = ov?.workers || [];
  const bridge = ov?.bridge || {};

  let body = "";
  if (rtab === "queues") {
    const { count, html } = queueResults(ov);
    body = `
      <div class="ops-section-head">
        <span class="small muted">Work orders (<span data-order-count aria-live="polite">${count}</span>)</span>
        <button type="button" class="btn btn-sm" data-ops-do="new-work-order">+ Ticket</button>
      </div>
      <div class="ops-order-filters" role="group" aria-label="Filter work orders">
        <select class="ops-select" data-order-filter="status" aria-label="Work order status">
          ${[["hide-done", "Hide done"], ["", "All statuses"], ["open", "Open"], ["claimed", "Claimed"],
            ["blocked", "Blocked"], ["done", "Done"], ["cancelled", "Cancelled"]].map(([value, label]) =>
            `<option value="${value}" ${STATE.orderStatus === value ? "selected" : ""}>${label}</option>`).join("")}
        </select>
        <select class="ops-select" data-order-filter="queue" aria-label="Work order queue">
          ${[["", "All queues"], ["queue:engineering", "Engineering"], ["queue:scenarios-and-gates", "Scenarios and gates"],
            ["queue:qa-and-play-engineering", "QA and play engineering"]].map(([value, label]) =>
            `<option value="${value}" ${STATE.orderQueue === value ? "selected" : ""}>${label}</option>`).join("")}
        </select>
      </div>
      <div data-queue-results>${html}</div>`;
  } else if (rtab === "stacks") {
    const stackList = Array.isArray(stacks.stacks) ? stacks.stacks : Object.entries(stacks.stacks || {}).map(([name, info]) => ({ name, ...(typeof info === "object" ? info : { sha: info }) }));
    const vb = stacks.vibqa_build || {};
    const intSha = stacks.integration_qa_live?.sha || stacks.integration_sha || "d5e05832";
    const pr144Sha = stacks.staging?.sha || stacks.staging_pr144_sha || "62cb41cc";
    body = `
      <div class="ops-list">
        <div class="ops-item">
          <div class="ops-item-head">
            <strong>integration/qa-live</strong>
            ${badge("ready", vb.build_id ? `Build #${vb.build_id} (${vb.label || "qa-live-rc1"})` : "active")}
          </div>
          <div class="small mono muted">SHA: ${esc(String(intSha).slice(0, 12))}</div>
          <div class="small muted">Upstream #144 preview: <code class="mono">${esc(String(pr144Sha).slice(0, 10))}</code></div>
        </div>
        ${stackList.map((s) => {
          const prs = s.included_prs || s.prs || s.branches;
          return `
          <div class="ops-item">
            <div class="ops-item-head">
              <span class="mono">${esc(s.name || s.branch || "stack")}</span>
              <span class="mono small muted">${esc(String(s.sha || s.head_sha || "").slice(0, 10))}</span>
            </div>
            ${Array.isArray(prs) ? `<div class="small muted">${prs.length} PRs merged cleanly</div>` : ""}
          </div>`;
        }).join("")}
        <div class="ops-item">
          <div class="ops-item-head">
            <span>viblivion-qa-bridge</span>
            ${badge(
              bridge.host_live ? "ok" : "warn",
              bridge.host_live
                ? `host pid ${bridge.host_pid} :${bridge.host_port}`
                : "service offline",
            )}
          </div>
          <div class="small mono muted">
            agy-server: ${bridge.agy_server_live ? `pid ${bridge.agy_server_pid} :${bridge.agy_server_port}` : "inactive"}
          </div>
          <div class="small mono muted">${esc(bridge.state_dir || "")}</div>
        </div>
      </div>`;
  } else if (rtab === "workers") {
    const sel = STATE.selectedWorker;
    body = `
      <div class="small muted" style="margin-bottom:8px">Click any background worker session to peek its live JSONL transcript read-only:</div>
      <div class="ops-list">
        ${workers.map((w) => `
          <button type="button" class="ops-worker-btn ${sel?.worker_id === w.worker_id ? "is-active" : ""}"
            data-ops-do="peek-worker" data-worker="${esc(w.worker_id)}">
            <span class="mono small">${esc(w.label)}</span>
            ${tag(w.harness, { tone: HARNESS_META[w.harness]?.color || "neutral" })}
          </button>`).join("")}
      </div>
      ${sel ? `
        <div class="ops-peek-box">
          <div class="ops-section-head">
            <strong class="mono small">${esc(sel.label)}</strong>
            <button type="button" class="btn btn-sm" data-ops-do="peek-worker" data-worker="${esc(sel.worker_id)}">Reload</button>
          </div>
          <div class="ops-peek-lines">
            ${(sel.entries || []).map((e) => `<div class="ops-peek-line"><span class="mono muted">[${esc(e.kind)}]</span> ${esc(e.summary)}</div>`).join("")}
          </div>
        </div>` : ""}`;
  } else if (rtab === "tracker") {
    const rows = STATE.trackerRows || [];
    const issue = STATE.selectedIssue;
    body = `
      <form class="ops-tracker-search" data-ops-tracker-form>
        <input type="search" class="ops-input-sm" placeholder="Search ISSUE_TRACKER.md (e.g. G-208, SaveGame, disarmed)…"
          value="${esc(STATE.trackerQuery)}" data-ops-field="tracker-q">
        <select class="ops-select" data-ops-field="tracker-prefix" aria-label="Issue prefix">
          <option value="">All</option>
          ${["G", "AI", "H", "S"].map((p) => `<option value="${p}" ${STATE.trackerPrefix === p ? "selected" : ""}>${p}-*</option>`).join("")}
        </select>
        <button type="submit" class="btn btn-sm">Find</button>
      </form>
      ${issue ? `
        <div class="ops-issue-preview">
          <div class="ops-section-head">
            <strong class="mono">${esc(issue.id)}</strong>
            <button type="button" class="btn btn-sm" data-ops-do="close-issue">Back to list</button>
          </div>
          <div class="ops-md ops-issue-md">${renderMarkdown(issue.readme_markdown || "_No README.md content._")}</div>
        </div>` : `
        <div class="ops-list">
          ${rows.map((r) => `
            <button type="button" class="ops-worker-btn" data-ops-do="open-issue" data-issue="${esc(r.id)}">
              <span class="mono">${r.resolved ? `<s>${esc(r.id)}</s>` : esc(r.id)}</span>
              <span class="small ops-trunc">${esc(r.summary)}</span>
            </button>`).join("") || `<div class="muted small">Search to inspect live Markdown issues on main.</div>`}
        </div>`}`;
  }

  return `
    <section class="card ops-card ops-right-card">
      <div class="ops-subtabs">
        ${[
          ["queues", "Queues"],
          ["stacks", "PR Stacks"],
          ["workers", "Worker Peek"],
          ["tracker", "Tracker"],
        ].map(([id, lbl]) => `
          <button type="button" class="ops-subtab ${rtab === id ? "is-active" : ""}"
            data-ops-do="select-rtab" data-rtab="${id}">${esc(lbl)}</button>`).join("")}
      </div>
      <div class="ops-right-body">${body}</div>
    </section>`;
}

export async function renderOps(root) {
  STATE.pageRoot = root;
  await Promise.all([
    ensureOverview(false),
    ensureLeadHistory(STATE.activeLeadId),
    STATE.trackerRows === null ? apiGet("/api/ops/tracker/search?open_only=true&limit=25").then((r) => { STATE.trackerRows = r.rows || []; }).catch(() => {}) : Promise.resolve(),
  ]);
  if (!root.isConnected) return;
  drawOpsPage();
}

function renderOpsToolbarInner(ov) {
  const gpu = ov.gpu_slots || { used: 0, cap: 12, active_runs: 0, ai_sessions: 0 };
  const cert = ov.certified_build;
  return `
          ${ov.bridge ? tag(ov.bridge.host_live ? `Bridge: :${ov.bridge.host_port}` : "Bridge: Offline", { tone: ov.bridge.host_live ? "success" : "warning", title: `Scheduled Task: ${ov.bridge.service_task || "viblivion-qa-bridge"}` }) : ""}
          ${cert ? tag(`Certified: #${cert.build_id}${cert.label ? ` · ${cert.label}` : ""}`, { tone: "success" }) : ""}
          ${tag(`GPU Slots: ${gpu.used} / ${gpu.cap}`, { tone: gpu.used >= 11 ? "warning" : "info", title: `${gpu.ai_sessions} AI play + ${gpu.active_runs} QA runs` })}`;
}

function drawOpsPage() {
  const root = STATE.pageRoot;
  if (!root || !root.isConnected || !STATE.overview) return;
  const ov = STATE.overview;
  const lead = resolveActiveLead(ov);

  // If `.ops-page` is already mounted, patch side columns and chat chrome WITHOUT replacing
  // `.ops-transcript` or `.ops-composer` (preserving exact scroll position and focus!).
  const existingPage = root.querySelector(".ops-page");
  if (existingPage) {
    const toolbar = existingPage.querySelector(".ops-page-head .toolbar");
    if (toolbar) toolbar.innerHTML = renderOpsToolbarInner(ov);

    const colLeft = existingPage.querySelector(".ops-col-left");
    if (colLeft) {
      const prevLeftScroll = colLeft.querySelector(".ops-left-body")?.scrollTop ?? 0;
      colLeft.innerHTML = renderLeftPane(ov);
      const nextLeftBody = colLeft.querySelector(".ops-left-body");
      if (nextLeftBody) nextLeftBody.scrollTop = prevLeftScroll;
    }

    const colRight = existingPage.querySelector(".ops-col-right");
    if (colRight) {
      const active = document.activeElement;
      if (STATE.rightTab === "queues" && colRight.contains(active) && active?.matches("[data-order-filter]")) {
        // Keep the native dropdown open while work orders and incidents refresh.
        updateQueueResults(colRight, ov);
      } else if (!active || !colRight.contains(active) || !["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName)) {
        const prevRightScroll = colRight.querySelector(".ops-right-body")?.scrollTop ?? 0;
        colRight.innerHTML = renderRightPane(ov);
        const nextRightBody = colRight.querySelector(".ops-right-body");
        if (nextRightBody) nextRightBody.scrollTop = prevRightScroll;
      }
    }

    const colCenter = existingPage.querySelector(".ops-col-center");
    if (colCenter) {
      const existingShell = colCenter.querySelector(".ops-chat-shell");
      if (existingShell && existingShell.dataset.chatLead === lead.lead_id) {
        patchChatShellInPlace(existingShell, ov, { compact: false });
      } else {
        colCenter.innerHTML = renderChatPane(ov, { compact: false });
        applyTranscriptScroll(colCenter.querySelector(".ops-transcript"), lead.lead_id);
      }
    }
    return;
  }

  root.innerHTML = `
    <div class="ops-page">
      <header class="page-head ops-page-head">
        <div>
          <h1 class="page-title">Multi-Team Operations &amp; Agent Command</h1>
          <div class="muted small">Antigravity (Engine &amp; PR Stacks) · Claude (Live Watchers, AI Behavior &amp; UX) · Codex (Scenarios, Sweeps &amp; QA/UI Engineering)</div>
        </div>
        <div class="toolbar">
          ${renderOpsToolbarInner(ov)}
        </div>
      </header>
      <div class="ops-grid">
        <div class="ops-col-left">
          ${renderLeftPane(ov)}
        </div>
        <div class="ops-col-center card ops-card">
          ${renderChatPane(ov, { compact: false })}
        </div>
        <div class="ops-col-right">
          ${renderRightPane(ov)}
        </div>
      </div>
    </div>`;
  applyTranscriptScroll(root.querySelector(".ops-transcript"), lead.lead_id);
}

// ---- Global Hybrid Slide-Over Drawer (Accessible from Every Page) --------------------------

function renderDrawerTogglePill() {
  const host = document.getElementById("ops-drawer-root");
  if (!host) return;
  const onOpsPage = STATE.currentRouteTab === "ops";
  const running = (STATE.overview?.leads || []).filter((l) => l.status === "running").length;

  let pill = document.getElementById("ops-float-toggle");
  if (!pill) {
    pill = document.createElement("button");
    pill.id = "ops-float-toggle";
    pill.type = "button";
    pill.className = "ops-float-toggle";
    pill.addEventListener("click", () => toggleOpsDrawer());
    host.appendChild(pill);
  }
  pill.classList.toggle("hidden", onOpsPage || STATE.drawerOpen);
  pill.innerHTML = `
    <span class="ops-dot is-${running ? "running" : "idle"}"></span>
    <span>Ops · Chat</span>
    <kbd>Ctrl+.</kbd>`;
}

function drawOpsDrawer() {
  const host = document.getElementById("ops-drawer-root");
  if (!host) return;
  renderDrawerTogglePill();

  let panel = document.getElementById("ops-drawer-panel");
  if (!STATE.drawerOpen || STATE.currentRouteTab === "ops") {
    if (panel) panel.remove();
    document.body.classList.remove("ops-drawer-open");
    return;
  }
  document.body.classList.add("ops-drawer-open");
  if (!panel) {
    panel = document.createElement("aside");
    panel.id = "ops-drawer-panel";
    panel.className = "ops-drawer-panel";
    panel.setAttribute("aria-label", "Global Agent Command Drawer");
    host.appendChild(panel);
  }
  if (!STATE.overview) {
    panel.innerHTML = `<div class="page-loading"><div class="spinner"></div></div>`;
    Promise.all([ensureOverview(false), ensureLeadHistory(STATE.activeLeadId)]).then(() => {
      drawOpsDrawer();
    }).catch(() => {});
    return;
  }
  const lead = resolveActiveLead(STATE.overview);
  const existingShell = panel.querySelector(".ops-chat-shell");
  if (existingShell && existingShell.dataset.chatLead === lead.lead_id) {
    patchChatShellInPlace(existingShell, STATE.overview, { compact: true });
    return;
  }
  panel.innerHTML = renderChatPane(STATE.overview, { compact: true });
  applyTranscriptScroll(panel.querySelector(".ops-transcript"), lead.lead_id);
}

export function toggleOpsDrawer(force) {
  STATE.drawerOpen = typeof force === "boolean" ? force : !STATE.drawerOpen;
  localStorage.setItem("vibqa.ops.drawer", STATE.drawerOpen ? "1" : "0");
  if (STATE.drawerOpen) {
    Promise.all([ensureOverview(false), ensureLeadHistory(STATE.activeLeadId)]).then(() => {
      drawOpsDrawer();
      document.querySelector("#ops-drawer-panel textarea.ops-input")?.focus();
    }).catch(() => {});
  } else {
    drawOpsDrawer();
  }
}

export function syncOpsDrawerRoute(activeTab) {
  STATE.currentRouteTab = activeTab;
  drawOpsDrawer();
}

function scrollTranscriptToEnd(container) {
  const el = container?.querySelector?.(".ops-transcript");
  if (el) applyTranscriptScroll(el, el.dataset.opsTranscript, { forceBottom: true });
}

// ---- Delegated Event Handling (Shared by #ops Page and Global Drawer) ----------------------

function openNewWorkOrderModal() {
  openModal({
    title: "Create Multi-Team Work Order",
    body: `
      <form id="ops-wo-modal-form" class="ops-modal-form">
        <label class="small">Target Queue
          <select name="queue" class="ops-select" style="width:100%">
            <option value="queue:engineering">queue:engineering (AGY — C++ Engine &amp; PR Stacks)</option>
            <option value="queue:scenarios-and-gates">queue:scenarios-and-gates (Codex — Scenarios &amp; Build Gate)</option>
            <option value="queue:qa-and-play-engineering">queue:qa-and-play-engineering (Claude/Codex — AI Play &amp; WebUI)</option>
          </select>
        </label>
        <label class="small">Kind
          <input name="kind" class="ops-input-sm" value="OPERATOR_TASK" required>
        </label>
        <label class="small">Issue ID (optional, e.g. G-208)
          <input name="issue_id" class="ops-input-sm" placeholder="G-208">
        </label>
        <label class="small">Title
          <input name="title" class="ops-input-sm" placeholder="Investigate autosave >64KB buffer overrun…" required>
        </label>
        <label class="small">Summary / Paths
          <textarea name="summary" class="ops-input" rows="3" placeholder="Details, save node, or write_scope…"></textarea>
        </label>
      </form>`,
    footer: `
      <button type="button" class="btn" data-close>Cancel</button>
      <button type="button" class="btn btn-primary" id="ops-wo-submit">Enqueue</button>`,
  });
  document.getElementById("ops-wo-submit")?.addEventListener("click", async () => {
    const form = document.getElementById("ops-wo-modal-form");
    if (!form) return;
    const fd = new FormData(form);
    const title = String(fd.get("title") || "").trim();
    if (!title) return;
    await apiPost("/api/ops/work-orders", {
      queue: String(fd.get("queue")),
      kind: String(fd.get("kind") || "OPERATOR_TASK"),
      issue_id: String(fd.get("issue_id") || "").trim(),
      title,
      summary: String(fd.get("summary") || "").trim(),
    });
    document.querySelector("#modal-root [data-close]")?.click();
    await ensureOverview(false);
    refreshVisibleSurfaces();
  });
}

function refreshVisibleSurfaces() {
  if (STATE.currentRouteTab === "ops" && STATE.pageRoot?.isConnected) {
    drawOpsPage();
  }
  if (STATE.drawerOpen && STATE.currentRouteTab !== "ops") {
    drawOpsDrawer();
  }
  updateOpsNavBadges();
}

async function handleOpsClick(ev) {
  const btn = ev.target.closest("[data-ops-do]");
  if (!btn) return;
  const action = btn.dataset.opsDo;

  if (action === "select-lead") {
    const lid = btn.dataset.lead;
    if (!lid) return;
    STATE.activeLeadId = lid;
    localStorage.setItem("vibqa.ops.lead", lid);
    await ensureLeadHistory(lid);
    refreshVisibleSurfaces();
  } else if (action === "refresh-quotas") {
    btn.disabled = true;
    await ensureOverview(true);
    refreshVisibleSurfaces();
  } else if (action === "release-slot") {
    await apiPost(`/api/ops/leases/${encodeURIComponent(btn.dataset.slot)}/release`);
    await ensureOverview(false);
    refreshVisibleSurfaces();
  } else if (action === "interrupt-lead") {
    if (!window.confirm("Stop this task? Running tools may be cancelled. Queued messages will still run.")) return;
    await apiPost(`/api/ops/chat/${encodeURIComponent(btn.dataset.lead)}/interrupt?expected_turn_id=${btn.dataset.turn}`);
    await Promise.all([ensureOverview(false), ensureLeadHistory(STATE.activeLeadId)]);
    refreshVisibleSurfaces();
  } else if (action === "reset-lead") {
    await apiPost(`/api/ops/chat/${encodeURIComponent(btn.dataset.lead)}/reset`);
    await Promise.all([ensureOverview(false), ensureLeadHistory(STATE.activeLeadId)]);
    refreshVisibleSurfaces();
  } else if (action === "select-ltab") {
    STATE.leftTab = btn.dataset.ltab;
    localStorage.setItem("vibqa.ops.ltab", STATE.leftTab);
    refreshVisibleSurfaces();
  } else if (action === "select-rtab") {
    STATE.rightTab = btn.dataset.rtab;
    localStorage.setItem("vibqa.ops.rtab", STATE.rightTab);
    refreshVisibleSurfaces();
  } else if (action === "peek-worker") {
    STATE.selectedWorker = await apiGet(`/api/ops/workers/${encodeURIComponent(btn.dataset.worker)}`);
    refreshVisibleSurfaces();
  } else if (action === "open-issue") {
    STATE.selectedIssue = await apiGet(`/api/ops/tracker/${encodeURIComponent(btn.dataset.issue)}`);
    refreshVisibleSurfaces();
  } else if (action === "close-issue") {
    STATE.selectedIssue = null;
    refreshVisibleSurfaces();
  } else if (action === "dismiss-inc") {
    await apiPost(`/api/ops/incidents/${encodeURIComponent(btn.dataset.inc)}`, { status: "dismissed" });
    await ensureOverview(false);
    refreshVisibleSurfaces();
  } else if (action === "new-work-order") {
    openNewWorkOrderModal();
  } else if (action === "close-drawer") {
    toggleOpsDrawer(false);
  } else if (action === "expand-ops") {
    toggleOpsDrawer(false);
    window.location.hash = "#ops";
  }
}

async function handleOpsSubmit(ev) {
  const trackerForm = ev.target.closest("[data-ops-tracker-form]");
  if (trackerForm) {
    ev.preventDefault();
    const q = trackerForm.querySelector("[data-ops-field='tracker-q']")?.value || "";
    const pfx = trackerForm.querySelector("[data-ops-field='tracker-prefix']")?.value || "";
    STATE.trackerQuery = q;
    STATE.trackerPrefix = pfx;
    STATE.selectedIssue = null;
    const res = await apiGet(`/api/ops/tracker/search?q=${encodeURIComponent(q)}&prefix=${encodeURIComponent(pfx)}&limit=35`);
    STATE.trackerRows = res.rows || [];
    refreshVisibleSurfaces();
    return;
  }

  const chatForm = ev.target.closest("[data-ops-form]");
  if (!chatForm) return;
  ev.preventDefault();
  const leadId = chatForm.dataset.opsForm;
  const shell = chatForm.closest(".ops-chat-shell");
  const ta = chatForm.querySelector("textarea.ops-input");
  const text = (ta?.value || "").trim();
  if (!text) return;

  const model = shell?.querySelector("[data-ops-field='model']")?.value || null;
  const effort = shell?.querySelector("[data-ops-field='effort']")?.value || null;
  const ctxCheck = chatForm.querySelector("[data-ops-field='attach-ctx']");
  const attach = ctxCheck ? ctxCheck.checked : false;
  if (ctxCheck) STATE.attachContext = attach;
  const ctx = attach ? (currentRouteContext() || {}) : {};

  if (STATE.submitting.has(leadId)) return;
  const delivery = text.startsWith("/ticket ") ? "auto" : ev.submitter?.value || "auto";
  if (delivery === "force" && !window.confirm(
    "Stop Antigravity's current task and send this message first? Running tools may be cancelled. The interrupted task will not resume automatically."
  )) return;

  const error = chatForm.querySelector('[role="alert"]');
  error.hidden = true;
  STATE.submitting.add(leadId);
  try {
    await apiPost(`/api/ops/chat/${encodeURIComponent(leadId)}/send`, {
      text, context: ctx, model, effort, delivery,
      expected_turn_id: delivery === "force" ? Number(ev.submitter.dataset.turn) : null,
    });
    if (STATE.draftByLead.get(leadId)?.trim() === text) {
      STATE.draftByLead.set(leadId, "");
      document.querySelectorAll(`textarea[data-ops-input="${CSS.escape(leadId)}"]`).forEach((input) => {
        if (input.value.trim() === text) input.value = "";
      });
    }
  } catch (err) {
    error.textContent = `Send failed. Your draft is saved. ${err.message}`;
    error.hidden = false;
    return;
  } finally {
    STATE.submitting.delete(leadId);
  }
  await Promise.all([ensureOverview(false), ensureLeadHistory(leadId)]);
  refreshVisibleSurfaces();
  scrollTranscriptToEnd(shell);
}

// ---- 60 fps Coalesced Live SSE Patching ----------------------------------------------------

export function patchOpsLiveEvent(topic, payload) {
  if (topic === "ready") {
    // The event stream starts at the newest ID after reconnect. Recover the missing interval.
    if (STATE.overview && (STATE.drawerOpen || STATE.currentRouteTab === "ops")) {
      Promise.all([ensureOverview(false), ensureLeadHistory(STATE.activeLeadId)])
        .then(refreshVisibleSurfaces).catch(() => {});
    }
    return;
  }
  if (topic === "ops_chat_message" || topic === "ops_chat_delta") {
    const msg = payload?.message;
    if (msg && msg.lead_id) {
      const list = STATE.messagesByLead.get(msg.lead_id) || [];
      const idx = list.findIndex((m) => m.id === msg.id);
      if (idx >= 0 && list[idx].updated_at > msg.updated_at) return;
      if (idx >= 0) list[idx] = msg;
      else list.push(msg);
      STATE.messagesByLead.set(msg.lead_id, list);
      STATE.pendingMsgs.set(`${msg.lead_id}:${msg.id}`, msg);
      // Coalesce rapid deltas onto the next animation frame without dropping multi-lead updates
      if (!STATE.rafScheduled) {
        STATE.rafScheduled = true;
        requestAnimationFrame(() => {
          STATE.rafScheduled = false;
          const batch = [...STATE.pendingMsgs.values()];
          STATE.pendingMsgs.clear();
          for (const item of batch) {
            patchStreamingTranscriptInPlace(item.lead_id, item);
          }
        });
      }
      return;
    }
  }
  if (topic === "ops_lead_updated" && payload?.lead && STATE.overview?.leads) {
    const idx = STATE.overview.leads.findIndex((l) => l.lead_id === payload.lead.lead_id);
    if (idx >= 0) STATE.overview.leads[idx] = { ...STATE.overview.leads[idx], ...payload.lead };
    updateOpsNavBadges();
    refreshVisibleSurfaces();
    return;
  }
  // Queue / lease / incident updates: patch side columns & chrome in place (never resets transcript scroll or draft!)
  ensureOverview(false).then(() => {
    refreshVisibleSurfaces();
  }).catch(() => {});
}

function patchStreamingTranscriptInPlace(leadId, msg) {
  document.querySelectorAll(`[data-ops-transcript="${CSS.escape(leadId)}"]`).forEach((box) => {
    const st = getScrollState(leadId);
    const savedTop = st.pinnedBottom ? box.scrollTop : st.scrollTop;
    programmaticScrollDepth += 1;
    try {
      const existing = box.querySelector(`[data-msg-id="${msg.id}"]`);
      if (existing) {
        updateMessageElementInPlace(existing, msg);
      } else {
        box.querySelector(".ops-empty")?.remove();
        box.insertAdjacentHTML("beforeend", renderMessageBubble(msg));
      }
      box.scrollTop = st.pinnedBottom ? box.scrollHeight : savedTop;
      st.scrollTop = box.scrollTop;
    } finally {
      programmaticScrollDepth -= 1;
    }
  });
}

let drawerInitialized = false;
export function initOpsDrawer() {
  if (drawerInitialized) return;
  drawerInitialized = true;
  installMarkdownCopyHandler();

  document.addEventListener("click", handleOpsClick);
  document.addEventListener("submit", handleOpsSubmit);
  document.addEventListener(
    "scroll",
    (ev) => {
      if (programmaticScrollDepth > 0) return;
      const box = ev.target;
      const lid = box?.dataset?.opsTranscript;
      if (!lid) return;
      const st = getScrollState(lid);
      st.scrollTop = box.scrollTop;
      st.pinnedBottom = box.scrollHeight - box.scrollTop - box.clientHeight <= 56;
    },
    true,
  );
  document.addEventListener("change", (ev) => {
    const filter = ev.target.dataset?.orderFilter;
    if (filter === "status") STATE.orderStatus = ev.target.value;
    else if (filter === "queue") STATE.orderQueue = ev.target.value;
    else return;
    updateQueueResults(ev.target.closest(".ops-right-body"), STATE.overview);
  });
  document.addEventListener("input", (ev) => {
    const ta = ev.target.closest?.("textarea[data-ops-input]");
    if (ta) STATE.draftByLead.set(ta.dataset.opsInput, ta.value);
  });
  document.addEventListener("keydown", (ev) => {
    if ((ev.ctrlKey || ev.metaKey) && ev.key === ".") {
      ev.preventDefault();
      if (STATE.currentRouteTab === "ops") return;
      toggleOpsDrawer();
      return;
    }
    const ta = ev.target.closest?.("textarea[data-ops-input]");
    if (ta && ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
      ev.preventDefault();
      const form = ta.closest("form");
      form?.requestSubmit(form.querySelector('button[value="auto"]'));
    }
  });

  ensureOverview(false).then(() => renderDrawerTogglePill()).catch(() => renderDrawerTogglePill());

  setInterval(() => {
    document.querySelectorAll("[data-ops-heartbeat]").forEach((el) => {
      const created = el.getAttribute("data-created") || "";
      const updated = el.getAttribute("data-updated") || created;
      const count = Number.parseInt(el.getAttribute("data-tool-count") || "0", 10) || 0;
      const lastTool = el.getAttribute("data-last-tool") || "";
      el.innerHTML = formatHeartbeatInner(created, updated, count, lastTool);
    });
  }, 1000);
}
