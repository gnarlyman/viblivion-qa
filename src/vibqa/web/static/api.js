/** Shared HTTP, SSE, formatting, and DOM helpers for viblivion-qa WebUI. */

export function esc(value) {
  const s = value === null || value === undefined ? "" : String(value);
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export async function apiGet(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) {
    const msg = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${msg}`);
  }
  return res.json();
}

export async function apiPost(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const msg = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${msg}`);
  }
  return res.json();
}

const HUMAN_LABELS = {
  CLEAN_MATCH: "Clean Match",
  NEAR_MATCH: "Near Match",
  PARTIAL_MATCH: "Partial Match",
  DIVERGED: "Diverged",
  "STATE/SYSTEM FAILURE": "System / State Fail",
  LOCALIZED_DIFF: "Localized Diff",
  TIMING_DRIFT: "Timing Drift",
  VISUAL_REGRESSION: "Visual Regression",
  MATCH: "Match",
  INTENTIONAL: "Intentional",
  KNOWN_BUG: "Known Bug",
  NEW_DIFF: "Needs Review",
  REGRESSION: "Regression",
  UNDIFFED: "Pending Diff",
  LEGACY: "Legacy Diff",
  confirmed: "Confirmed",
  unconfirmed: "Unconfirmed",
  needs_work: "Needs Work",
  invalid: "Invalid",
};

export function humanizeStatus(status) {
  if (!status) return "—";
  const s = String(status);
  return HUMAN_LABELS[s] || s.replaceAll("_", " ");
}

export function badge(status, label = null) {
  const norm = String(status || "muted")
    .toLowerCase()
    .replaceAll("/", "_")
    .replaceAll(" ", "_");
  const text = label !== null && label !== undefined ? String(label) : humanizeStatus(status);
  return `<span class="badge badge-${esc(norm)}">${esc(text)}</span>`;
}

export function thumbUrl(sha) {
  if (!sha) return "";
  return `/api/artifacts/${ encodeURIComponent(sha) }/thumb`;
}

export function fmtPct(val, digits = 1) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  return `${Number(val).toFixed(digits)}%`;
}

export function pctColorVar(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "var(--muted)";
  const n = Number(val);
  if (n >= 98.0) return "var(--emerald)";
  if (n >= 92.0) return "var(--cyan)";
  if (n >= 80.0) return "var(--amber)";
  return "var(--coral)";
}

export function fmtTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return esc(iso);
  return d.toLocaleString();
}

export function fmtRelative(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return esc(iso);
  const diffSec = Math.round((Date.now() - d.getTime()) / 1000);
  if (diffSec < 10) return "just now";
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 14) return `${diffDay}d ago`;
  return d.toLocaleDateString();
}

export function workerBadge(worker) {
  if (!worker || !worker.online) {
    return badge("fail", "Worker: Offline");
  }
  if (worker.state === "running") {
    const phase = worker.phase ? ` · ${worker.phase}` : "";
    const job = worker.current_job_id ? ` #${worker.current_job_id}` : "";
    return badge("running", `Worker: Running${job}${phase}`);
  }
  return badge("ok", "Worker: Idle");
}

export function showToast(message, kind = "info", action = null) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = "toast";
  const actionHtml = action?.href
    ? ` <a class="mono" style="margin-left:8px;font-weight:600;" href="${esc(action.href)}">${esc(action.label || "Open")}</a>`
    : "";
  el.innerHTML = `${badge(kind, kind.toUpperCase())} <span>${esc(message)}</span>${actionHtml}`;
  root.appendChild(el);
  setTimeout(() => el.remove(), action?.href ? 6500 : 3800);
}

export function openModal(html) {
  const root = document.getElementById("modal-root");
  if (!root) return;
  root.innerHTML = `<div class="modal-card">${html}</div>`;
  root.classList.remove("hidden");
  root.onclick = (e) => {
    if (e.target === root) closeModal();
  };
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (!root) return;
  root.classList.add("hidden");
  root.innerHTML = "";
}

export function parseHash() {
  const raw = (location.hash || "#overview").slice(1);
  const [routePart, queryPart] = raw.split("?", 2);
  const tab = (routePart || "overview").split("/")[0] || "overview";
  const params = new URLSearchParams(queryPart || "");
  return { tab, params };
}

export function setHash(tab, paramsObj = null) {
  if (!paramsObj) {
    location.hash = `#${tab}`;
    return;
  }
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(paramsObj)) {
    if (v !== null && v !== undefined && v !== "") sp.set(k, String(v));
  }
  const q = sp.toString();
  location.hash = q ? `#${tab}?${q}` : `#${tab}`;
}

export function replaceHashQuiet(tab, paramsObj = null) {
  let next = `#${tab}`;
  if (paramsObj) {
    const sp = new URLSearchParams();
    for (const [k, v] of Object.entries(paramsObj)) {
      if (v !== null && v !== undefined && v !== "") sp.set(k, String(v));
    }
    const q = sp.toString();
    if (q) next = `#${tab}?${q}`;
  }
  if (location.hash !== next) {
    history.replaceState(null, "", next);
  }
}

export function startSse(onEvent, onStatus) {
  let es = null;
  let retryMs = 1000;
  let closed = false;

  const connect = () => {
    if (closed) return;
    es = new EventSource("/api/events");
    es.onopen = () => {
      retryMs = 1000;
      onStatus("live", "Live SSE");
    };
    es.onerror = () => {
      onStatus("offline", "Reconnecting...");
      es.close();
      setTimeout(connect, retryMs);
      retryMs = Math.min(15000, retryMs * 1.8);
    };
    for (const topic of [
      "ready",
      "scenario_status",
      "ledger_classified",
      "job_queued",
      "job_started",
      "job_stage",
      "job_finished",
      "job_cancelled",
      "run_progress",
      "run_finished",
      "compare_finished",
      "build_finished",
      "doctor_refreshed",
    ]) {
      es.addEventListener(topic, (ev) => {
        try {
          onEvent(topic, JSON.parse(ev.data));
        } catch {
          onEvent(topic, {});
        }
      });
    }
  };

  connect();
  return () => {
    closed = true;
    if (es) es.close();
  };
}

export function parseIniOverridesText(text) {
  const raw = String(text || "");
  if (!raw.trim()) {
    return { overrides: {}, count: 0, error: null };
  }
  const byKey = new Map();
  const lines = raw.split(/\r?\n/);
  for (let idx = 0; idx < lines.length; idx++) {
    const line = lines[idx].trim();
    if (!line || line.startsWith("#") || line.startsWith(";")) continue;
    const eqPos = line.indexOf("=");
    if (eqPos <= 0) {
      return { overrides: {}, count: 0, error: `Line ${idx + 1}: expected Section:Key=Value` };
    }
    const lhs = line.slice(0, eqPos).trim();
    const val = line.slice(eqPos + 1).trim();
    const colonPos = lhs.indexOf(":");
    if (colonPos <= 0 || colonPos === lhs.length - 1) {
      return { overrides: {}, count: 0, error: `Line ${idx + 1}: expected Section:Key=Value` };
    }
    const sec = lhs.slice(0, colonPos).trim();
    const key = lhs.slice(colonPos + 1).trim();
    if (!sec || !key || sec.includes("[") || sec.includes("]") || key.includes(":")) {
      return { overrides: {}, count: 0, error: `Line ${idx + 1}: malformed section/key` };
    }
    if (sec.toLowerCase() === "general" && key.toLowerCase() === "busemygamesdirectory") {
      return {
        overrides: {},
        count: 0,
        error: `Line ${idx + 1}: General:bUseMyGamesDirectory is not allowed`,
      };
    }
    byKey.set(`${sec.toLowerCase()}:${key.toLowerCase()}`, [`${sec}:${key}`, val]);
  }
  const overrides = {};
  for (const [k, v] of byKey.values()) {
    overrides[k] = v;
  }
  return { overrides, count: Object.keys(overrides).length, error: null };
}

export function buildRunSettingsPayload({ lock60 = false, useShim = false, iniText = "", includeFps = true } = {}) {
  const parsed = parseIniOverridesText(iniText);
  if (parsed.error) {
    return { patch: null, error: parsed.error, count: 0 };
  }
  const patch = {};
  if (includeFps && useShim) {
    patch.harness_mode = "shim";
  } else if (includeFps && lock60) {
    patch.parity_fps = 60;
  }
  if (parsed.count > 0) {
    patch.ini_overrides = parsed.overrides;
  }
  return { patch, error: null, count: parsed.count };
}
