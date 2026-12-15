"""AI Sessions: read-only WebUI routes over the play session store (docs/AI_PLAY_DESIGN.md, "Live AI
Sessions page").

Built so that watching never costs the game or the WebUI anything noticeable:

* Only the last line of the session's append-only `status.jsonl` and `events.jsonl` and its write-once
  `manifest.json` / `result.json` are read, each again only when its size or mtime changes
  (vibqa.play.store). `turns.jsonl` (megabytes of raw observations) is never read here. No read can make
  a session's write fail: the session never renames or replaces a file a reader can see (H-192).
* Every JSON answer carries an ETag; a poll with `If-None-Match` that finds nothing new gets 304 with no
  body. The page polls only while visible, one request at a time.
* Frames are immutable once written, so their URLs are cached by the browser. Thumbnails and the live view
  are JPEGs scaled once and kept in a bounded in-memory cache.
* Nothing here writes to a session, waits on it, or touches the database: the game never waits on a
  reader, and a slow browser only sees fewer updates.
"""

from __future__ import annotations

import hashlib
import io
import stat
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from vibqa.play import store

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_FRAME_LIMIT = 4 * 1024 * 1024
_THUMB_WIDTHS = (160, 320, 640)
_THUMB_CACHE_MAX = 384
_SLOTS_TTL_S = 10.0  # tasklist is a process launch: at most one per 10 s for every viewer together
_LIST_TTL_S = 0.75
_RECENT_DEFAULT = 24
_TIMELINE_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'self'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def _local_file(root: Path, *parts: str) -> Path | None:
    """A regular file below root reached through ordinary directories only (no links or junctions)."""
    path = root
    try:
        for i, part in enumerate(parts):
            path /= part
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or (
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                return None
            want = stat.S_ISREG if i == len(parts) - 1 else stat.S_ISDIR
            if not want(info.st_mode):
                return None
    except OSError:
        return None
    return path


def _etag(*parts: Any) -> str:
    return '"' + hashlib.blake2s(repr(parts).encode(), digest_size=10).hexdigest() + '"'


def _json(request: Request, body: dict[str, Any], tag: str) -> Response:
    headers = {"ETag": tag, "Cache-Control": "no-cache"}
    if request.headers.get("if-none-match") == tag:
        return Response(status_code=304, headers=headers)
    return JSONResponse(body, headers=headers)


def _sig(p: Path) -> tuple[int, int]:
    try:
        st = p.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return 0, 0


def _frame_url(sid: str, frame: str | None, width: int | None = None) -> str | None:
    if not frame:
        return None
    name = str(frame).replace("\\", "/").rsplit("/", 1)[-1]
    if not store.FRAME_RE.match(name):
        return None
    return f"/api/ai/sessions/{sid}/frames/{name}" + (f"?w={width}" if width else "")


def _model_obs(d: Path, st: dict[str, Any]) -> dict[str, Any]:
    """The observation the model sees next: the newest event's (or a legacy status.json's)."""
    ev = store.last_event(d) or {}
    mo = ev.get("model_obs") or st.get("model_obs")
    return mo if isinstance(mo, dict) else {}


def _status_sig(d: Path) -> tuple[int, int]:
    p = store.status_path(d)
    return _sig(p) if p is not None else (0, 0)


def _card(d: Path) -> dict[str, Any] | None:
    """What a session tile shows: the current status line, the newest event's observation, result.json and
    the manifest label."""
    st = store.current_status(d)
    if not isinstance(st, dict):
        return None
    sid = d.name
    res = store.read_json_cached(d / "result.json")
    man = store.read_json_cached(d / "manifest.json")
    opts = (man or {}).get("options") or {} if isinstance(man, dict) else {}
    mo = _model_obs(d, st)
    last = mo.get("last") if isinstance(mo.get("last"), dict) else {}
    lres = last.get("result") if isinstance(last.get("result"), dict) else {}
    active = store.is_active(d, st)
    state = st.get("state")
    if not active and not isinstance(res, dict) and state != "finished":
        state = "lost"  # owner process gone without a result (killed)
    card: dict[str, Any] = {
        "session_id": sid,
        "active": active,
        "state": state,
        "label": opts.get("label") or None,
        "goal": st.get("goal"),
        "senses": opts.get("senses"),
        "driver": st.get("driver"),
        "model": st.get("model"),
        "turn": st.get("turn"),
        "max_turns": opts.get("max_turns"),
        "cost_usd": st.get("cost_usd"),
        "t_ms": st.get("t_ms"),
        "updated_at": st.get("updated_at"),
        "waiting_reason": st.get("waiting_reason"),
        "frame": _frame_url(sid, st.get("latest_frame")),
        "mode": mo.get("mode"),
        "hp": mo.get("hp"),
        "quest": (mo.get("quest") or {}).get("name") if isinstance(mo.get("quest"), dict) else None,
        "inventory": mo.get("inventory"),
        "guide_step": ((st.get("guidance") or {}).get("hint") or {}).get("step"),
        "last_action": last.get("action"),
        "last_outcome": lres.get("outcome") or st.get("stop_reason"),
    }
    if isinstance(res, dict):
        checks = res.get("judge_checks") if isinstance(res.get("judge_checks"), dict) else {}
        card.update(
            {
                "verdict": res.get("verdict"),
                "stop_reason": res.get("stop_reason"),
                "finished_at": res.get("finished_at"),
                "wall_s": res.get("wall_s"),
                "gate": checks.get("gate"),
                "model_turns": res.get("model_turns"),
                "cost_usd": res.get("cost_usd", card["cost_usd"]),
            }
        )
    return card


class _ThumbCache:
    def __init__(self, cap: int) -> None:
        self.cap = cap
        self.lock = threading.Lock()
        self.items: OrderedDict[tuple[str, int, int], bytes] = OrderedDict()

    def get(self, key: tuple[str, int, int]) -> bytes | None:
        with self.lock:
            v = self.items.get(key)
            if v is not None:
                self.items.move_to_end(key)
            return v

    def put(self, key: tuple[str, int, int], data: bytes) -> None:
        with self.lock:
            self.items[key] = data
            self.items.move_to_end(key)
            while len(self.items) > self.cap:
                self.items.popitem(last=False)


def register_ai_routes(app: FastAPI, artifacts_root: Path, *, max_total_games: int = 12) -> None:
    root = (artifacts_root / "ai_sessions").resolve()
    db_path = artifacts_root / "db" / "vibqa.sqlite"
    thumbs = _ThumbCache(_THUMB_CACHE_MAX)
    slots_cache: dict[str, Any] = {"at": 0.0, "value": None}
    list_cache: dict[str, Any] = {"at": 0.0, "key": None, "value": None}
    lock = threading.Lock()

    def slots() -> dict[str, Any]:
        with lock:
            if slots_cache["value"] is not None and time.monotonic() - slots_cache["at"] < _SLOTS_TTL_S:
                return slots_cache["value"]
        v = {**store.slots_in_use(root, db_path), "cap": max_total_games}
        with lock:
            slots_cache.update(at=time.monotonic(), value=v)
        return v

    def session_dir(sid: str) -> Path:
        if not store.SESSION_ID_RE.match(sid) or sid.startswith("_"):
            raise HTTPException(404, "Session not found")
        d = root / sid
        if all(_local_file(root, sid, name) is None for name in store.STATUS_FILES):
            raise HTTPException(404, "Session not found")
        return d

    @app.get("/api/ai/sessions")
    def ai_sessions(request: Request, recent: int = _RECENT_DEFAULT) -> Response:
        recent = max(0, min(200, int(recent)))
        now = time.monotonic()
        with lock:
            hit = (
                list_cache["value"]
                if list_cache["key"] == recent and now - list_cache["at"] < _LIST_TTL_S
                else None
            )
        if hit is None:
            active: list[dict[str, Any]] = []
            done: list[dict[str, Any]] = []
            sig: list[Any] = []
            for d in store.session_dirs(root):
                st_sig = (_status_sig(d), _sig(d / "events.jsonl"))
                card = _card(d)
                if card is None:
                    continue
                if card["active"]:
                    active.append(card)
                elif len(done) < recent:
                    done.append(card)
                else:
                    continue
                sig.append((d.name, st_sig, _sig(d / "result.json"), card["active"]))
            hit = {"active": active, "recent": done, "_sig": sig}
            with lock:
                list_cache.update(at=now, key=recent, value=hit)
        sl = slots()
        body = {"active": hit["active"], "recent": hit["recent"], "slots": sl}
        tag = _etag(hit["_sig"], sl.get("in_use"), sl.get("processes"), sl.get("sweep_reserved"))
        return _json(request, body, tag)

    @app.get("/api/ai/sessions/{sid}")
    def ai_session(request: Request, sid: str, since: int = -1, limit: int = 60) -> Response:
        d = session_dir(sid)
        limit = max(1, min(400, int(limit)))
        card = _card(d)
        if card is None:
            raise HTTPException(404, "Session not found")
        st = store.current_status(d) or {}
        man = store.read_json_cached(d / "manifest.json") or {}
        res = store.read_json_cached(d / "result.json")
        snapshot = (man.get("options") or {}).get("breadcrumbs")
        batch = None
        if isinstance(snapshot, dict):
            batch = {"sha256": snapshot.get("sha256"),
                     "available": sum(1 for e in snapshot.get("entries", []) if e.get("status") != "retired")}
        review_path = _local_file(root, sid, "breadcrumbs_review.json")
        review_sig = _sig(review_path) if review_path else None
        review = store.read_json_cached(review_path) if review_path else None
        events = store.tail_events(d, since=int(since), limit=limit)
        for ev in events:
            after = ev.pop("model_obs", None)  # shown once, in the observation panel
            if "guidance" not in ev and isinstance(after, dict) and after.get("walkthrough"):
                # Legacy events only contain the post-action observation. Never label it as delivered.
                ev["after_hint"] = after["walkthrough"]
            ev["frame_url"] = _frame_url(sid, ev.get("frame"), 160)
        mo = _model_obs(d, st)
        body = {
            "session": card,
            "goal_text": man.get("goal_text") or st.get("goal_text"),
            "guidance": st.get("guidance"),
            "guide_source": (man.get("walkthrough") or {}).get("source"),
            "breadcrumb_batch": batch,
            "breadcrumb": st.get("breadcrumb"),
            "breadcrumbs_review": review if isinstance(review, dict) else None,
            "observation": {
                k: mo.get(k)
                for k in (
                    "mode",
                    "cell",
                    "place",
                    "recent_areas",
                    "mp",
                    "max_mp",
                    "carry_weight",
                    "carry_capacity",
                    "interior",
                    "pos",
                    "yaw_deg",
                    "target",
                    "compass",
                    "body",
                    "quest",
                    "menu",
                    "walkthrough",
                    "stalled",
                    "hud",
                    "heard",
                )
                if k in mo
            },
            "build": (man.get("build") or {}).get("label")
            if isinstance(man.get("build"), dict)
            else man.get("build"),
            "prompt_file": man.get("prompt_file"),
            "events": events,
            "verdict": res if isinstance(res, dict) else None,
            # Rendered once at the end: the page itself is the live view.
            "timeline_url": (
                f"/api/ai/sessions/{sid}/timeline.html" if (d / "timeline.html").is_file() else None
            ),
        }
        tag = _etag(
            sid, _status_sig(d), _sig(d / "events.jsonl"), _sig(d / "result.json"), review_sig, since, limit
        )
        return _json(request, body, tag)

    @app.get("/api/ai/sessions/{sid}/frames/{name}")
    def ai_frame(sid: str, name: str, w: int | None = None) -> Response:
        if not store.FRAME_RE.match(name):
            raise HTTPException(404, "Frame not found")
        session_dir(sid)
        p = _local_file(root, sid, "frames", name)
        if p is None:
            raise HTTPException(404, "Frame not found")
        # A frame file is written once and never changes: the browser may keep it.
        headers = {"Cache-Control": "private, max-age=86400, immutable", "X-Content-Type-Options": "nosniff"}
        if w is None:
            try:
                with p.open("rb") as fh:
                    data = fh.read(_FRAME_LIMIT + 1)
            except OSError as exc:
                raise HTTPException(404, "Frame not found") from exc
            if not data.startswith(_PNG_SIGNATURE) or len(data) > _FRAME_LIMIT:
                raise HTTPException(404, "Frame not found")
            return Response(data, media_type="image/png", headers={**headers, "Content-Encoding": "identity"})
        width = min(_THUMB_WIDTHS, key=lambda x: abs(x - int(w)))
        mt, size = _sig(p)
        key = (str(p), width, mt)
        data = thumbs.get(key)
        if data is None:
            try:
                from PIL import Image

                with Image.open(p) as im:
                    im = im.convert("RGB")
                    if im.width > width:
                        im = im.resize((width, max(1, round(im.height * width / im.width))), Image.BILINEAR)
                    buf = io.BytesIO()
                    im.save(buf, "JPEG", quality=78 if width < 640 else 85)
                    data = buf.getvalue()
            except Exception as exc:  # noqa: BLE001 - a half-written or odd file is just not served
                raise HTTPException(404, "Frame not found") from exc
            thumbs.put(key, data)
        return Response(data, media_type="image/jpeg", headers=headers)

    @app.get("/api/ai/sessions/{sid}/timeline.html", response_class=HTMLResponse)
    def ai_timeline(sid: str) -> HTMLResponse:
        session_dir(sid)
        p = _local_file(root, sid, "timeline.html")
        if p is None:
            raise HTTPException(404, "Timeline not found")
        try:
            body = p.read_text(encoding="utf-8")
        except OSError as exc:
            raise HTTPException(404, "Timeline not found") from exc
        return HTMLResponse(body, headers=_TIMELINE_HEADERS)

    @app.get("/api/ai/slots")
    def ai_slots() -> dict[str, Any]:
        return slots()
