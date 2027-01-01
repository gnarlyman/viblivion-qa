/** Ops workspace and the persistent chat sidebar shared across all routes. */

import { apiGet, apiPost, badge, esc, openModal, parseHash, showToast, tag } from "../api.js";
import { installMarkdownCopyHandler, renderMarkdown } from "../markdown.js";
import { previewChatDocument } from "./ops_document.js";

const STATE = {
  overview: null,
  activeLeadId: localStorage.getItem("vibqa.ops.lead") || "agy-lead",
  messagesByLead: new Map(),
  draftByLead: new Map(),
  submitting: new Set(),
  leftTab: localStorage.getItem("vibqa.ops.ltab") || "pools",
  rightTab: localStorage.getItem("vibqa.ops.rtab") || "queues",
  drawerOpen: (localStorage.getItem("vibqa.ops.sidebarOpen") ?? (innerWidth < 840 ? "0" : "1")) === "1",
  attachContext: true,
  currentRouteTab: "overview",
  orderStatus: "hide-done",
  orderQueue: "",
  trackerQuery: "",
  trackerPrefix: "",
  trackerStatus: "",
  trackerRows: null,
  trackerTotal: 0,
  trackerOffset: 0,
  trackerError: "",
  trackerScroll: 0,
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
  const data = await apiGet(`/api/ops/chat/${encodeURIComponent(leadId)}?compact=true`);
  const history = new Map((data.messages || []).map(m => [m.id, m]));
  const newest = data.messages?.at(-1)?.id || 0;
  for (const msg of STATE.messagesByLead.get(leadId)?.values() || []) {
    const base = history.get(msg.id);
    if (!base) {
      if (msg.id > newest) history.set(msg.id, msg);
    } else if (msg.updated_at > base.updated_at) {
      // A partial SSE update may be the first thing we saw for this ID.
      history.set(msg.id, msg.partial ? { ...base, ...msg } : msg);
    } else if (base.updated_at === msg.updated_at && base.thoughts_truncated &&
               !msg.thoughts_truncated && msg.thoughts) {
      base.thoughts = msg.thoughts;
      base.thoughts_truncated = false;
    }
  }
  STATE.messagesByLead.set(leadId, history);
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
  updateChatToggle();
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
  return m.role === "assistant" && m.status === "done" && !m.content && !thoughtsLength(m) && !m.tool_calls?.length;
}

function canSteer(lead) {
  return STATE.overview?.chat_service?.steering?.includes(lead.harness) || false;
}

function thoughtsLength(m) {
  return m.thoughts_len ?? (m.thoughts?.length || 0);
}

function queuedLeadFor(m) {
  return m.role === "user" && m.status === "queued" && !m.delivery &&
    STATE.overview?.leads?.find((l) => l.lead_id === m.lead_id && l.active_turn_id);
}

function messageRevKey(m) {
  const queuedLead = queuedLeadFor(m);
  return [m.updated_at || "", m.status || "", m.delivery || "", m.thoughts_truncated ? "1" : "0",
    thoughtsLength(m), (m.content || "").length, Array.isArray(m.tool_calls) ? m.tool_calls.length : 0,
    queuedLead ? `${queuedLead.active_turn_id}:${canSteer(queuedLead) ? 1 : 0}` : ""].join("|");
}

function renderMessageHead(m) {
  const peerFrom = m.context?.peer_from;
  const queuedLead = queuedLeadFor(m);
  const forceTurn = queuedLead?.harness === "agy" && queuedLead.active_turn_id;
  const authorLabel = peerFrom
    ? `Peer · ${peerFrom}`
    : m.role === "user"
      ? "You"
      : m.role === "system"
        ? "System"
        : "Lead Agent";

  return `
        <span class="ops-msg-author">${esc(authorLabel)}</span>
        <span class="muted small mono">${esc((m.created_at || "").slice(11, 19))}</span>
        ${deliveryBadge(m)}
        ${queuedLead && (forceTurn || canSteer(queuedLead)) ? `<span class="ops-send-buttons">
          ${queuedLead && canSteer(queuedLead) ? `<button type="button" class="btn btn-sm" data-ops-do="steer-queued"
            data-lead="${esc(m.lead_id)}" data-turn="${queuedLead.active_turn_id}" data-message="${m.id}"
            title="Send to the active task without stopping it">Steer now</button>` : ""}
          ${forceTurn ? `<button type="button" class="btn btn-sm text-danger" data-ops-do="force-queued"
            data-lead="${esc(m.lead_id)}" data-turn="${forceTurn}" data-message="${m.id}"
            title="Stop the current task and run this queued message first">Force send</button>` : ""}
        </span>` : ""}
      `;
}

function renderTools(tools) {
  const older = tools.slice(0, -5);
  return `${older.length ? `
    <details class="ops-tools-fold">
      <summary class="small muted mono">${older.length} earlier tool step${older.length === 1 ? "" : "s"} completed</summary>
      <div class="ops-tools-older">${older.map(renderToolChip).join("")}</div>
    </details>` : ""}
    ${tools.slice(-5).map(renderToolChip).join("")}`;
}

// Keep the latest message for the trailing render, even when only thoughts changed.
const bodyState = new WeakMap();
function patchBody(body, m) {
  let state = bodyState.get(body);
  if (!state) {
    state = { at: -Infinity };
    bodyState.set(body, state);
  }
  state.latest = m;
  const streaming = m.status === "streaming";
  const wait = state.at + 110 - performance.now();
  if (!streaming || wait <= 0) {
    clearTimeout(state.timer);
    state.timer = null;
  }
  if (state.content === m.content && state.streaming === streaming && state.role === m.role) return;
  if (streaming && wait > 0) {
    state.timer ??= setTimeout(() => {
      state.timer = null;
      if (!body.isConnected) return;
      patchBody(body, state.latest);
      const box = body.closest(".ops-transcript");
      if (box && getScrollState(m.lead_id).pinnedBottom) applyTranscriptScroll(box, m.lead_id);
    }, Math.ceil(wait));
    return;
  }
  state.at = performance.now();
  state.content = m.content;
  state.streaming = streaming;
  state.role = m.role;
  const open = [...body.querySelectorAll(".ops-md details")].map(d => d.open);
  body.innerHTML = m.content
    ? `<div class="ops-md">${renderMarkdown(m.content, { streaming, documents: m.role === "assistant" })}</div>`
    : streaming ? '<span class="muted small">Thinking / running initial tools…</span>' : "";
  if (open.length) body.querySelectorAll(".ops-md details").forEach((d, i) => {
    if (i < open.length) d.open = open[i];
  });
}

const loadingThoughts = new Set();
async function showThoughts(details, m) {
  const pre = details.querySelector("pre");
  if (!m.thoughts_truncated) {
    if (pre.textContent !== (m.thoughts || "")) pre.textContent = m.thoughts || "";
    return;
  }
  const url = `/api/ops/chat/${encodeURIComponent(m.lead_id)}/messages/${m.id}`;
  if (loadingThoughts.has(url)) return;
  loadingThoughts.add(url);
  pre.textContent = "Loading…";
  try {
    const { message } = await apiGet(url);
    const current = STATE.messagesByLead.get(m.lead_id)?.get(m.id);
    if (!current?.thoughts_truncated || current.updated_at !== m.updated_at) return;
    if (typeof message?.thoughts !== "string" || (message.updated_at && message.updated_at !== m.updated_at)) {
      throw new Error("Missing or stale thoughts");
    }
    current.thoughts = message.thoughts;
    current.thoughts_truncated = false;
    patchStreamingTranscriptInPlace(m.lead_id, current);
  } catch {
    if (details.open) pre.textContent = m.thoughts || "Reasoning unavailable. Reopen to retry.";
  } finally {
    loadingThoughts.delete(url);
  }
}

function onThoughtsToggle({ target }) {
  if (!target.open || !target.matches(".ops-msg > details.ops-thoughts")) return;
  const leadId = target.closest(".ops-transcript")?.dataset.opsTranscript;
  const id = target.closest(".ops-msg")?.dataset.msgId;
  const m = STATE.messagesByLead.get(leadId)?.get(Number(id));
  if (m) showThoughts(target, m);
}

const signatures = new WeakMap();
const toolInputs = new WeakMap();
function patchHtml(el, html) {
  if (signatures.get(el) === html) return;
  signatures.set(el, html);
  el.innerHTML = html;
}

function updateMessageElementInPlace(el, m, rev) {
  const streaming = m.status === "streaming";
  const classes = `ops-msg is-${m.role}${m.context?.peer_from ? " is-peer" : ""}${streaming ? " is-streaming" : ""}`;
  if (el.className !== classes) el.className = classes;
  el.dataset.msgRev = rev;
  const head = el.firstElementChild;
  const body = el.querySelector(":scope > .ops-msg-body");
  patchHtml(head, renderMessageHead(m));

  const ctx = m.context;
  let badge = el.querySelector(":scope > .ops-ctx-badge");
  if (ctx && !ctx.peer_from && Object.keys(ctx).length) {
    if (!badge) {
      badge = document.createElement("div");
      badge.className = "ops-ctx-badge small mono";
      head.after(badge);
    }
    const label = `Attached: ${ctx.label || ctx.hash || JSON.stringify(ctx)}`;
    if (badge.textContent !== label) badge.textContent = label;
  } else badge?.remove();

  const tools = Array.isArray(m.tool_calls) ? m.tool_calls : [];
  let steps = el.querySelector(":scope > .ops-tools");
  if (tools.length) {
    if (!steps) {
      steps = document.createElement("div");
      steps.className = "ops-tools";
      body.before(steps);
    }
    // Partial deltas reuse the previous array. Only format new tool snapshots.
    if (toolInputs.get(steps) !== tools) {
      toolInputs.set(steps, tools);
      const open = steps.querySelector("details")?.open;
      patchHtml(steps, renderTools(tools));
      const fold = steps.querySelector("details");
      if (open && fold && !fold.open) fold.open = true;
    }
  } else {
    steps?.remove();
    steps = null;
  }

  const length = thoughtsLength(m);
  let details = el.querySelector(":scope > .ops-thoughts");
  if (length) {
    if (!details) {
      details = document.createElement("details");
      details.className = "ops-thoughts";
      details.innerHTML = '<summary class="small muted"></summary><pre class="ops-pre"></pre>';
      (steps || body).before(details);
    }
    const summary = `Reasoning / Thinking (${length} chars)`;
    if (details.firstChild.textContent !== summary) details.firstChild.textContent = summary;
    if (details.open) showThoughts(details, m);
  } else details?.remove();

  patchBody(body, m);
  let footer = el.querySelector(":scope > footer[data-ops-heartbeat]");
  if (streaming) {
    if (!footer) {
      footer = document.createElement("footer");
      footer.className = "ops-live-activity";
      footer.dataset.opsHeartbeat = "";
      el.append(footer);
    }
    const last = tools.at(-1);
    const label = last ? `${last.status === "running" ? "running " : ""}${last.name}` : "";
    const updated = m.updated_at || m.created_at || "";
    Object.assign(footer.dataset, { created: m.created_at || "", updated, toolCount: tools.length, lastTool: label });
    patchHtml(footer, formatHeartbeatInner(m.created_at, updated, tools.length, label));
  } else footer?.remove();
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

function renderChatTabsInner(leads, lead) {
  return `
        ${leads.map((l) => {
          const active = l.lead_id === lead.lead_id;
          return `
            <button type="button" role="tab" aria-selected="${active}"
              title="${esc(l.title)}" aria-label="${esc(l.title)}" class="ops-lead-tab ${active ? "is-active" : ""}"
              data-ops-do="select-lead" data-lead="${esc(l.lead_id)}">
              <span class="ops-dot is-${l.status === "running" ? "running" : "idle"}"></span>
              <span class="mono ops-lead-name">${esc(l.title)}</span>
              <span class="mono ops-lead-short">${esc((l.title || l.lead_id).replace(/-lead$/, ""))}</span>
              ${l.status === "running" ? `<span class="ops-tab-working">working</span>` : ""}
              ${l.queued_count ? `<span class="count">${l.queued_count}</span>` : ""}
            </button>`;
        }).join("")}
        <div class="spacer"></div>
        <button type="button" class="icon-btn" data-ops-do="expand-ops" aria-label="Open Ops" title="Open Ops">&#x2922;</button>
        <button type="button" class="icon-btn" data-ops-do="close-drawer" aria-label="Collapse chat" title="Collapse chat (Ctrl+.)">&#x276F;</button>`;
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
  const help = lead.harness === "agy" && !canSteer(lead)
    ? "While Antigravity is busy, Enter queues your message. Force send stops the current task."
    : "While the agent is busy, send a follow-up to the current task or queue a separate task for later.";
  return `<div class="ops-empty muted"><strong>${esc(lead.title)}</strong><p>${help}</p>
    <p class="small">Use <code>/ticket &lt;title&gt;</code> to create a work order.</p></div>`;
}

function renderSendActions(lead) {
  const busy = lead.status === "running";
  const agy = busy && lead.harness === "agy";
  const queues = agy && !canSteer(lead);
  const hint = queues ? "Enter queues. Force send stops this task."
    : busy ? "Enter sends to the active task." : "Enter to send.";
  return `
    <span class="small muted">${hint} Shift+Enter for a new line.</span>
    <div class="ops-send-buttons">
      ${agy ? `<button type="submit" value="force" class="btn text-danger" data-turn="${lead.active_turn_id}">Force send</button>` : ""}
      ${busy && !queues ? `<button type="submit" value="queue" class="btn">Queue for later</button>` : ""}
      <button type="submit" value="auto" class="btn btn-primary">${queues ? "Queue" : busy ? "Send now" : "Send"}</button>
    </div>`;
}

function patchChatShellInPlace(shell, ov) {
  const leads = ov?.leads || [];
  const lead = resolveActiveLead(ov);
  const tabsEl = shell.querySelector(".ops-lead-tabs");
  if (tabsEl) patchHtml(tabsEl, renderChatTabsInner(leads, lead));

  const barEl = shell.querySelector(".ops-lead-bar");
  const active = document.activeElement;
  if (barEl && (!active || !barEl.contains(active))) {
    patchHtml(barEl, renderChatLeadBarInner(ov, lead));
  }

  const actions = shell.querySelector(".ops-send-actions");
  if (actions && actions.dataset.turn !== String(lead.active_turn_id || "")) {
    actions.dataset.turn = lead.active_turn_id || "";
    actions.innerHTML = renderSendActions(lead);
  }

  const box = shell.querySelector(".ops-transcript");
  if (box) syncTranscriptMessagesInPlace(box, lead.lead_id);
}

// Each mounted transcript has a direct ID index. Streaming updates touch one article.
const transcriptNodes = new WeakMap();
function patchMessage(box, m, before = null) {
  const nodes = transcriptNodes.get(box);
  let existing = nodes.get(m.id);
  if (emptySegment(m)) {
    existing?.remove();
    return nodes.delete(m.id);
  }
  const rev = messageRevKey(m);
  if (existing?.getAttribute("data-msg-rev") === rev) return false;
  if (!existing) {
    if (!nodes.size) box.querySelector(":scope > .ops-empty")?.remove();
    existing = document.createElement("article");
    existing.dataset.msgId = m.id;
    existing.innerHTML = '<header class="ops-msg-head"></header><div class="ops-msg-body"></div>';
    nodes.set(m.id, existing);
    box.insertBefore(existing, before);
  }
  updateMessageElementInPlace(existing, m, rev);
  return true;
}

function syncTranscriptMessagesInPlace(box, leadId) {
  const messages = STATE.messagesByLead.get(leadId) || new Map();
  const nodes = transcriptNodes.get(box);
  let changed = false;
  for (const [id, node] of nodes) {
    if (messages.has(id)) continue;
    node.remove();
    nodes.delete(id);
    changed = true;
  }
  // History can fill in older messages ahead of an early SSE delta.
  let next = null;
  for (const m of [...messages.values()].reverse()) {
    if (patchMessage(box, m, next)) changed = true;
    next = nodes.get(m.id) || next;
  }
  if (!nodes.size && !box.querySelector(".ops-empty")) box.innerHTML = renderEmptyChat(resolveActiveLead(STATE.overview));
  if (changed && getScrollState(leadId).pinnedBottom) applyTranscriptScroll(box, leadId);
}

function renderChatPane(ov) {
  const leads = ov?.leads || [];
  const lead = resolveActiveLead(ov);
  const draft = STATE.draftByLead.get(lead.lead_id) || "";

  return `
    <div class="ops-chat-shell" data-chat-lead="${esc(lead.lead_id)}">
      <div class="ops-lead-tabs" role="tablist">
        ${renderChatTabsInner(leads, lead)}
      </div>

      <div class="ops-lead-bar small">
        ${renderChatLeadBarInner(ov, lead)}
      </div>

      <div class="ops-transcript" data-ops-transcript="${esc(lead.lead_id)}"></div>

      <form class="ops-composer" data-ops-form="${esc(lead.lead_id)}">
        <label class="ops-ctx-chip small" hidden>
          <input type="checkbox" data-ops-field="attach-ctx" ${STATE.attachContext ? "checked" : ""}>
          <span>Attach view context: <code class="mono"></code></span>
        </label>
        <div class="ops-composer-row">
          <textarea class="ops-input" rows="3"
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

const TRACKER_PAGE_SIZE = 35;
let trackerTimer;
let trackerRequest = 0;

function trackerResults() {
  const { trackerRows: rows, trackerTotal: total, trackerOffset: offset, selectedIssue: issue } = STATE;
  if (issue) {
    return `<div class="ops-issue-preview">
      <div class="ops-section-head">
        <strong class="mono">${esc(issue.id)}</strong>
        <button type="button" class="btn btn-sm" data-ops-do="close-issue">Back to list</button>
      </div>
      <div class="ops-md ops-issue-md">${issue.readme_markdown
        ? renderMarkdown(issue.readme_markdown)
        : esc(issue.row?.summary || "No issue description.")}</div>
    </div>`;
  }
  if (STATE.trackerError) return `<div role="alert">${esc(STATE.trackerError)}</div>`;
  if (!rows) return `<div class="muted small" role="status">Searching issues&hellip;</div>`;
  if (!total) return `<div class="muted small" role="status">No issues match these filters.</div>`;
  return `
    <div class="ops-section-head">
      <span class="small muted" role="status">${offset + 1}&ndash;${offset + rows.length} of ${total} issues</span>
      <div class="ops-send-buttons">
        <button type="button" class="btn btn-sm" data-ops-do="tracker-prev" ${offset ? "" : "disabled"}>Previous</button>
        <button type="button" class="btn btn-sm" data-ops-do="tracker-next" ${offset + rows.length < total ? "" : "disabled"}>Next</button>
      </div>
    </div>
    <div class="ops-list">
      ${rows.map((r) => `
        <button type="button" class="ops-worker-btn" data-ops-do="open-issue" data-issue="${esc(r.id)}" title="${esc(r.summary)}">
          <span class="mono">${r.resolved ? `<s>${esc(r.id)}</s>` : esc(r.id)}</span>
          <span class="small ops-trunc">${esc(r.summary)}</span>
        </button>`).join("")}
    </div>`;
}

function updateTrackerResults(scroll = 0) {
  const target = STATE.pageRoot?.querySelector("[data-tracker-results]");
  if (!target) return;
  target.innerHTML = trackerResults();
  target.closest(".ops-right-body").scrollTop = scroll;
}

async function searchTracker(offset = 0) {
  clearTimeout(trackerTimer);
  const request = ++trackerRequest;
  STATE.selectedIssue = null;
  STATE.trackerError = "";
  STATE.trackerRows = null;
  STATE.trackerOffset = offset;
  updateTrackerResults();
  const params = new URLSearchParams({
    q: STATE.trackerQuery.trim(), prefix: STATE.trackerPrefix,
    open_only: STATE.trackerStatus === "open", resolved_only: STATE.trackerStatus === "resolved",
    limit: TRACKER_PAGE_SIZE, offset,
  });
  try {
    const result = await apiGet(`/api/ops/tracker/search?${params}`);
    if (request !== trackerRequest) return;
    if (offset > 0 && !result.rows.length) return searchTracker();
    STATE.trackerRows = result.rows;
    STATE.trackerTotal = result.total ?? result.rows.length;
  } catch (err) {
    if (request !== trackerRequest) return;
    STATE.trackerError = `Search failed. ${err.message}`;
  }
  updateTrackerResults();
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
    body = `
      <form class="ops-tracker-search" data-ops-tracker-form>
        <input type="search" class="ops-input-sm" placeholder="Search ID or text" aria-label="Search issues"
          value="${esc(STATE.trackerQuery)}" data-ops-field="tracker-q">
        <button type="submit" class="btn btn-sm">Find</button>
        <select class="ops-select" data-ops-field="tracker-prefix" aria-label="Issue prefix">
          <option value="">All prefixes</option>
          ${["G", "AI", "H", "S", "I", "R", "GH"].map((p) => `<option value="${p}" ${STATE.trackerPrefix === p ? "selected" : ""}>${p}-*</option>`).join("")}
        </select>
        <select class="ops-select" data-ops-field="tracker-status" aria-label="Issue status">
          <option value="">All statuses</option>
          <option value="open" ${STATE.trackerStatus === "open" ? "selected" : ""}>Open</option>
          <option value="resolved" ${STATE.trackerStatus === "resolved" ? "selected" : ""}>Resolved</option>
        </select>
      </form>
      <div data-tracker-results>${trackerResults()}</div>`;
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
    STATE.rightTab === "tracker" && !STATE.selectedIssue ? searchTracker(STATE.trackerOffset) : null,
  ]);
  if (!root.isConnected) return;
  drawOpsPage();
  drawOpsDrawer();
}

function renderOpsToolbarInner(ov) {
  const gpu = ov.gpu_slots || { used: 0, cap: 12, active_runs: 0, ai_sessions: 0 };
  const cert = ov.certified_build;
  return `
          ${ov.bridge ? tag(ov.bridge.host_live ? `Bridge: :${ov.bridge.host_port}` : "Bridge: Offline", { tone: ov.bridge.host_live ? "success" : "warning", title: `Scheduled Task: ${ov.bridge.service_task || "viblivion-qa-bridge"}` }) : ""}
          ${cert ? tag(`Certified: #${cert.build_id}${cert.label ? ` · ${cert.label}` : ""}`, { tone: "success" }) : ""}
          ${tag(`GPU Slots: ${gpu.used} / ${gpu.cap}`, { tone: gpu.used >= 11 ? "warning" : "info", title: `${gpu.ai_sessions} AI play + ${gpu.active_runs} QA runs` })}`;
}

let deferredPage;
function drawOpsPage(background = false) {
  const root = STATE.pageRoot;
  if (!root || !root.isConnected || !STATE.overview) return;
  const ov = STATE.overview;

  // Keep filter focus and scroll positions across live updates.
  const existingPage = root.querySelector(".ops-page");
  if (existingPage) {
    if (background && window.__vibqaPointerActive?.()) {
      clearTimeout(deferredPage);
      deferredPage = setTimeout(() => drawOpsPage(true), 150);
      return;
    }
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
      // Tracker results update independently. Leave controls and previews intact on live events.
      if (STATE.rightTab === "tracker" && colRight.querySelector("[data-tracker-results]")) return;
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
        <div class="ops-col-right">
          ${renderRightPane(ov)}
        </div>
      </div>
    </div>`;
}

// The sidebar belongs to the app shell, so route changes never replace its composer.
function updateChatToggle() {
  const toggle = document.getElementById("ops-chat-toggle");
  if (!toggle) return;
  const running = STATE.overview?.leads?.some((lead) => lead.status === "running");
  toggle.querySelector(".ops-dot").classList.toggle("is-running", Boolean(running));
}

function installChatSidebar() {
  let host = document.getElementById("ops-drawer-root");
  if (!host) {
    host = document.createElement("div");
    host.id = "ops-drawer-root";
    (document.getElementById("app-shell") || document.body).append(host);
  }
  host.innerHTML = `
    <button id="ops-chat-toggle" type="button" title="Open chat (Ctrl+.)" aria-label="Open chat"
      aria-controls="ops-drawer-panel"><span class="ops-dot"></span>Chat</button>
    <div class="ops-splitter" role="separator" aria-orientation="vertical" tabindex="0"
      aria-label="Chat width" aria-controls="ops-drawer-panel"
      title="Drag or use arrow keys to resize chat. Double-click to reset."></div>
    <aside id="ops-drawer-panel" aria-label="Agent chat"></aside>`;
  host.querySelector("button").addEventListener("click", () => toggleOpsDrawer(true));
  const divider = host.querySelector(".ops-splitter");
  const nav = document.querySelector(".app-nav");
  const storageKey = "vibqa.ops.chatWidth";
  const defaultWidth = 440;
  let preferred = Number(localStorage.getItem(storageKey)) || defaultWidth;
  let width;
  let drag = null;

  function resize(requested = preferred) {
    const available = host.parentElement.clientWidth - (nav?.offsetWidth || 0);
    const min = 344;
    const max = Math.max(min, Math.min(available - 600, Math.floor(available * 0.58)));
    width = Math.max(min, Math.min(max, Math.round(requested)));
    host.style.setProperty("--chat-width", `${width}px`);
    divider.setAttribute("aria-valuemin", min);
    divider.setAttribute("aria-valuemax", max);
    divider.setAttribute("aria-valuenow", width);
    divider.setAttribute("aria-valuetext", `${width} pixels`);
    const box = host.querySelector(".ops-transcript");
    if (box && STATE.drawerOpen && getScrollState(box.dataset.opsTranscript).pinnedBottom) {
      box.scrollTop = box.scrollHeight;
    }
  }
  function saveWidth() {
    preferred = width;
    localStorage.setItem(storageKey, String(width));
  }
  divider.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0 || drag) return;
    divider.setPointerCapture(ev.pointerId);
    drag = { id: ev.pointerId, x: ev.clientX, width };
    divider.classList.add("is-dragging");
  });
  divider.addEventListener("pointermove", (ev) => {
    if (drag?.id === ev.pointerId) resize(drag.width + drag.x - ev.clientX);
  });
  divider.addEventListener("lostpointercapture", (ev) => {
    if (drag?.id !== ev.pointerId) return;
    drag = null;
    divider.classList.remove("is-dragging");
    saveWidth();
  });
  divider.addEventListener("dblclick", () => {
    localStorage.removeItem(storageKey);
    preferred = defaultWidth;
    resize();
  });
  divider.addEventListener("keydown", (ev) => {
    const step = ev.shiftKey ? 64 : 16;
    const sizes = { ArrowLeft: width + step, ArrowRight: width - step, Home: 0, End: Infinity };
    if (!Object.hasOwn(sizes, ev.key)) return;
    ev.preventDefault();
    resize(sizes[ev.key]);
    saveWidth();
  });
  const observer = new ResizeObserver(() => resize());
  observer.observe(host.parentElement);
  if (nav) observer.observe(nav);
  resize();
}

function drawOpsDrawer() {
  const host = document.getElementById("ops-drawer-root");
  if (!host) return;
  host.classList.toggle("is-open", STATE.drawerOpen);
  updateChatToggle();
  if (!STATE.drawerOpen || !STATE.overview) return;
  const panel = host.querySelector("#ops-drawer-panel");
  const lead = resolveActiveLead(STATE.overview);
  const existing = panel.querySelector(".ops-chat-shell");
  if (existing && existing.dataset.chatLead === lead.lead_id) {
    patchChatShellInPlace(existing, STATE.overview);
  } else {
    panel.innerHTML = renderChatPane(STATE.overview);
    const box = panel.querySelector(".ops-transcript");
    transcriptNodes.set(box, new Map());
    syncTranscriptMessagesInPlace(box, lead.lead_id);
    if (!getScrollState(lead.lead_id).pinnedBottom) applyTranscriptScroll(box, lead.lead_id);
  }
  syncOpsDrawerRoute(STATE.currentRouteTab);
}

export function toggleOpsDrawer(force) {
  STATE.drawerOpen = typeof force === "boolean" ? force : !STATE.drawerOpen;
  localStorage.setItem("vibqa.ops.sidebarOpen", STATE.drawerOpen ? "1" : "0");
  drawOpsDrawer();
  if (STATE.drawerOpen) {
    document.querySelector("#ops-drawer-panel textarea.ops-input")?.focus();
    Promise.all([ensureOverview(false), ensureLeadHistory(STATE.activeLeadId)]).then(drawOpsDrawer).catch(() => {});
  } else {
    document.getElementById("ops-chat-toggle")?.focus();
  }
}

export function syncOpsDrawerRoute(activeTab) {
  STATE.currentRouteTab = activeTab;
  const panel = document.getElementById("ops-drawer-panel");
  const chip = panel?.querySelector(".ops-ctx-chip");
  if (!chip) return;
  const ctx = activeTab === "ops" ? null : currentRouteContext();
  chip.hidden = !ctx;
  const code = chip.querySelector("code");
  if (code.textContent !== (ctx?.label || "")) code.textContent = ctx?.label || "";
  panel.querySelector('[data-ops-do="expand-ops"]').classList.toggle("hidden", activeTab === "ops");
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

function refreshVisibleSurfaces(background = false) {
  if (STATE.currentRouteTab === "ops" && STATE.pageRoot?.isConnected) {
    drawOpsPage(background);
  }
  if (STATE.drawerOpen) {
    drawOpsDrawer();
  }
  updateOpsNavBadges();
}

async function handleOpsClick(ev) {
  const documentLink = ev.target.closest(".ops-msg-body [data-doc-href]");
  if (documentLink) return previewChatDocument(documentLink);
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
  } else if (action === "force-queued" || action === "steer-queued") {
    const method = action === "steer-queued" ? "steer" : "force";
    if (method === "force" && !window.confirm("Stop Antigravity's current task and run this queued message first? The interrupted task will not resume automatically.")) return;
    const { lead, message, turn } = btn.dataset;
    btn.disabled = true;
    try {
      await apiPost(`/api/ops/chat/${encodeURIComponent(lead)}/queued/${message}/${method}?expected_turn_id=${turn}`);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
      await Promise.allSettled([ensureOverview(false), ensureLeadHistory(lead)]);
      refreshVisibleSurfaces();
    }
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
    if (STATE.rightTab === "tracker" && !STATE.selectedIssue) await searchTracker(STATE.trackerOffset);
  } else if (action === "peek-worker") {
    STATE.selectedWorker = await apiGet(`/api/ops/workers/${encodeURIComponent(btn.dataset.worker)}`);
    refreshVisibleSurfaces();
  } else if (action === "tracker-prev" || action === "tracker-next") {
    const step = action === "tracker-next" ? TRACKER_PAGE_SIZE : -TRACKER_PAGE_SIZE;
    await searchTracker(Math.max(0, STATE.trackerOffset + step));
  } else if (action === "open-issue") {
    const request = ++trackerRequest;
    STATE.trackerScroll = btn.closest(".ops-right-body").scrollTop;
    try {
      const issue = await apiGet(`/api/ops/tracker/${encodeURIComponent(btn.dataset.issue)}`);
      if (request !== trackerRequest) return;
      STATE.selectedIssue = issue;
      updateTrackerResults();
    } catch (err) {
      if (request === trackerRequest) showToast(err.message, "error");
    }
  } else if (action === "close-issue") {
    STATE.selectedIssue = null;
    updateTrackerResults(STATE.trackerScroll);
  } else if (action === "dismiss-inc") {
    await apiPost(`/api/ops/incidents/${encodeURIComponent(btn.dataset.inc)}`, { status: "dismissed" });
    await ensureOverview(false);
    refreshVisibleSurfaces();
  } else if (action === "new-work-order") {
    openNewWorkOrderModal();
  } else if (action === "close-drawer") {
    toggleOpsDrawer(false);
  } else if (action === "expand-ops") {
    window.location.hash = "#ops";
  }
}

async function handleOpsSubmit(ev) {
  const trackerForm = ev.target.closest("[data-ops-tracker-form]");
  if (trackerForm) {
    ev.preventDefault();
    await searchTracker();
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
  const attach = ctxCheck?.checked;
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
        .then(() => refreshVisibleSurfaces(true)).catch(() => {});
    }
    return;
  }
  if (topic === "ops_chat_message" || topic === "ops_chat_delta") {
    const msg = payload?.message;
    if (msg && msg.lead_id) {
      const list = STATE.messagesByLead.get(msg.lead_id) || new Map();
      const previous = list.get(msg.id);
      if (previous?.updated_at > msg.updated_at) return;
      const merged = msg.partial && previous ? { ...previous, ...msg } : msg;
      list.set(msg.id, merged);
      STATE.messagesByLead.set(msg.lead_id, list);
      STATE.pendingMsgs.set(`${msg.lead_id}:${msg.id}`, merged);
      // Coalesce rapid deltas onto the next animation frame without dropping multi-lead updates
      if (!STATE.rafScheduled) {
        STATE.rafScheduled = true;
        requestAnimationFrame(() => {
          STATE.rafScheduled = false;
          const batch = [...STATE.pendingMsgs.values()];
          STATE.pendingMsgs.clear();
          for (const item of batch) {
            const current = STATE.messagesByLead.get(item.lead_id)?.get(item.id);
            if (current) patchStreamingTranscriptInPlace(item.lead_id, current);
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
    refreshVisibleSurfaces(true);
    return;
  }
  // Queue / lease / incident updates: patch side columns & chrome in place (never resets transcript scroll or draft!)
  ensureOverview(false).then(() => {
    refreshVisibleSurfaces(true);
  }).catch(() => {});
}

function patchStreamingTranscriptInPlace(leadId, msg) {
  const box = document.getElementById("ops-drawer-panel")?.querySelector(".ops-transcript");
  if (box?.dataset.opsTranscript === leadId && patchMessage(box, msg) && getScrollState(leadId).pinnedBottom) {
    applyTranscriptScroll(box, leadId);
  }
}

let drawerInitialized = false;
export function initOpsDrawer() {
  if (drawerInitialized) return;
  drawerInitialized = true;
  installChatSidebar();
  installMarkdownCopyHandler();

  document.addEventListener("toggle", onThoughtsToggle, true);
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
    if (ev.target.dataset?.opsField === "attach-ctx") STATE.attachContext = ev.target.checked;
    const field = ev.target.dataset?.opsField;
    if (field === "tracker-prefix" || field === "tracker-status") {
      if (field === "tracker-prefix") STATE.trackerPrefix = ev.target.value;
      else STATE.trackerStatus = ev.target.value;
      searchTracker();
      return;
    }
    const filter = ev.target.dataset?.orderFilter;
    if (filter === "status") STATE.orderStatus = ev.target.value;
    else if (filter === "queue") STATE.orderQueue = ev.target.value;
    else return;
    updateQueueResults(ev.target.closest(".ops-right-body"), STATE.overview);
  });
  document.addEventListener("input", (ev) => {
    if (ev.target.dataset?.opsField === "tracker-q") {
      STATE.trackerQuery = ev.target.value;
      ++trackerRequest;
      clearTimeout(trackerTimer);
      trackerTimer = setTimeout(searchTracker, 250);
      return;
    }
    const ta = ev.target.closest?.("textarea[data-ops-input]");
    if (ta) STATE.draftByLead.set(ta.dataset.opsInput, ta.value);
  });
  document.addEventListener("keydown", (ev) => {
    if ((ev.ctrlKey || ev.metaKey) && ev.key === ".") {
      ev.preventDefault();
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

  ensureOverview(false).then(async () => {
    if (STATE.drawerOpen) await ensureLeadHistory(STATE.activeLeadId);
    drawOpsDrawer();
  }).catch(updateChatToggle);

  setInterval(() => {
    document.querySelectorAll("[data-ops-heartbeat]").forEach((el) => {
      const created = el.getAttribute("data-created") || "";
      const updated = el.getAttribute("data-updated") || created;
      const count = Number.parseInt(el.getAttribute("data-tool-count") || "0", 10) || 0;
      const lastTool = el.getAttribute("data-last-tool") || "";
      patchHtml(el, formatHeartbeatInner(created, updated, count, lastTool));
    });
  }, 1000);
}
