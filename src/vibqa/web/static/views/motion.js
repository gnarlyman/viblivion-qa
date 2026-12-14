/** Browse locally generated frame-by-frame comparisons without running a game. */
import { apiGet, esc, pageHeader, parseHash } from "../api.js";

// Sandboxed reports have an opaque origin. Only accept numeric selections
// from the current player, and build both links from our own catalog.
window.addEventListener("message", event => {
  const data = event.data;
  if (data?.type !== "motion-selection") return;
  const player = document.querySelector("iframe.motion-player");
  if (!player || event.source !== player.contentWindow || parseHash().tab !== "motion") return;
  const { runs, frame } = data;
  if (!Array.isArray(runs) || runs.length !== 2 ||
      ![...runs, frame].every(n => Number.isSafeInteger(n) && n > 0)) return;
  const target = `pair=${runs.join(",")}&frame=${frame}`;
  const hash = `#motion?lab=${encodeURIComponent(player.dataset.lab)}&${target}`;
  // Changing location.hash would rebuild the player and discard its buffer.
  if (location.hash !== hash) history.replaceState(history.state, "", hash);
  player.parentElement.querySelector("[data-open-motion]").href = player.src.split("#")[0] + "#" + target;
});

export async function renderMotion(root) {
  const { params } = parseHash();
  const refresh = '<button class="btn" data-refresh>Refresh</button>';
  function header(subtitle, actions = refresh) {
    root.innerHTML = pageHeader({ title: "Motion Lab", subtitle, actions });
    root.querySelector("[data-refresh]").onclick = () => renderMotion(root);
  }

  let catalog;
  try {
    catalog = await apiGet("/api/motion");
  } catch (err) {
    header(String(err).includes("404")
      ? "The running QA server needs a restart to load Motion Lab."
      : "Could not load local recordings. Check the QA server and try again.");
    return;
  }
  const { labs, latest } = catalog;
  if (!labs.length) {
    header("No motion recordings found.");
    root.insertAdjacentHTML("beforeend", `<section class="card">
      <h2>Generate a local review</h2>
      <p>Use the capture and analysis steps in <code>tools/motion_lab/README.md</code>.
      Save <code>motion/review.html</code> under the QA artifacts folder or one of its
      <code>scratch</code> project folders, then refresh this page.</p>
    </section>`);
    return;
  }

  const selected = labs.find(item => item.id === params.get("lab"));
  const pair = params.get("pair");
  const number = params.get("frame");
  if (pair && !selected) {
    header("The recording set in this link is unavailable.");
    return;
  }
  const lab = selected || latest || labs[0];
  const target = pair ? "#pair=" + encodeURIComponent(pair) + "&frame=" + encodeURIComponent(number || "1") : "";
  const viewer = lab.review_url + target;
  const selector = labs.length > 1 ? `<select class="motion-picker" aria-label="Recording set">${labs.map(item =>
    `<option value="${esc(item.id)}"${item.id === lab.id ? " selected" : ""}>${esc(item.label)}</option>`).join("")}</select>` : "";
  const subtitle = [lab.label, Number.isInteger(lab.runs) ? lab.runs.toLocaleString() + " recordings" : "",
    Number.isInteger(lab.pairs) ? lab.pairs.toLocaleString() + " comparisons" : ""].filter(Boolean).join(" · ");
  header(subtitle, `${selector}${refresh}<a class="btn" data-open-motion href="${esc(viewer)}" target="_blank" rel="noopener">Open in new tab ↗</a>`);
  const picker = root.querySelector(".motion-picker");
  if (picker) picker.onchange = () => { location.hash = "#motion?lab=" + encodeURIComponent(picker.value); };

  const frame = document.createElement("iframe");
  frame.dataset.lab = lab.id;
  frame.className = "motion-player";
  frame.title = "Compare motion recordings";
  frame.sandbox = "allow-scripts";
  frame.src = viewer;
  root.append(frame);
}
