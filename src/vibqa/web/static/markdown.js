/**
 * Local GFM Markdown + DOMPurify renderer for AI Lead responses and issue pages.
 * Uses vendored `marked@18.4.4` and `dompurify@3.5.2` (100% offline/localhost, zero CDN).
 */

import DOMPurify from "./vendor/dompurify.esm.js";
import { Marked, Renderer } from "./vendor/marked.esm.js";

function escAttr(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

const baseRenderer = new Renderer();

const options = {
  gfm: true,
  breaks: true,
  renderer: {
    code({ text, lang }) {
      const cleanLang = String(lang || "").trim().split(/\s+/)[0].slice(0, 32);
      const label = cleanLang || "code";
      return (
        `<div class="md-code-block">` +
        `<div class="md-code-head">` +
        `<span class="md-code-lang mono">${escAttr(label)}</span>` +
        `<button type="button" class="md-copy-btn" data-md-copy title="Copy code">Copy</button>` +
        `</div>` +
        `<pre class="md-code-pre"><code class="language-${escAttr(label)}">${escAttr(text)}</code></pre>` +
        `</div>`
      );
    },
    table(token) {
      const html = baseRenderer.table.call(this, token);
      return `<div class="md-table-wrap">${html}</div>`;
    },
  },
};

const mdInstance = new Marked(options);
const documentLinks = {
  renderer: {
    link(token) {
      // Never grant file: navigation to the browser. Only the server can resolve a chat link.
      const href = token.href;
      if (/^(?:file:\/\/\/|[a-z]:[\\/])/i.test(href) ||
          (!/^(?:[a-z]+:|\/\/)/i.test(href) && /\.(?:md|markdown|json|txt|py|png|jpe?g|gif|webp|log)(?:#.*)?$/i.test(href))) {
        return `<button type="button" class="ops-doc-link" data-doc-href="${escAttr(href)}">` +
          `${this.parser.parseInline(token.tokens)}</button>`;
      }
      return baseRenderer.link.call(this, token);
    },
  },
};
const documentInstance = new Marked(options, documentLinks);
const previewInstance = new Marked(options, documentLinks, {
  renderer: {
    // Keep raw HTML and embedded resources in a file from acting as WebUI controls or requests.
    html({ text }) { return escAttr(text); },
    image({ text }) { return escAttr(text); },
  },
});

export function renderDocument(text) {
  return DOMPurify.sanitize(previewInstance.parse(text), PURIFY_CFG);
}

DOMPurify.addHook("afterSanitizeAttributes", (node) => {
  if (node.tagName === "A") {
    const href = node.getAttribute("href") || "";
    if (/^https?:\/\//i.test(href)) {
      node.setAttribute("target", "_blank");
      node.setAttribute("rel", "noopener noreferrer");
    }
  }
});

const PURIFY_CFG = {
  USE_PROFILES: { html: true },
  ADD_TAGS: ["details", "summary", "kbd"],
  ADD_ATTR: ["open", "target", "rel", "data-md-copy", "align"],
};

const CACHE = new Map();
const MAX_CACHE = 160;

function closeStreamingCodeFence(raw) {
  // If a response is mid-stream inside an unclosed ``` fence, close it virtually for clean live rendering.
  const matches = raw.match(/^ {0,3}(?:`{3,}|~{3,})/gm);
  if (matches && matches.length % 2 === 1) {
    return `${raw}\n\`\`\``;
  }
  return raw;
}

export function renderMarkdown(rawText, { streaming = false, documents = false } = {}) {
  const src = String(rawText ?? "");
  if (!src.trim()) return "";
  const key = streaming ? null : `${documents ? "doc" : "md"}:${src}`;
  const hit = CACHE.get(key);
  if (hit !== undefined) return hit;

  const prepared = streaming ? closeStreamingCodeFence(src) : src;
  let dirty = "";
  try {
    dirty = String((documents ? documentInstance : mdInstance).parse(prepared) || "");
  } catch {
    dirty = `<pre>${escAttr(src)}</pre>`;
  }
  const clean = DOMPurify.sanitize(dirty, PURIFY_CFG);

  if (streaming) return clean;
  if (CACHE.size >= MAX_CACHE) {
    const oldest = CACHE.keys().next().value;
    CACHE.delete(oldest);
  }
  CACHE.set(key, clean);
  return clean;
}

let copyHookInstalled = false;
export function installMarkdownCopyHandler() {
  if (copyHookInstalled || typeof document === "undefined") return;
  copyHookInstalled = true;
  document.addEventListener("click", (ev) => {
    const btn = ev.target?.closest?.("[data-md-copy]");
    if (!btn) return;
    const block = btn.closest(".md-code-block");
    const code = block?.querySelector("pre code")?.textContent ?? "";
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(code).then(() => {
      const prev = btn.textContent;
      btn.textContent = "Copied!";
      btn.classList.add("is-copied");
      setTimeout(() => {
        btn.textContent = prev || "Copy";
        btn.classList.remove("is-copied");
      }, 1200);
    }).catch(() => {});
  });
}
