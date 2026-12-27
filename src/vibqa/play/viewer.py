"""Self-refreshing timeline.html for a play session (spec section 9). Opens from disk; no server."""

from __future__ import annotations

import html
import io
import json
import os
from pathlib import Path
from typing import Any

from PIL import Image

QUALITY, METHOD = 80, 2  # 39 KB and 13 ms a picture. The slower methods make it 1 KB smaller


def bmp_to_png(bmp: Path, png: Path) -> bool:
    """Convert a shim capture to PNG (opaque RGB). False when the BMP is missing or unreadable. The file is
    written in one go at the end: a page may be waiting for it (AI-640)."""
    whole = io.BytesIO()
    try:
        with Image.open(bmp) as im:
            im.convert("RGB").save(whole, format="PNG", optimize=False)
        png.write_bytes(whole.getbuffer())
        return True
    except (OSError, ValueError):
        return False


def bmp_to_webp(bmp: Path, webp: Path) -> bool:
    """The same as a tenth of the size and in half the time (H-520). For the record, not for comparisons."""
    whole = io.BytesIO()
    try:
        with Image.open(bmp) as im:
            im.convert("RGB").save(whole, format="WEBP", quality=QUALITY, method=METHOD)
        webp.write_bytes(whole.getbuffer())
        return True
    except (OSError, ValueError):
        return False


def on_disk(folder: Path, frame: str) -> str:
    """The file of a picture. The journals call every one `frames/tNNNN.png`. Most are .webp."""
    if frame.endswith(".png") and not (folder / frame).is_file() and (folder / f"{frame[:-3]}webp").is_file():
        return f"{frame[:-3]}webp"
    return frame


def _j(obj: Any) -> str:
    return html.escape(json.dumps(obj, indent=1, ensure_ascii=False))


def _short(obj: Any, n: int = 140) -> str:
    s = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    return html.escape(s if len(s) <= n else s[: n - 1] + "…")


def render_timeline(
    session_dir: Path, status: dict[str, Any], turns: list[dict[str, Any]], *, refresh: bool = True
) -> Path:
    """Write <session_dir>/timeline.html once (the session's after-the-fact record)."""
    d = Path(session_dir)
    last = turns[-1] if turns else None
    meta = '<meta http-equiv="refresh" content="2">' if refresh else ""
    latest_frame = status.get("latest_frame") and on_disk(d, status["latest_frame"])
    rows = []
    for t in reversed(turns):
        thumb = t.get("frame") and on_disk(d, t["frame"])
        img = (
            f'<a href="{html.escape(thumb)}"><img src="{html.escape(thumb)}" width="160"></a>'
            if thumb
            else ""
        )
        dec = t.get("decision") or {}
        res = t.get("result") or {}
        rows.append(
            "<tr>"
            f"<td>{t.get('turn')}</td><td>{html.escape(str(t.get('actor')))}</td>"
            f"<td>{img}</td>"
            f"<td><code>{_short(t.get('action'))}</code><br>"
            f"<i>{html.escape(str(dec.get('why') or ''))}</i></td>"
            f"<td>{html.escape(str(res.get('stop_reason', '')))}<br>{res.get('frames_run', '')} fr</td>"
            f"<td><code>{_short(res.get('delivered'))}</code></td>"
            f"<td><code>{_short(res.get('change'))}</code></td>"
            "</tr>"
        )
    cur_obs = (last or {}).get("model_obs_after") or status.get("model_obs")
    tokens = status.get("tokens") or {}
    cost = status.get("cost_usd")
    cost_text = "Unknown" if cost is None else f"${cost:.4f}"
    head = (
        f"<b>Goal:</b> {html.escape(str(status.get('goal_text', '')))}<br>"
        f"<b>Session:</b> {html.escape(str(status.get('session_id')))} &middot; "
        f"<b>State:</b> {html.escape(str(status.get('state')))} &middot; "
        f"<b>Driver:</b> {html.escape(str(status.get('driver')))} "
        f"({html.escape(str(status.get('model')))}) &middot; "
        f"<b>Turn:</b> {status.get('turn')} &middot; "
        f"<b>Virtual time:</b> {status.get('t_ms', 0) / 1000:.2f} s &middot; "
        f"<b>Tokens:</b> in {tokens.get('input', 0)} / out {tokens.get('output', 0)} "
        f"(cache r {tokens.get('cache_read', 0)}, w {tokens.get('cache_write', 0)}) &middot; "
        f"<b>Cost:</b> {cost_text}"
    )
    if status.get("verdict"):
        reasons = html.escape(str(status.get("verdict_reasons") or ""))
        head += f"<br><b>Verdict:</b> {html.escape(str(status['verdict']))} {reasons}"
    latest = f'<img src="{html.escape(latest_frame)}" width="640">' if latest_frame else "<i>no frame yet</i>"
    detail = ""
    if last:
        detail = (
            f"<h3>Last action (turn {last.get('turn')}, {html.escape(str(last.get('actor')))})</h3>"
            f"<pre>{_j(last.get('action'))}</pre>"
            f"<p><i>{html.escape(str((last.get('decision') or {}).get('why') or ''))}</i></p>"
            f"<h4>Compiled inputs</h4><pre>{html.escape(last.get('compiled') or '')}</pre>"
            f"<h4>Delivered</h4><pre>{_j((last.get('result') or {}).get('delivered'))}</pre>"
            f"<h4>State change</h4><pre>{_j((last.get('result') or {}).get('change'))}</pre>"
        )
    body = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">{meta}<title>vibqa play {html.escape(str(status.get("session_id")))}</title>
<style>
body {{ font: 13px system-ui, sans-serif; margin: 12px; }}
.top {{ display: flex; gap: 16px; align-items: flex-start; }}
pre {{ background: #f4f4f4; padding: 6px; max-width: 560px; overflow: auto; }}
table {{ border-collapse: collapse; margin-top: 12px; }}
td, th {{ border: 1px solid #ccc; padding: 3px 6px; vertical-align: top; }}
code {{ font-size: 11px; }}
</style></head><body>
<p>{head}</p>
<div class="top"><div>{latest}</div>
<div><h3>Current observation (model view)</h3><pre>{_j(cur_obs)}</pre>{detail}</div></div>
<table><tr><th>#</th><th>actor</th><th>frame</th><th>action / why</th><th>stop</th>
<th>delivered</th><th>change</th></tr>
{"".join(rows)}
</table></body></html>
"""
    out = d / "timeline.html"
    tmp = d / "timeline.html.tmp"
    tmp.write_text(body, encoding="utf-8")
    # Rendered once, at the end: a rename onto a name nothing holds yet (the file appears whole).
    os.rename(tmp, out)
    return out
