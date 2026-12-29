import { esc } from "../api.js";
import { renderDocument } from "../markdown.js";

// Keep the transcript and draft in place. A nested document gets its own scroll position.
export function previewChatDocument(link) {
  const message = link.closest(".ops-msg.is-assistant[data-msg-id]");
  if (!message) return;
  const dialog = document.createElement("dialog");
  dialog.className = "ops-doc";
  dialog.setAttribute("aria-labelledby", "ops-doc-title");
  dialog.innerHTML = `
    <header>
      <button type="button" class="btn btn-sm" data-back hidden>← Back</button>
      <span class="ops-doc-kind mono"></span>
      <h2 id="ops-doc-title"></h2>
      <button type="button" class="icon-btn" autofocus aria-label="Close preview">&times;</button>
    </header>
    <section tabindex="0" aria-live="polite"></section>`;
  const title = dialog.querySelector("h2");
  const kind = dialog.querySelector(".ops-doc-kind");
  const body = dialog.querySelector("section");
  const back = dialog.querySelector("[data-back]");
  const history = [];
  let pending;

  function display(entry) {
    title.textContent = entry.name;
    kind.textContent = entry.kind === "markdown" ? "MD" : entry.kind.toUpperCase();
    back.hidden = history.length < 2;
    body.replaceChildren(entry.view);
    body.scrollTop = entry.scroll || 0;
  }

  async function open(button) {
    pending?.abort();
    const request = new AbortController();
    pending = request;
    if (history.length) history.at(-1).scroll = body.scrollTop;
    const view = document.createElement("div");
    view.textContent = "Loading document…";
    const entry = { href: button.dataset.docHref, name: button.textContent, kind: "file", view };
    history.push(entry);
    display(entry);
    try {
      const res = await fetch("/api/ops/document", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message_id: Number(message.dataset.msgId), links: history.map(e => e.href) }),
        signal: request.signal,
      });
      if (!res.ok) {
        const problem = await res.json().catch(() => null);
        view.textContent = typeof problem?.detail === "string" ? problem.detail
          : `Unable to load this preview (HTTP ${res.status}).`;
        return;
      }
      const doc = await res.json();
      if (request.signal.aborted) return;
      entry.name = doc.name;
      entry.kind = doc.kind;
      if (doc.kind === "image") {
        const image = new Image();
        image.alt = doc.name;
        image.onerror = () => { view.textContent = "The browser could not display this image."; };
        const zoom = document.createElement("button");
        zoom.type = "button";
        zoom.className = "ops-doc-image";
        zoom.title = "View at actual size";
        zoom.onclick = () => {
          zoom.title = zoom.classList.toggle("actual") ? "Fit image" : "View at actual size";
        };
        zoom.append(image);
        view.replaceChildren(zoom);
        image.src = doc.content;
      } else {
        view.className = "ops-md";
        view.innerHTML = doc.kind === "markdown" ? renderDocument(doc.content)
          : `<pre class="ops-doc-text">${esc(doc.content)}</pre>`;
      }
      display(entry);
    } catch {
      if (!request.signal.aborted) view.textContent = "Couldn’t load this document. Try opening it again.";
    }
  }

  back.onclick = () => {
    pending?.abort();
    history.pop();
    display(history.at(-1));
    body.focus();
  };
  dialog.querySelector(".icon-btn").onclick = () => dialog.close();
  dialog.onclick = (event) => {
    const next = event.target.closest("[data-doc-href]");
    if (next) {
      body.focus();
      open(next);
    } else if (event.target === dialog) {
      const r = dialog.getBoundingClientRect();
      if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom)
        dialog.close();
    }
  };
  dialog.onclose = () => {
    pending?.abort();
    dialog.remove();
  };
  document.body.append(dialog);
  dialog.showModal();
  open(link);
}
