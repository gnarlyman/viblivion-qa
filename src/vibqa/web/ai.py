"""AI Sessions: read-only WebUI routes over the play session store (docs/AI_PLAY_DESIGN.md, "Live AI
Sessions page").

Built so that watching never costs the game or the WebUI anything noticeable:

* Stream the shim's small vitals journal independently of the status and event polls. The character sheet uses
  a bounded cache of verified saves. The overview uses the much smaller level summaries.
  Equipment uses a bounded tail of `turns.jsonl`. No read can make
  a session's write fail: the session never renames or replaces a file a reader can see (AI-3).
* Every JSON answer carries an ETag; a poll with `If-None-Match` that finds nothing new gets 304 with no
  body. The page polls only while visible, one request at a time.
* Frames are immutable once written, so their URLs are cached by the browser. Thumbnails and the live view
  are JPEGs scaled once and kept in a bounded in-memory cache.
* Nothing here writes to a session, waits on it, or touches the database: the game never waits on a
  reader, and a slow browser only sees fewer updates.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import math
import re
import stat
import struct
import threading
import time
from collections import Counter, OrderedDict
from collections.abc import AsyncIterator
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from vibqa.live import state as live_state
from vibqa.play import advancement, agenda, apparel, checkpoints, journal, protocol, store
from vibqa.play.judge import is_new_game_lineage
from vibqa.probe_saves import inventory_and_wear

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


def _written(p: Path) -> bool:
    """Whether a picture is complete: the shim names it before the last byte is on disk (AI-395)."""
    try:
        with p.open("rb") as fh:
            fh.seek(-8, 2)
            return fh.read() == b"IEND\xaeB`\x82"
    except OSError:
        return False


def _newest_frame(d: Path, frame: Any) -> Any:
    """The newest picture that can be shown: the named one, or one of the few before it."""
    name = str(frame or "").replace("\\", "/").rsplit("/", 1)[-1]
    if not (match := re.fullmatch(r"t([0-9]{4,6})\.png", name)):
        return frame
    number = int(match[1])
    for n in range(number, max(-1, number - 4), -1):
        older = f"t{n:0{len(match[1])}d}.png"
        if _written(d / "frames" / older):
            return older
    return frame  # compacted to webp, or gone


def _model_obs(d: Path, st: dict[str, Any]) -> dict[str, Any]:
    """The observation the model sees next: the newest event's (or a legacy status.json's)."""
    ev = store.last_event(d) or {}
    mo = ev.get("model_obs") or st.get("model_obs")
    return mo if isinstance(mo, dict) else {}


def _vitals(obs: Any) -> dict[str, float]:
    if not isinstance(obs, dict):
        return {}
    caps = obs.get("possessions")
    result = {}
    for key in ("hp", "max_hp", "mp", "max_mp", "fatigue", "max_fatigue"):
        value = obs.get(key)
        if value is None and key.startswith("max_") and isinstance(caps, dict):
            value = caps.get(key)
        if type(value) in (int, float) and math.isfinite(value):
            result[key] = value
    return result


@lru_cache(maxsize=128)
def _vitals_tail(path: Path, sig: tuple[int, int]) -> dict[str, float]:
    values = _vitals(journal.last_line(path, max_back=1024))
    # The journal only grows. A slow list/detail response must not overwrite a newer push.
    return {**values, "revision": sig[1]} if values else {}


def _live_vitals(d: Path) -> dict[str, float]:
    path = _local_file(d.parent, d.name, "vitals.jsonl")
    return _vitals_tail(path, _sig(path)) if path else {}


@lru_cache(maxsize=96)
def _legacy_vitals(path: Path) -> dict[str, float]:
    # Older shims wrote one immutable observation per action, often several per model turn.
    try:
        obs = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return {}
    return _vitals(obs)


def _with_saved_stamina(values: dict[str, float], node: dict) -> dict[str, float]:
    """Estimate the unmodified maximum for pre-vitals shims from this character's checkpoint."""
    if "fatigue" not in values or values.get("max_fatigue", 0) > 0:
        return values
    attrs = (node.get("advancement") or {}).get("attributes")
    if not isinstance(attrs, dict):
        return values
    parts = [attrs.get(k) for k in ("Strength", "Willpower", "Agility", "Endurance")]
    if not all(type(n) is int and n >= 0 for n in parts) or not sum(parts):
        return values
    return {**values, "max_fatigue": sum(parts), "fatigue_estimated": True}


def _mailbox_vitals(d: Path, st: dict, *, ahead: bool = False) -> dict[str, float]:
    seq, attempt = st.get("seq"), st.get("attempt", 0)
    if type(seq) is not int or type(attempt) is not int or seq < 0 or attempt < 0:
        return {}
    folder = f"mailbox_attempt{attempt}" if attempt else "mailbox"
    # The shim publishes complete, consecutive files by rename. Status can lag by 250 ms
    # during a skill. Probe a bounded number of newer actions without scanning the directory.
    path = _local_file(d.parent, d.name, folder, f"obs_{seq:06d}.json")
    if ahead:
        for _ in range(8):
            newer = _local_file(d.parent, d.name, folder, f"obs_{seq + 1:06d}.json")
            if not newer:
                break
            seq, path = seq + 1, newer
    if not path or not (values := _legacy_vitals(path)):
        return {}
    return {**values, "revision": attempt * 1_000_000 + seq + 1}


def _stream_snapshot(d: Path) -> dict[str, float]:
    if live := _live_vitals(d):
        return live
    st = store.current_status(d) or {}
    values = _mailbox_vitals(d, st, ahead=True)
    if "fatigue" not in values or values.get("max_fatigue", 0) > 0:
        return values
    man = store.read_json_cached(d / "manifest.json") or {}
    return _with_saved_stamina(values, _checkpoint(d, st, None, man))


async def _vitals_stream(dirs: list[Path]) -> AsyncIterator[str]:
    """One stream per visible page, independent of the number of active previews."""
    previous = {}
    ping = time.monotonic()
    while True:
        snapshots = await run_in_threadpool(lambda: {d.name: _stream_snapshot(d) for d in dirs})
        changes = {sid: v for sid, v in snapshots.items() if v and v != previous.get(sid)}
        if changes:
            previous.update(changes)
            yield f"data: {json.dumps(changes)}\n\n"
            ping = time.monotonic()
        elif time.monotonic() - ping >= 15:
            yield ": keepalive\n\n"
            ping = time.monotonic()
        await asyncio.sleep(0.05)


@lru_cache(maxsize=32)
def _event_plan(d: Path, signature: tuple[int, int]) -> dict | None:
    """Sessions started before status carried a plan. Never scan the raw observation log."""
    checks = {}
    for ev in reversed(store.tail_events(d, limit=400)):
        action = ev.get("action") or {}
        if isinstance(action, dict) and action.get("type") == "plan":
            if ev.get("actor") != "model" or ev.get("outcome") != "planned":
                continue
            try:
                goals = agenda.validate(action.get("goals"))
            except protocol.ActionError:
                return None
            if not goals:
                return None
            for g in goals:
                key = (g["horizon"], g["goal"], g["need"], g["minimum"])
                need, minimum = g.pop("need"), g.pop("minimum")
                if need != "none":
                    g["personal_check"] = checks.get(key, {"need": need, "minimum": minimum})
            return {"goals": goals, "source_session": d.name, "model_turn": ev.get("model_turn")}
        view = ev.get("model_obs") or {}
        summary = view.get("your_plan") if isinstance(view, dict) else None
        if isinstance(summary, dict):
            for horizon in ("short", "long"):
                row = summary.get(horizon)
                check = row.get("personal_check") if isinstance(row, dict) else None
                if isinstance(check, dict) and isinstance(row.get("goal"), str) and (
                    isinstance(check.get("need"), str) and type(check.get("minimum")) is int
                ):
                    key = (horizon, row["goal"], check["need"], check["minimum"])
                    checks.setdefault(key, check)
    return None


def _session_plan(d: Path, st: dict) -> dict | None:
    if "plan" not in st:
        path = _local_file(d.parent, d.name, "events.jsonl")
        return _event_plan(d, _sig(path)) if path else None
    plan = st["plan"]
    goals = plan.get("goals") if isinstance(plan, dict) else None
    if isinstance(goals, list) and plan.get("tracked") is True:  # play/tracker.py keeps these
        return plan if 0 < len(goals) <= 40 and all(
            isinstance(g, dict) and isinstance(g.get("goal"), str)
            and g.get("horizon") in ("now", "open", "later", "done") for g in goals
        ) else None
    if isinstance(goals, list) and 0 < len(goals) <= 6 and all(
        isinstance(g, dict) and isinstance(g.get("goal"), str) and g.get("horizon") in ("short", "long")
        for g in goals
    ):
        return plan
    return None


def _status_sig(d: Path) -> tuple[int, int]:
    p = store.status_path(d)
    return _sig(p) if p is not None else (0, 0)


_NODE = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,79})_t([0-9]{5,12})")


def _scan_legacy_nodes(folder: Path) -> dict[str, str]:
    """Old running sessions have no checkpoint_id. Index just the node names."""
    found = {}
    try:
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            return {}
        for child in folder.iterdir():
            match = _NODE.fullmatch(child.name)
            if match and (match[1] not in found or int(match[2]) > found[match[1]][0]):
                found[match[1]] = int(match[2]), child.name
    except OSError:
        return {}
    return {sid: entry[1] for sid, entry in found.items()}


@lru_cache(maxsize=4)
def _legacy_latest(folder: Path, signature: tuple[int, int]) -> dict[str, str]:
    return _scan_legacy_nodes(folder)


def _checkpoint(d: Path, st: dict, result: dict | None, manifest: dict) -> dict:
    """Identify only this attempt's latest save or its explicitly pinned starting point."""
    root = d.parent
    if result is not None:
        rows = result.get("nodes") or []
        nid = next((n["node_id"] for n in reversed(rows) if isinstance(n, dict) and n.get("node_id")), None)
    elif "checkpoint_id" in st:
        nid = st["checkpoint_id"]
    else:
        folder = root / "_nodes"
        signature = _sig(folder)
        # Multiple node directories can share one Windows timestamp tick. Wait until
        # the timestamp settles before caching a snapshot for subsequent polls.
        if time.time_ns() - signature[0] < 100_000_000:
            nid = _scan_legacy_nodes(folder).get(d.name)
        else:
            nid = _legacy_latest(folder, signature).get(d.name)
    nid = nid or manifest.get("from_node")
    node = checkpoint_metadata(root, nid)
    if node and d.name != node["session_id"] and (
        nid != manifest.get("from_node") or manifest.get("seed_save_sha256") != node["save_sha256"]
    ):
        return {}
    return node


def checkpoint_metadata(root: Path, nid: str | None) -> dict:
    """Only read a canonical save-tree node consistent with its session and turn."""
    match = _NODE.fullmatch(nid) if isinstance(nid, str) else None
    if not match or checkpoints.node_id(match[1], int(match[2])) != nid:
        return {}
    path = _local_file(root, "_nodes", nid, "node.json")
    node = store.read_json_cached(path) if path else None
    if (
        not isinstance(node, dict) or node.get("node_id") != nid or node.get("session_id") != match[1]
        or node.get("turn") != int(match[2]) or not isinstance(node.get("save_sha256"), str)
        or not re.fullmatch("[0-9a-f]{64}", node["save_sha256"])
    ):
        return {}
    return node


def _read_character(root: Path, save: Path) -> dict:
    from vibqa.compare.ess_diff import parse_ess
    from vibqa.play import affiliations, records

    stats = advancement.snapshot(save)
    if not stats:
        return {}
    info = parse_ess(save)
    report = advancement.attributes(stats)
    gains = report.get("queued_gain_if_chosen_estimate") or {
        k: v["gain_if_chosen"] for k, v in report.get("attributes", {}).items() if "gain_if_chosen" in v
    }
    body = {
        **advancement.summary(stats), "name": info.pc_name, "location": info.pc_location,
        "skills": stats.get("skills", {}), "attributes": stats.get("attributes", {}), "bonuses": gains,
    }
    try:
        counts, body["_wear"] = inventory_and_wear(save)
        body["gold"] = counts.get("0000000F", 0)
    except (OSError, ValueError, IndexError, struct.error):
        pass
    for read in (
        lambda: affiliations.profile(root, save, stats), lambda: {"records": records.snapshot(save)},
    ):
        try:
            body.update(read())
        except (ValueError, IndexError, OSError, OverflowError, struct.error):
            continue
    return body


@lru_cache(maxsize=96)
def _saved_character(root: Path, path: Path, digest: str, signature: tuple[int, int]) -> dict:
    try:
        if not 0 < signature[1] <= 64 * 1024 * 1024:
            return {}
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                return {}
        sheet = _read_character(root, path)
        return sheet if signature == _sig(path) else {}
    except (OSError, ValueError, IndexError, OverflowError, struct.error):
        return {}


def _character(root: Path, node: dict) -> dict | None:
    if not node or not (path := _local_file(root, "_nodes", node["node_id"], "save.ess")):
        return None
    if not (sheet := _saved_character(root, path, node["save_sha256"], _sig(path))):
        return None
    return {**sheet, "node_id": node["node_id"], "turn": node["turn"], "saved_at": node.get("created_at")}


@lru_cache(maxsize=256)
def _saved_header(save: Path, signature: tuple[int, int]) -> tuple[int | None, str]:
    """Read only the TES4 header for location and levels on older sessions."""
    from vibqa.compare.ess_diff import ESS_MAGIC, _read_bstr

    try:
        with save.open("rb") as stream:
            header = stream.read(560)
        if header.startswith(ESS_MAGIC):
            # Magic, game version, executable time, header version/size/save number, name, level.
            _, pos = _read_bstr(header, 12 + 2 + 16 + 12)
            location, _ = _read_bstr(header, pos + 2)
            return struct.unpack_from("<H", header, pos)[0] or None, location.strip()
    except (OSError, ValueError, IndexError, struct.error):
        pass
    return None, ""


def _action_target(action: Any, seen: Any) -> dict[str, Any] | None:
    """What an action is about, in the game's own words. `seen` is the observation it was chosen from: actions
    only carry a reference or a list position, which says nothing to somebody who watches (AI-407)."""
    if not isinstance(action, dict) or not isinstance(seen, dict):
        return None
    kind, ref, option = action.get("type"), action.get("ref"), action.get("option")

    def rows(value: Any) -> list[dict]:
        return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []

    aimed = seen.get("target") if isinstance(seen.get("target"), dict) else None
    menu = seen.get("menu") if isinstance(seen.get("menu"), dict) else {}
    found = None
    if ref:
        around = [*rows(seen.get("nearby")), *([aimed] if aimed else []), *rows(seen.get("survey"))]
        found = next((row for row in around if row.get("ref") == ref), None)
    elif kind == "activate":
        found = aimed
    elif option is not None:
        listed = seen.get("survey") if kind == "travel" else menu.get("options")
        found = next((row for row in rows(listed) if row.get("i") == option), None)
    if not found:
        return None
    fields = {"name": found.get("name") or found.get("label"), "type": found.get("type"),
              "leads_to": found.get("leads_to"), "ref": found.get("ref")}
    out: dict[str, Any] = {key: value for key, value in fields.items() if isinstance(value, str) and value}
    if found.get("dead") is True:
        out["dead"] = True
    return out if "name" in out else None


def _turn(row: Any) -> int:
    """The turn a log line is about: -1 without one, as turns count from 0."""
    turn = (row or {}).get("model_turn", (row or {}).get("turn"))
    return turn if isinstance(turn, int) else -1


def _now(d: Path) -> dict[str, Any] | None:
    """The turn a live session is in: the action being played, or that the model is choosing one. None when
    the session does not log its decisions (Classic): then only the finished turns are known."""
    decision = journal.last_line(d / "situation" / "decisions.jsonl")
    if not isinstance(decision, dict):
        return None
    last = store.last_event(d) or {}
    done = _turn(last)
    if _turn(decision) <= done:
        return {"turn": done + 1, "thinking": True}
    now = {key: decision.get(key) for key in ("turn", "source", "action", "why", "note")}
    if target := _action_target(decision.get("action"), last.get("model_obs")):
        now["target"] = target
    return now


def _card(d: Path, *, details: bool = False, active_only: bool = False) -> dict[str, Any] | None:
    """What a session tile shows: the current status line, the newest event's observation, result.json and
    the manifest label."""
    st = store.current_status(d)
    if not isinstance(st, dict):
        return None
    active = store.is_active(d, st)
    if active_only and not active:
        return None
    sid = d.name
    res = store.read_json_cached(d / "result.json")
    man = store.read_json_cached(d / "manifest.json")
    opts = (man or {}).get("options") or {} if isinstance(man, dict) else {}
    mo = _model_obs(d, st)
    node = _checkpoint(d, st, res if isinstance(res, dict) else None, man if isinstance(man, dict) else {})
    vitals = _live_vitals(d) or _with_saved_stamina(_mailbox_vitals(d, st) or _vitals(mo), node)
    last = mo.get("last") if isinstance(mo.get("last"), dict) else {}
    lres = last.get("result") if isinstance(last.get("result"), dict) else {}
    state = st.get("state")
    if not active and not isinstance(res, dict) and state != "finished":
        state = "lost"  # owner process gone without a result (killed)
    build = (man or {}).get("build") if isinstance(man, dict) else None
    if not isinstance(build, dict):
        build = {"id": st.get("build_id") or opts.get("build_id"), "label": build}
    frame = st.get("latest_frame")
    card: dict[str, Any] = {
        "session_id": sid,
        "active": active,
        "state": state,
        "label": opts.get("label") or None,
        "build_id": build.get("id"),
        "build_label": build.get("label"),
        "build_sha": (build.get("git_sha") or "")[:10] or None,
        "goal": st.get("goal"),
        "senses": opts.get("senses"),
        "driver": st.get("driver"),
        "model": st.get("model"),
        "turn": st.get("turn"),
        "max_turns": opts.get("max_turns"),
        "max_active_ms": opts.get("max_active_ms"),
        "wall_limit_s": opts.get("wall_limit_s"),
        "wall_s": st.get("wall_s"),
        "unlimited": all(
            k in opts and opts[k] is None for k in ("max_turns", "max_active_ms", "wall_limit_s")
        ),
        "cost_usd": st.get("cost_usd"),
        "t_ms": st.get("t_ms"),
        "updated_at": st.get("updated_at"),
        "waiting_reason": st.get("waiting_reason"),
        "frame": _frame_url(sid, _newest_frame(d, frame) if active else frame),
        "mode": mo.get("mode"),
        "hp": vitals.get("hp"),
        "vitals": vitals,
        "quest": (mo.get("quest") or {}).get("name") if isinstance(mo.get("quest"), dict) else None,
        "inventory": mo.get("inventory"),
        "guide_step": ((st.get("guidance") or {}).get("hint") or {}).get("step"),
        "last_action": last.get("action"),
        "last_outcome": lres.get("outcome") or st.get("stop_reason"),
    }
    if active:
        card["now"] = _now(d)
    if isinstance(res, dict):
        checks = res.get("judge_checks") if isinstance(res.get("judge_checks"), dict) else {}
        card.update(
            {
                "verdict": res.get("verdict"),
                # AI-340: how the run went, from game data; the verdict only says whether the goal was met.
                "outcome": (res.get("outcome") or {}).get("label") if isinstance(res.get("outcome"), dict)
                else None,
                "outcome_headline": (res.get("outcome") or {}).get("headline")
                if isinstance(res.get("outcome"), dict) else None,
                "stop_reason": res.get("stop_reason"),
                "finished_at": res.get("finished_at"),
                "wall_s": res.get("wall_s"),
                "gate": checks.get("gate"),
                "model_turns": res.get("model_turns"),
                "cost_usd": res.get("cost_usd", card["cost_usd"]),
            }
        )
    level = (node.get("advancement") or {}).get("level") or (mo.get("last_checkpoint") or {}).get("level")
    card["level"] = level if type(level) is int and level > 0 else None
    card["gold"] = st.get("gold") if type(st.get("gold")) is int else None  # live, from the session status
    location = st.get("location") or mo.get("place")
    saved_place = ""
    if node and (not location or not card["level"]):
        if path := _local_file(d.parent, "_nodes", node["node_id"], "save.ess"):
            saved_level, saved_place = _saved_header(path, _sig(path))
            card["level"] = card["level"] or saved_level
    cell = mo.get("cell")
    if not location and saved_place and cell and str(node.get("cell_id")).upper() == "0X" + str(cell).upper():
        location = saved_place
    if not location and mo.get("current_area") == "open world":
        location = "Cyrodiil wilderness"
    if not location and cell:
        location = "Cell " + str(cell)
    card["location"] = location or (f"Last save · {saved_place}" if saved_place else None)
    plan = _session_plan(d, st) if active or details else None
    cur_goal = st.get("goal") or (man.get("goal") if isinstance(man, dict) else None)
    plan_src = plan.get("source_session") if isinstance(plan, dict) else None
    plan_from_here = bool(plan) and (plan_src == sid or not plan_src)
    if plan and not plan_from_here and isinstance(plan_src, str):
        src_path = _local_file(d.parent, plan_src, "manifest.json")
        try:
            src_man = json.loads(src_path.read_text(encoding="utf-8")) if src_path else None
        except (OSError, ValueError):
            src_man = None
        plan_from_here = isinstance(src_man, dict) and src_man.get("goal") == cur_goal
    if plan and plan_from_here:
        goals = plan["goals"]
        card["priority"] = next((g["goal"] for g in goals if g["horizon"] == "short"), goals[0]["goal"])
    else:
        gtext = (man.get("goal_text") if isinstance(man, dict) else None) or st.get("goal_text") or ""
        if isinstance(gtext, str) and gtext.strip():
            first_sent = gtext.strip().split(". ", 1)[0].rstrip(".")
            card["priority"] = first_sent[:120]
    if details:
        card["checkpoint_id"] = node.get("node_id")
        card["campaign"] = bool(node) and is_new_game_lineage(node.get("goal"))
        card["_plan"] = plan
        sheet = _character(d.parent, node)
        if sheet:
            card["level"] = sheet["level"]
        card["_character"] = sheet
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


@lru_cache(maxsize=1)
def _apparel_catalog() -> apparel.Catalog | None:
    """Load Oblivion.esm weapon/armor catalog once for live equipped-gear readouts."""
    for esm in (
        Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion\Data\Oblivion.esm"),
        Path(r"E:\SteamLibrary\steamapps\common\Oblivion\Data\Oblivion.esm"),
        Path(r"D:\SteamLibrary\steamapps\common\Oblivion\Data\Oblivion.esm"),
    ):
        if esm.is_file():
            try:
                return apparel.load(esm)
            except Exception:
                return None
    return None


@lru_cache(maxsize=128)
def _live_equipment_cached(
    path_str: str, sig: tuple[int, int], wear: tuple[tuple[str, float | None], ...],
) -> dict[str, Any] | None:
    """Tail-read the last 128 KB of turns.jsonl to extract live equipped weapons & armor from the game."""
    p = Path(path_str)
    size = sig[1]
    if size <= 0:
        return None
    try:
        with p.open("rb") as f:
            f.seek(max(0, size - 131072))
            chunk = f.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    lines = chunk.splitlines()
    # Skip potentially partial first line if we seeked mid-file
    if size > 131072 and lines:
        lines = lines[1:]
    pos_data: dict[str, Any] | None = None
    turn_num: int | None = None
    for raw_line in reversed(lines):
        if not raw_line.strip():
            continue
        try:
            rec = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        for key in ("after", "before"):
            obs = rec.get(key)
            if isinstance(obs, dict):
                poss = obs.get("possessions")
                if isinstance(poss, dict) and isinstance(poss.get("items"), list):
                    pos_data = poss
                    turn_num = rec.get("turn")
                    break
        if pos_data is not None:
            break
    if pos_data is None:
        return None
    items = [it for it in pos_data["items"] if isinstance(it, dict)]
    counts = Counter(str(it.get("id")) for it in items)
    saved = dict(wear)

    def durability(item: dict, kind: str, maximum: int) -> int | None:
        # Turns identify base forms, not individual copies. Only join unambiguous worn items.
        key = str(item.get("id"))
        if (
            not maximum or key not in saved or pos_data.get("items_complete") is not True
            or counts[key] != 1 or type(item.get("count")) is not int or item["count"] != 1
            or protocol.FORM_TYPES.get(item.get("ft")) != kind
        ):
            return None
        health = saved[key]
        return 100 if health is None else int(100 * health / maximum)

    cat = _apparel_catalog()
    weapons: list[dict[str, Any]] = []
    armor: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []
    for it in items:
        if it.get("equipped") is not True:
            continue
        fid = str(it.get("id") or "")
        if cat is not None and fid in cat.weapons:
            w = cat.weapons[fid]
            weapons.append({
                "id": fid,
                "name": w.name,
                "skill": w.skill,
                "damage": round(w.damage, 1),
                "speed": round(w.speed, 2),
                "two_handed": w.two_handed,
                "durability_pct": durability(it, "WEAP", w.health),
            })
        elif cat is not None and fid in cat.by_id:
            piece = cat.by_id[fid]
            slots = ["head" if s == "hair" else s for s in piece.slots()]
            if piece.base > 0:
                armor.append({
                    "id": fid,
                    "name": piece.name,
                    "kind": "Heavy" if piece.heavy else "Light",
                    "slots": slots,
                    "base_armor": round(piece.base, 1),
                    "enchanted": piece.enchanted,
                    "durability_pct": durability(it, "ARMO", piece.health),
                })
            else:
                other.append({"id": fid, "name": piece.name, "slots": slots})
        else:
            other.append({"id": fid, "name": fid, "slots": []})
    slot_order = {"head": 0, "torso": 1, "legs": 2, "hands": 3, "feet": 4, "shield": 5}
    armor.sort(key=lambda a: min((slot_order.get(s, 9) for s in a["slots"]), default=9))
    heavy_count = sum(1 for a in armor if a["kind"] == "Heavy")
    light_count = sum(1 for a in armor if a["kind"] == "Light")
    return {
        "turn": turn_num,
        "weapons": weapons,
        "armor": armor,
        "other": other,
        "heavy_count": heavy_count,
        "light_count": light_count,
        "base_armor_total": round(sum(a["base_armor"] for a in armor), 1),
        "source": "live_game",
    }


def _live_equipment(d: Path, wear: dict[str, float | None]) -> dict[str, Any] | None:
    p = d / "turns.jsonl"
    sig = _sig(p)
    if sig == (0, 0):
        return None
    return _live_equipment_cached(str(p), sig, tuple(wear.items()))


def _situation_snapshot(d: Path) -> dict | None:
    """Latest Situation Model v1 belief, forecast, reflex verdict, and anomaly count (None for Classic)."""
    sdir = d / "situation"
    if not sdir.is_dir():
        return None
    meta = store.read_json_cached(sdir / "meta.json") or {}
    belief = journal.last_line(sdir / "beliefs.jsonl")
    forecast = journal.last_line(sdir / "forecasts.jsonl")
    decision = journal.last_line(sdir / "decisions.jsonl")
    reflex = journal.last_line(sdir / "reflex.jsonl")
    anomalies = journal.read_lines(sdir / "anomalies.jsonl") if (sdir / "anomalies.jsonl").is_file() else []
    if not any((belief, forecast, decision, anomalies)):
        return None
    return {
        "mode": meta.get("mode", "situation-v1"),
        "belief": belief,
        "forecast": forecast,
        "decision": decision,
        "reflex": reflex,
        "anomaly_count": len(anomalies),
        "anomalies": anomalies[-5:],
    }


def register_ai_routes(app: FastAPI, artifacts_root: Path, *, max_total_games: int = 12) -> None:
    root = (artifacts_root / "ai_sessions").resolve()
    db_path = artifacts_root / "db" / "vibqa.sqlite"
    thumbs = _ThumbCache(_THUMB_CACHE_MAX)
    slots_cache: dict[str, Any] = {"at": 0.0, "value": None}
    list_cache: dict[str, Any] = {"at": 0.0, "key": None, "value": None}
    lock = threading.Lock()
    index = store.SessionIndex(root)
    app.state.ai_index = index

    def count_slots() -> dict[str, Any]:
        v = {**store.slots_in_use(root, db_path, plays=index.active()), "cap": max_total_games}
        with lock:
            slots_cache.update(at=time.monotonic(), value=v)
        return v

    def slots() -> dict[str, Any]:
        """The last count. An old one is renewed in the background: it launches a process (tasklist)."""
        with lock:
            value = slots_cache["value"]
            stale = time.monotonic() - slots_cache["at"] >= _SLOTS_TTL_S
            if value is not None and stale:
                slots_cache["at"] = time.monotonic()
        if value is None:
            return count_slots()
        if stale:
            threading.Thread(target=count_slots, name="ai-slots", daemon=True).start()
        return value

    def session_dir(sid: str) -> Path:
        if not store.SESSION_ID_RE.fullmatch(sid) or sid.startswith("_") or sid in (".", ".."):
            raise HTTPException(404, "Session not found")
        d = root / sid
        if all(_local_file(root, sid, name) is None for name in store.STATUS_FILES):
            raise HTTPException(404, "Session not found")
        return d

    @app.get("/api/ai/vitals")
    def ai_vitals(sid: list[str] = Query(min_length=1, max_length=64)) -> StreamingResponse:
        dirs = [session_dir(name) for name in dict.fromkeys(sid)]
        return StreamingResponse(
            _vitals_stream(dirs), media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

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
            for d in index.dirs(recent):
                st_sig = (_status_sig(d), _sig(d / "events.jsonl"), _sig(d / "situation" / "decisions.jsonl"))
                card = _card(d, active_only=len(done) >= recent)
                if card is None:
                    continue
                if card["active"]:
                    active.append(card)
                elif len(done) < recent:
                    done.append(card)
                else:
                    continue
                if card["active"]:
                    card.update(live_state.video_state(artifacts_root, d.name, store.current_status(d) or {}))
                sig.append((
                    d.name, st_sig, _sig(d / "result.json"), card["active"], card["level"], card["location"],
                    card["vitals"], card["frame"], card.get("video"), card.get("recording"),
                ))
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
        card = _card(d, details=True)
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
        since = int(since)
        events = store.tail_events(d, since=since - 1 if since >= 0 else since, limit=limit + 1)
        seen = None  # what the model saw before the turn: the observation after the previous one
        for ev in events:
            after = ev.pop("model_obs", None)  # shown once, in the observation panel
            if target := _action_target(ev.get("action"), seen):
                ev["target"] = target
            seen = after
            if "guidance" not in ev and isinstance(after, dict) and after.get("walkthrough"):
                # Legacy events only contain the post-action observation. Never label it as delivered.
                ev["after_hint"] = after["walkthrough"]
            ev["frame_url"] = _frame_url(sid, ev.get("frame"), 160)
        # The one before the first is only there for its observation.
        events = [ev for ev in events if _turn(ev) > since][-limit:]
        mo = _model_obs(d, st)
        character = card.pop("_character")
        wear = character.pop("_wear", {}) if character else {}
        plan = card.pop("_plan")
        sit_sig = _sig(d / "situation" / "beliefs.jsonl"), _sig(d / "situation" / "decisions.jsonl")
        turns_sig = _sig(d / "turns.jsonl")
        if card["active"]:
            card.update(live_state.video_state(artifacts_root, sid, st))
        recordings = live_state.recordings(artifacts_root, sid)
        body = {
            "session": card,
            "recordings": recordings,
            "decision_mode": man.get("decision_mode") or "classic",
            "equipment": _live_equipment(d, wear),
            "situation": _situation_snapshot(d),
            "character": character,
            "plan": plan,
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
            sid, _status_sig(d), _sig(d / "events.jsonl"), _sig(d / "result.json"), review_sig, sit_sig,
            turns_sig, body["character"], plan, card["vitals"], card["frame"], card.get("video"),
            card.get("recording"), recordings, since, limit
        )
        return _json(request, body, tag)

    @app.get("/api/ai/sessions/{sid}/frames/{name}")
    def ai_frame(sid: str, name: str, w: int | None = None) -> Response:
        if not re.fullmatch(r"t[0-9]{4,6}\.(?:png|webp)", name):
            raise HTTPException(404, "Frame not found")
        session_dir(sid)
        p = _local_file(root, sid, "frames", name)
        if p is None and name.endswith(".png"):
            # Old journal links keep the logical PNG name after skill-frame compaction.
            p = _local_file(root, sid, "frames", name[:-3] + "webp")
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
            webp = p.suffix == ".webp"
            valid = (
                data[:4] == b"RIFF" and data[8:12] == b"WEBP"
                and int.from_bytes(data[4:8], "little") + 8 == len(data)
                if webp else data.startswith(_PNG_SIGNATURE)
            )
            if not valid or len(data) > _FRAME_LIMIT:
                raise HTTPException(404, "Frame not found")
            return Response(data, media_type="image/webp" if webp else "image/png",
                            headers={**headers, "Content-Encoding": "identity"})
        width = min(_THUMB_WIDTHS, key=lambda x: abs(x - int(w)))
        mt, size = _sig(p)
        key = (str(p), width, mt)
        data = thumbs.get(key)
        if data is None:
            try:
                from PIL import Image

                with Image.open(p, formats=[p.suffix[1:].upper()]) as im:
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
