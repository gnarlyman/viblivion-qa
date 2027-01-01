"""AI Sessions: read-only WebUI routes over the play session store (docs/AI_PLAY_DESIGN.md, "Live AI
Sessions page").

Built so that watching never costs the game or the WebUI anything noticeable:

* Stream the shim's small vitals journal independently of the status and event polls. The character sheet uses
  a bounded cache of verified saves. The overview uses the much smaller level summaries.
  Equipment and situation use bounded tails of the newest turn journal.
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
import lzma
import math
import re
import stat
import struct
import threading
import time
from collections import Counter, OrderedDict
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from vibqa.live import state as live_state
from vibqa.play import advancement, agenda, apparel, checkpoints, journal, protocol, retention, store
from vibqa.play.esm_names import NameIndex, load_index, load_order
from vibqa.play.judge import is_new_game_lineage
from vibqa.play.situation_v1 import watch
from vibqa.play.soak.chapters import SEAL, metadata, read_chapter
from vibqa.probe_saves import inventory_and_wear
from vibqa.rt_play import doings, ledger

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FRAME_WAIT_S = 3.0  # for a picture that a turn has already named
_FRAME_LIMIT = 4 * 1024 * 1024
_THUMB_WIDTHS = (160, 320, 640)
_THUMB_CACHE_MAX = 384
_SLOTS_TTL_S = 10.0  # tasklist is a process launch: at most one per 10 s for every viewer together
_LIST_TTL_S = 0.75
_RECENT_DEFAULT = 24
FOUND = 60  # sessions shown for one search
_TIMELINE_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'self'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


_labels: dict[str, str] = {}  # by folder. A manifest keeps the label it was started with


def _label(d: Path) -> str:
    if (known := _labels.get(str(d))) is None:
        try:
            text = (d / "manifest.json").read_text(encoding="utf-8")
            known = str((json.loads(text).get("options") or {}).get("label") or "")
        except (OSError, ValueError, AttributeError):
            return ""  # not written yet
        _labels[str(d)] = known
    return known


def matching(dirs: list[Path], words: str) -> list[Path]:
    """The folders, newest first, whose names or labels have any of these words. The page shows the label, and
    the folder of "lab-backpedal-1797659324" is only a date. A word that few of them have counts for more:
    "lab-backpedal" is about the back-pedal fights and not about every lab."""
    if not (wanted := set(re.findall(r"[a-z0-9]+", words.casefold()))):
        return []
    names = {d: re.sub(r"[^a-z0-9 ]", "", f"{d.name} {_label(d)}".casefold()) for d in dirs}
    worth = {w: 1 / n for w in wanted if (n := sum(w in name for name in names.values()))}
    marks = {d: sum(v for w, v in worth.items() if w in name) for d, name in names.items()}
    best = max(marks.values(), default=0)
    return [d for d in sorted(dirs, key=lambda d: -marks[d]) if best and marks[d] >= best / 2]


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
    try:
        raw = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except ValueError as exc:
        if "Out of range float" not in str(exc):
            raise
        # Legacy telemetry can contain infinite estimates. Pay for a walk
        # only on that exceptional path and leave the cached source untouched.
        raw = json.dumps(_finite(body), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return Response(raw.encode("utf-8"), media_type="application/json", headers=headers)


def _finite(value):
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _sig(p: Path) -> tuple[int, int]:
    try:
        st = p.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return 0, 0


def _frame_url(sid: str, frame: str | None, width: int | None = None, *, version: Any = None) -> str | None:
    if not frame:
        return None
    name = str(frame).replace("\\", "/").rsplit("/", 1)[-1]
    if not store.FRAME_RE.match(name):
        return None
    params = []
    if isinstance(version, int) and not isinstance(version, bool) and version > 0:
        params.append(f"v={version:x}")
    if width:
        params.append(f"w={width}")
    return f"/api/ai/sessions/{sid}/frames/{name}" + (f"?{'&'.join(params)}" if params else "")


def _pictures(d: Path) -> bool:
    """Whether it still has any. The clean-up takes the pictures of old sessions and leaves the rest."""
    return (d / "frames").is_dir()


def _written(p: Path) -> bool:
    """Whether a picture is complete: the shim names it before the last byte is on disk (AI-395)."""
    try:
        with p.open("rb") as fh:
            if p.suffix == ".webp":
                return int.from_bytes(fh.read(8)[4:], "little") + 8 == fh.seek(0, 2)
            fh.seek(-8, 2)
            return fh.read() == b"IEND\xaeB`\x82"
    except OSError:
        return False


async def _awaited(d: Path, name: str, frame_wait_sem: asyncio.Semaphore) -> Path | None:
    """The file of this picture. In real time a turn names its picture before it is converted: the page asks
    for it at once, and got nothing for 211 of the 258 turns of rt_life_15 (AI-640)."""
    def probe():
        p = _local_file(d.parent, d.name, "frames", name)
        if p is None and name.endswith(".png"):
            p = _local_file(d.parent, d.name, "frames", name[:-3] + "webp")
        return p, (p and _written(p)) or not store.is_active(d)

    until = time.monotonic() + FRAME_WAIT_S
    p, ready = await asyncio.to_thread(probe)
    if ready or time.monotonic() >= until:
        return p
    try:
        async with asyncio.timeout(until - time.monotonic()):
            async with frame_wait_sem:
                while True:
                    await asyncio.sleep(0.05)
                    p, ready = await asyncio.to_thread(probe)
                    if ready:
                        return p
    except TimeoutError:
        return (await asyncio.to_thread(probe))[0]


def _newest_frame(d: Path, frame: Any) -> Any:
    """The newest picture that can be shown: the named one, or one of the few before it."""
    name = str(frame or "").replace("\\", "/").rsplit("/", 1)[-1]
    if not (match := re.fullmatch(r"t([0-9]{4,6})\.png", name)):
        return frame
    number = int(match[1])
    for n in range(number, max(-1, number - 4), -1):
        older = f"t{n:0{len(match[1])}d}.png"
        if _written(d / "frames" / older) or _written(d / "frames" / f"{older[:-3]}webp"):
            return older
    return frame  # gone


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
    st = _current_status(d) or {}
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


def _chapter_files(d: Path, name: str) -> list[Path]:
    """In recording order, including only the newest open shard of a live recording."""
    directory = d / "chapters"
    if not retention._ordinary(d, True) or not retention._ordinary(directory, True):
        return []
    try:
        folders = sorted((f for f in directory.iterdir() if f.name.isdecimal()), key=lambda f: int(f.name))
    except OSError:
        return []
    files = []
    for folder in folders:
        if not retention._ordinary(folder, True):
            continue
        seal = folder / SEAL
        filename = name
        if retention._ordinary(seal):
            try:
                if "packed_bytes" in metadata(folder)["streams"][Path(name).stem]:
                    filename += ".xz"
            except (OSError, ValueError, KeyError, TypeError):
                continue
        elif folder != folders[-1] or seal.exists() or (d / "result.json").exists():
            continue
        file = _local_file(d.parent, d.name, "chapters", folder.name, filename)
        if file and _sig(file)[1]:
            files.append(file)
    return files


def _status_path(d: Path) -> Path | None:
    for name in store.STATUS_FILES:
        if path := _local_file(d.parent, d.name, name):
            return path
    if files := _chapter_files(d, "status.jsonl"):
        return files[-1]
    return _local_file(d.parent, d.name, "status.jsonl.xz")


@lru_cache(maxsize=256)
def _last_status(path: Path, sig: tuple, seal_sig: tuple) -> dict | None:
    try:
        if seal_sig:
            last = None
            for row in read_chapter(path.parent, "status"):
                last = row
            return last
        if path.suffix == ".xz":
            with lzma.open(path, "rb") as stream:
                last = None
                for line in stream:
                    if line.endswith(b"\n"):
                        last = json.loads(line)
                return last if isinstance(last, dict) else None
        row = journal.last_line(path)
        return row if isinstance(row, dict) else None
    except (OSError, EOFError, ValueError, KeyError, TypeError, lzma.LZMAError):
        return None


def _current_status(d: Path) -> dict | None:
    path = _status_path(d)
    if path is None:
        return None
    if path.name == "status.json":
        row = store.read_json_cached(path)
        return row if isinstance(row, dict) else None
    if path.parent == d and path.name == "status.jsonl":
        return store.current_status(d)
    seal = path.parent / SEAL
    return _last_status(path, _sig(path), _sig(seal) if path.parent != d and seal.is_file() else ())


def _status_sig(d: Path) -> tuple[int, int]:
    p = _status_path(d)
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


def _storage_rows(homes: list[dict], ledger: dict) -> list[dict]:
    """Summarize verified deposits by home, preserving form identity across rooms and containers."""
    rows = {
        home["name"]: {"name": home["name"], "state": home["stage_state"],
                       "storage": home["has_storage"], "bed": home["has_bed"]}
        for home in homes
    }
    owners = {cell: h["name"] for h in homes for cell in h["cells"]}
    totals: dict[str, Counter] = {}
    names = {}
    containers = ledger.get("containers")
    for chest in containers.values() if isinstance(containers, dict) else ():
        if not isinstance(chest, dict) or chest.get("state") != "trusted":
            continue
        cell = chest.get("cell")
        if not isinstance(cell, str) or not isinstance(chest.get("items"), dict):
            continue
        home = owners.get(cell.removeprefix("0x").upper())
        if home and rows[home]["storage"] is False:
            continue  # Old receipts do not prove a haunted or disabled chest is still accessible.
        key = home or f"other-{cell}"
        for form, item in chest["items"].items():
            if not isinstance(item, dict) or type(item.get("count")) is not int or item["count"] <= 0:
                continue
            if not isinstance(item.get("name"), str) or not item["name"].strip():
                continue
            if key not in rows:
                place = chest.get("place")
                rows[key] = {"name": place[:96] if isinstance(place, str) and place else "Other storage"}
            if key not in totals:
                totals[key] = Counter()
            totals[key][form] += item["count"]
            names[key, form] = item["name"][:80]
    for key, counts in totals.items():
        rows[key].update(count=counts.total(), kinds=len(counts), items=[
            {"name": names[key, form], "count": n} for form, n in counts.most_common(3)
        ])
    return list(rows.values())


def _saved_homes(info, counts: dict, ledger: dict) -> list[dict]:
    """Use the same quest and receipt rules as the planner on this checkpoint's branch only."""
    from types import SimpleNamespace

    if not info.parse_complete:
        return []
    recorded = ledger.get("homes")
    if isinstance(recorded, list):
        homes = [h for h in recorded if isinstance(h, dict) and isinstance(h.get("name"), str)
                 and isinstance(h.get("cells"), list) and all(isinstance(c, str) for c in h["cells"])
                 and isinstance(h.get("stage_state"), str) and isinstance(h.get("has_storage"), bool)
                 and isinstance(h.get("has_bed"), bool)]
        return _storage_rows(homes, ledger)

    # Older saves have no catalog snapshot. A missing receipt cannot rule out built-in storage.
    plugins = getattr(info, "plugins", None)
    if not plugins or plugins[0].casefold() != "oblivion.esm":
        return _storage_rows([], ledger)
    from vibqa.play import quest_log
    from vibqa.rt_play import housing_cues

    progress = quest_log._progress(info)
    entries = tuple((fid, max(done), 0) for fid, (done, _) in progress.items() if done)
    receipts = ledger.get("housing_receipts")
    session = SimpleNamespace(
        saved_journal=quest_log.SavedJournal(entries, 0, progress=progress),
        plugins=plugins,
        cur={"possessions": {"items": [{"id": k, "count": n} for k, n in counts.items()]}},
        _stash={"housing_receipts": receipts if isinstance(receipts, list) else []},
    )
    homes = housing_cues.evaluate(session)
    for home in homes:
        if not home["has_storage"] and home["stage_state"] == "unfurnished":
            home["has_storage"] = None
    rows = _storage_rows(homes, ledger)
    for row in rows:
        if "state" in row:
            row["estimated"] = True
    return rows


def _read_character(root: Path, save: Path) -> dict:
    from vibqa.compare.ess_diff import parse_ess
    from vibqa.play import affiliations, made_gear, records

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
    # Enchanting creates new forms whose IDs are local to this save lineage.
    # Reuse the verified parse and keep these records out of the shared master catalog.
    if info.parse_complete:
        bodies = info.raw_extras.get("created_form_bodies", ())
        made = made_gear._read((row for row in bodies if row[0] in made_gear.KINDS), {})
        if made:
            body["_made"] = apparel.Catalog(
                {fid: item.gear for fid, item in made.items() if item.kind != "WEAP"},
                {fid: item.gear for fid, item in made.items() if item.kind == "WEAP"},
            )
    counts = {}
    try:
        counts, body["_wear"] = inventory_and_wear(save)
        body["gold"] = counts.get("0000000F", 0)
    except (OSError, ValueError, IndexError, struct.error):
        pass
    # Checkpoint metadata and the ESS parse are already cached. Never scan another session's stash.
    ledger = checkpoint_metadata(root, save.parent.name).get("stash")
    for read in (
        lambda: {"homes": _saved_homes(info, counts, ledger if isinstance(ledger, dict) else {})},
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


@lru_cache(maxsize=1024)
def _saved_header(save: Path, signature: tuple[int, int]) -> tuple[int | None, str, str]:
    """Level, location and character name, from the header of the save alone."""
    from vibqa.compare.ess_diff import ESS_MAGIC, _read_bstr

    try:
        with save.open("rb") as stream:
            header = stream.read(560)
        if header.startswith(ESS_MAGIC):
            # Magic, game version, executable time, header version/size/save number, name, level.
            name, pos = _read_bstr(header, 12 + 2 + 16 + 12)
            location, _ = _read_bstr(header, pos + 2)
            return struct.unpack_from("<H", header, pos)[0] or None, location.strip(), name.strip()
    except (OSError, ValueError, IndexError, struct.error):
        pass
    return None, "", ""


def _autosave_name(folder: Path) -> str | None:
    """Seeded lab runs can have an autosave without ever creating a checkpoint."""
    path = _local_file(folder.parent, folder.name, "saves", "autosave.ess")
    return (_saved_header(path, _sig(path))[2] or None) if path else None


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
    decision = _latest(d / "situation" / "decisions.jsonl", _sig(d / "situation" / "decisions.jsonl"))
    if isinstance(decision, dict):
        last = store.last_event(d) or {}
        done = _turn(last)
        if _turn(decision) <= done:
            return {"turn": done + 1, "thinking": True}
        now = {key: decision.get(key) for key in ("turn", "source", "action", "why", "note")}
        if target := _action_target(decision.get("action"), last.get("model_obs")):
            now["target"] = target
        return now

    rt_dec = journal.last_line(d / "flight_log" / "decisions.jsonl")
    if isinstance(rt_dec, dict):
        intent = rt_dec.get("intent") if isinstance(rt_dec.get("intent"), dict) else {}
        return {
            "turn": rt_dec.get("turn", 0),
            "source": "model",
            "action": {"type": intent.get("type") or intent.get("intent") or "playing", **intent},
            "why": rt_dec.get("why") or intent.get("summary") or "",
            "note": "",
            "latency_ms": rt_dec.get("latency_ms"),
            "world_frame": rt_dec.get("world_frame"),
        }
    return None


_INCIDENT_ID_RE = re.compile(r"^inc_[0-9]{3,6}_[a-z0-9_]{1,64}$")
_INCIDENT_FILES: dict[str, tuple[str, bool]] = {
    "clip_60s.mp4": ("video/mp4", False),
    "incident_frame.jpg": ("image/jpeg", False),
    "standalone_repro.md": ("text/markdown; charset=utf-8", False),
    "repro_inputs.txt": ("text/plain; charset=utf-8", True),
    "pre_incident.ess": ("application/octet-stream", True),
    "incident.json": ("application/json; charset=utf-8", False),
}


def _incident_dirs(root: Path, sid: str) -> list[Path]:
    inc_root = root / sid / "incidents"
    try:
        info = inc_root.lstat()
        if not stat.S_ISDIR(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            return []
        found = []
        for child in sorted(inc_root.iterdir()):
            if not _INCIDENT_ID_RE.fullmatch(child.name):
                continue
            cinfo = child.lstat()
            if stat.S_ISDIR(cinfo.st_mode) and not (
                getattr(cinfo, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                found.append(child)
        return found
    except OSError:
        return []


def _incidents_sig(root: Path, sid: str) -> tuple:
    return tuple(
        (child.name, tuple(_sig(path) if (path := _local_file(child, name)) else None
                           for name in _INCIDENT_FILES))
        for child in _incident_dirs(root, sid)
    )


def _incidents_list(root: Path, sid: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for child in _incident_dirs(root, sid):
        inc_id = child.name
        meta_p = _local_file(root, sid, "incidents", inc_id, "incident.json")
        meta = store.read_json_cached(meta_p) if meta_p else None
        if not isinstance(meta, dict):
            continue
        base_url = f"/api/ai/sessions/{sid}/incidents/{inc_id}"
        urls: dict[str, str] = {}
        for fname in _INCIDENT_FILES:
            if _local_file(root, sid, "incidents", inc_id, fname) is not None:
                urls[fname] = f"{base_url}/{fname}"
        repro_md = ""
        md_p = _local_file(root, sid, "incidents", inc_id, "standalone_repro.md")
        if md_p is not None:
            try:
                repro_md = md_p.read_text(encoding="utf-8", errors="replace")[:16384]
            except OSError:
                repro_md = ""
        rows.append({**meta, "urls": urls, "repro_markdown": repro_md})
    return rows


@lru_cache(maxsize=128)
def _anomaly_count(path: Path, sig: tuple[int, int]) -> int:
    try:
        with path.open("rb") as stream:
            return sum(chunk.count(b"\n") for chunk in iter(lambda: stream.read(1 << 16), b""))
    except OSError:
        return 0


def _tail_rows(path: Path, count: int) -> list[dict]:
    """Read only the newest complete records, including rows spanning several buffers."""
    from vibqa.play.soak.chapters import reverse_lines

    result = []
    try:
        with path.open("rb") as stream:
            for line in reverse_lines(stream):
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    result.append(item)
                    if len(result) == count:
                        break
    except OSError:
        pass
    return result[::-1]


@lru_cache(maxsize=128)
def _latest(path: Path, sig: tuple):
    return journal.last_line(path) if sig[1] else None


@lru_cache(maxsize=64)
def _rt_snapshot_cached(d: Path, signature: tuple) -> dict[str, Any] | None:
    return _rt_snapshot(d)


def _rt_snapshot(d: Path) -> dict[str, Any] | None:
    fdir = d / "flight_log"
    if not fdir.is_dir():
        return None
    telem = journal.last_line(fdir / "telemetry_10hz.jsonl")
    recent_decs = (
        _tail_rows(fdir / "decisions.jsonl", 12)
        if (fdir / "decisions.jsonl").is_file()
        else []
    )
    s1_dec = next(
        (r for r in reversed(recent_decs) if isinstance(r, dict) and r.get("role") == "decision"),
        None,
    )
    s2_dec = next(
        (r for r in reversed(recent_decs) if isinstance(r, dict) and r.get("role") == "planner"),
        None,
    )
    ckpt_dir = fdir / "checkpoints"
    ckpts = 0
    if ckpt_dir.is_dir():
        try:
            ckpts = sum(1 for p in ckpt_dir.glob("ring_*.ess") if p.is_file())
        except OSError:
            ckpts = 0
    if not any((telem, s1_dec, s2_dec, ckpts)):
        return None
    return {
        "mode": "rt-play",
        "telemetry": telem if isinstance(telem, dict) else None,
        "decision": s1_dec,
        "planner_decision": s2_dec,
        "checkpoints_count": ckpts,
    }


def _rt_outcome_headline(res: dict[str, Any]) -> str:
    inc_n = int(res.get("incidents_count") or 0)
    wf = int(res.get("world_frames") or 0)
    decs = int(res.get("records") or 0)
    parts = [
        f"{inc_n} issue{'s' if inc_n != 1 else ''} caught" if inc_n > 0 else "Clean 60 Hz soak",
        f"{wf:,} frames" if wf > 0 else "",
        f"{decs:,} decisions" if decs > 0 else "",
    ]
    return " · ".join(p for p in parts if p)


def _card(d: Path, *, details: bool = False, active_only: bool = False,
          status: dict | None = None) -> dict[str, Any] | None:
    """What a session tile shows: the current status line, the newest event's observation, result.json and
    the manifest label."""
    st = status if status is not None else _current_status(d)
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
    man_dict = man if isinstance(man, dict) else {}
    decision_mode = (
        man_dict.get("mode")
        or man_dict.get("decision_mode")
        or opts.get("decision_mode")
        or st.get("mode")
        or "classic"
    )
    # The rt-play soak writes its own kind of session. rt-play with a character is a play session (AI-526).
    soak = "rt-play" in (man_dict.get("mode"), st.get("mode"))
    inc_count = (
        int(res["incidents_count"])
        if isinstance(res, dict) and isinstance(res.get("incidents_count"), int)
        else int(st["incidents"])
        if isinstance(st.get("incidents"), int)
        else len(_incident_dirs(d.parent, sid))
    )
    card: dict[str, Any] = {
        "session_id": sid,
        "decision_health": st.get("decision_health"),
        "active": active,
        "state": state,
        "label": opts.get("label") or man_dict.get("label") or None,
        "alignment": opts.get("alignment") or None,
        "decision_mode": decision_mode,
        "soak": soak,
        "build_id": build.get("id"),
        "build_label": build.get("label"),
        "build_sha": (build.get("git_sha") or "")[:10] or None,
        "goal": st.get("goal"),
        "senses": opts.get("senses"),
        "driver": st.get("driver"),
        "model": st.get("model"),
        "planner_driver": man_dict.get("planner_driver") or st.get("planner_driver"),
        "planner_model": man_dict.get("planner_model") or st.get("planner_model"),
        "vision_mode": man_dict.get("vision_mode"),
        "cadence_mode": man_dict.get("cadence_mode"),
        "turn": st.get("turn"),
        "world_frames": (
            res.get("world_frames")
            if isinstance(res, dict) and "world_frames" in res
            else (st.get("seq") if soak else None)
        ),
        "incidents_count": inc_count,
        "max_turns": opts.get("max_turns"),
        "max_active_ms": opts.get("max_active_ms"),
        "wall_limit_s": opts.get("wall_limit_s"),
        "wall_s": st.get("wall_s"),
        "unlimited": all(
            k in opts and opts[k] is None for k in ("max_turns", "max_active_ms", "wall_limit_s")
        ),
        "cost_usd": st.get("cost_usd"),
        "t_ms": st.get("t_ms"),
        "updated_at": st.get("updated_at") or st.get("at"),
        "waiting_reason": st.get("waiting_reason"),
        "frame": (
            _frame_url(sid, _newest_frame(d, frame) if active else frame, version=st.get("pid_started"))
            if _pictures(d)
            else None
        ),
        "mode": mo.get("mode"),
        "hp": vitals.get("hp"),
        "vitals": vitals,
        "quest": (mo.get("quest") or {}).get("name") if isinstance(mo.get("quest"), dict) else None,
        "inventory": mo.get("inventory"),
        "guide_step": ((st.get("guidance") or {}).get("hint") or {}).get("step"),
        "last_action": last.get("action"),
        "last_outcome": lres.get("outcome") or st.get("stop_reason"),
    }
    if active and not details:
        card["now"] = _now(d)
    if isinstance(res, dict):
        checks = res.get("judge_checks") if isinstance(res.get("judge_checks"), dict) else {}
        outcome_doc = res.get("outcome") if isinstance(res.get("outcome"), dict) else None
        headline = outcome_doc.get("headline") if outcome_doc else None
        if not headline and soak:
            headline = _rt_outcome_headline(res)
        card.update(
            {
                "verdict": res.get("verdict"),
                # AI-340: how the run went, from game data; the verdict only says whether the goal was met.
                "outcome": outcome_doc.get("label") if outcome_doc else None,
                "outcome_headline": headline,
                "stop_reason": res.get("stop_reason"),
                "finished_at": res.get("finished_at"),
                "wall_s": res.get("wall_s"),
                "gate": checks.get("gate"),
                "model_turns": (
                    res.get("model_turns") if res.get("model_turns") is not None else res.get("records")
                ),
                "cost_usd": res.get("cost_usd", card["cost_usd"]),
            }
        )
    level = (node.get("advancement") or {}).get("level") or (mo.get("last_checkpoint") or {}).get("level")
    card["level"] = level if type(level) is int and level > 0 else None
    card["gold"] = st.get("gold") if type(st.get("gold")) is int else None  # live, from the session status
    if not details:
        _add_save_header(card, d, st, node, mo)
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
        # Detail polls defer the save reads until their ETag has missed.
        card["_node"] = node
    return card


def _add_save_header(card: dict, d: Path, st: dict, node: dict, mo: dict) -> None:
    location = st.get("location") or mo.get("place")
    saved_place, card["character_name"] = "", None
    if node and (path := _local_file(d.parent, "_nodes", node["node_id"], "save.ess")):
        saved_level, saved_place, name = _saved_header(path, _sig(path))
        card["level"], card["character_name"] = card["level"] or saved_level, name or None
    if not card["character_name"] and not card["soak"]:
        card["character_name"] = _autosave_name(d)
    cell = mo.get("cell")
    if not location and saved_place and cell and str(node.get("cell_id")).upper() == "0X" + str(cell).upper():
        location = saved_place
    if not location and mo.get("current_area") == "open world":
        location = "Cyrodiil wilderness"
    if not location and cell:
        location = "Cell " + str(cell)
    card["location"] = location or (f"Last save · {saved_place}" if saved_place else None)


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
    """Load the weapon/armor catalog of the active files once for live equipped-gear readouts."""
    for esm in (
        Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion\Data\Oblivion.esm"),
        Path(r"E:\SteamLibrary\steamapps\common\Oblivion\Data\Oblivion.esm"),
        Path(r"D:\SteamLibrary\steamapps\common\Oblivion\Data\Oblivion.esm"),
    ):
        if esm.is_file():
            try:
                return apparel.load(esm, load_order(esm, None)[1:])
            except Exception:
                return None
    return None


def _turn_path(d: Path) -> Path | None:
    # Both packed sessions and the chapter writer publish this fast path.
    if tail := _local_file(d.parent, d.name, "turns.tail.jsonl"):
        return tail
    if files := _chapter_files(d, "turns.jsonl"):
        return files[-1]
    for name in ("turns.jsonl", "turns.jsonl.xz"):
        if path := _local_file(d.parent, d.name, name):
            return path
    return None


@lru_cache(maxsize=8)
def _packed_tail(path: Path, sig: tuple) -> bytes:
    """Old archives without a separate tail. Retain at most one watch window."""
    try:
        with lzma.open(path, "rb") as stream:
            tail = b""
            while chunk := stream.read(watch.TAIL):
                tail = (tail + chunk)[-watch.TAIL:]
            return tail
    except (OSError, EOFError, lzma.LZMAError):
        return b""


@lru_cache(maxsize=128)
def _live_equipment_cached(
    path_str: str, sig: tuple[int, int], wear: tuple[tuple[str, float | None], ...],
    made: apparel.Catalog | None,
) -> dict[str, Any] | None:
    """Tail-read a bounded window of turns.jsonl to extract live equipped weapons & armor from the game."""
    pos_data: dict[str, Any] | None = None
    turn_num: int | None = None
    for rec in reversed(_turn_rows(Path(path_str), sig)):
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
        # Turns identify base forms, not individual copies. The save marks the copy that was worn.
        key = str(item.get("id"))
        if (
            not maximum or key not in saved or pos_data.get("items_complete") is not True
            or counts[key] != 1 or type(item.get("count")) is not int or item["count"] < 1
            or protocol.FORM_TYPES.get(item.get("ft")) != kind
        ):
            return None
        health = saved[key]
        return 100 if health is None else int(100 * health / maximum)

    master = _apparel_catalog()
    weapons: list[dict[str, Any]] = []
    armor: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []
    for it in items:
        if it.get("equipped") is not True:
            continue
        fid = str(it.get("id") or "")
        cat = made if fid.startswith("FF") else master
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
            slots = list(dict.fromkeys("head" if s == "hair" else s for s in piece.slots()))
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


def _live_equipment(d: Path, wear: dict[str, float | None], made: apparel.Catalog | None):
    if path := _turn_path(d):
        return _live_equipment_cached(str(path), _tail_key(d, path), tuple(wear.items()), made)
    return None


@lru_cache(maxsize=16)
def _legacy_tail_sig(path: Path, bucket: int):
    return _sig(path)


def _tail_key(d: Path, path: Path):
    # Only legacy readers without a status stream need a sampling window.
    if path.name == "turns.tail.jsonl" and not _status_path(d) and not (d / "result.json").exists():
        return _legacy_tail_sig(path, int(time.monotonic() / 1.5))
    return _sig(path)


@lru_cache(maxsize=10)
def _turn_rows(path: Path, sig: tuple) -> list[dict]:
    if path.suffix == ".xz":
        return watch.parse_records(_packed_tail(path, sig))
    return watch.records(path, sig[1])


@lru_cache(maxsize=1)
def _names(master: Path, cache: Path) -> NameIndex | None:
    try:
        return load_index(master, cache)
    except (OSError, ValueError, KeyError):
        return None


@lru_cache(maxsize=32)
def _watched(path: Path, sig: tuple[int, int], last: _Same, master: Path | None, root: Path) -> dict | None:
    index = _names(master, root / "_cache") if master and master.is_file() else None
    # What the character was shown has the names the game's master file does not: another plugin's people.
    told = {row["ref"]: row["name"] for row in [*(last.value.get("nearby") or ()), last.value.get("target")]
            if isinstance(row, dict) and row.get("ref") and row.get("name")}
    steps = watch.observations(_turn_rows(path, sig))
    return watch.look(steps, last.value,
                      lambda ref, base: told.get(ref) or (index.name_of(ref, base) if index else None))


class _Same:
    """An observation as a part of a cache key: it is the same while its file is."""

    def __init__(self, value: dict[str, Any], key: tuple[int, int]) -> None:
        self.value, self.key = value, key

    def __hash__(self) -> int:
        return hash(self.key)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Same) and other.key == self.key


class _Replay(NamedTuple):
    turns: tuple[Path, tuple[int, int]]
    event_sig: tuple[int, int]
    observed: dict | None


class _LiveTurns:
    """Serve the last complete watch view while refreshing a growing chapter.

    One outstanding replay per viewer-independent path. The published signature
    also participates in the ETag so the final update survives an idle game.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.published = None
        self.pending = False

    def build(self, turns, last, master):
        try:
            seen = _observe(turns, last, master, turns[0].parent.parent)
            self.published = _Replay(turns, last.key, seen)
        finally:
            with self.lock:
                self.pending = False

    async def schedule(self, pool, turns, last, master):
        with self.lock:
            if not self.pending and self.published[:2] != (turns, last.key):
                self.pending = True
                pool.submit(self.build, turns, last, master)


def _observe(turns, last, master, root):
    try:
        return _watched(*turns, last, master, root) if turns else None
    except (KeyError, TypeError, ValueError):  # a record of an older shim
        return None


def _situation_now(d: Path, sit_sig: tuple, seen: dict | None):
    snapshot = _situation_snapshot(d, sit_sig)
    if seen is None:
        return snapshot, {}
    snapshot = snapshot or {"mode": None, "anomaly_count": 0, "anomalies": []}
    belief, forecast = snapshot.get("belief") or {}, snapshot.get("forecast") or {}
    kept = {k: belief[k] for k in ("revision", "commitment") if k in belief}
    return {
        **snapshot, "unaware": seen["unaware"],
        "belief": {**seen["belief"], "revision": None, **kept},
        "forecast": {**forecast, "exchange": seen["exchange"]},
    }, seen["now"]


@lru_cache(maxsize=64)
def _situation_snapshot(d: Path, signature: tuple) -> dict | None:
    """What the session wrote last: the situation model's belief, forecast, reflex verdict, and anomalies.
    None for Classic."""
    sdir = d / "situation"
    if not sdir.is_dir():
        return None
    meta = store.read_json_cached(sdir / "meta.json") or {}
    belief = journal.last_line(sdir / "beliefs.jsonl")
    forecast = journal.last_line(sdir / "forecasts.jsonl")
    decision = _latest(sdir / "decisions.jsonl", _sig(sdir / "decisions.jsonl"))
    reflex = journal.last_line(sdir / "reflex.jsonl")
    log = sdir / "anomalies.jsonl"
    anomalies = _tail_rows(log, 5)
    if not any((belief, forecast, decision, anomalies)):
        return None
    return {
        "mode": meta.get("mode", "situation-v1"),
        "belief": belief,
        "forecast": forecast,
        "decision": decision,
        "reflex": reflex,
        "anomaly_count": _anomaly_count(log, _sig(log)),
        "anomalies": anomalies[-5:],
    }


_DECISION_LOGS = ("choices", "plans", "decisions", "overtaken")


def _stats_sig(d):
    snap = _sig(d / "decision_stats.json")
    return (snap, *(_sig(d / "situation" / f"{name}.jsonl") for name in _DECISION_LOGS))


@lru_cache(maxsize=96)
def _recent(path, sig):
    """Small fixed byte and record budgets, even with a torn or oversized last line."""
    try:
        with path.open("rb") as stream:
            stream.seek(max(0, sig[1] - 128 * 1024))
            data = stream.read(min(sig[1], 128 * 1024))
    except OSError:
        return []
    return watch.parse_records(b"\n".join(data.rsplit(b"\n", 65)[-65:]))[-64:]


def _pct(part, total):
    return round(100 * part / total, 1) if total else None


def _percentile(values, q=0.5):
    known = sorted(v for v in values if isinstance(v, (float, int)) and math.isfinite(v))
    return round(known[math.ceil(len(known) * q) - 1], 3) if known else None


def _loop(rows):
    frames = gap = settle = carried = drops = 0
    cadence = []
    steps = 0
    for step in reversed(rows):
        obs = step.get("after") or {}
        result = step.get("result") or {}
        total = int(obs.get("frames_run") or result.get("frames_run") or 0)
        if steps and frames + total > 60 * 60:
            break
        steps += 1
        lost = min(total, int(obs.get("gap_frames") or result.get("gap_frames") or 0))
        frames += total
        gap += lost
        settle += int(obs.get("settle_frames") or result.get("settle_frames") or 0)
        if total:
            cadence.append(total * 1000 / 60)
        if step.get("had_carry") or "\ncarry " in str(step.get("compiled")):
            carried += 1
            drops += int(lost >= 6)
    return dict(steps=steps, controlled_frames=frames - gap, gap_frames=gap, settle_frames=settle,
                total_frames=frames, duty_cycle_pct=_pct(frames - gap, frames), gap_pct=_pct(gap, frames),
                cadence_p50_ms=_percentile(cadence), cadence_p95_ms=_percentile(cadence, .95),
                step_overhead_p50_ms=None, step_overhead_p95_ms=None, obs_build_p50_ms=None,
                obs_build_p95_ms=None, shot_p50_ms=None, shot_p95_ms=None, log_io_p50_ms=None,
                log_io_p95_ms=None, carry_steps=carried, carry_drops=drops,
                carry_continuity_pct=_pct(carried - drops, carried), think_frames=None,
                stand_by_s=None, think_pause_pct=None)


def _ms(row, key="latency"):
    if (value := row.get(key + "_ms")) is not None:
        return value
    if (value := row.get(key + "_s")) is not None:
        return round(value * 1000, 2)
    return None


def _layers(choices, plans, decisions, overtaken, planner, steps):
    latencies = [_ms(r) for r in plans]
    calls = [r for r in choices if r.get("tokens") or r.get("source") == "decision"]
    waits = [_ms(r, "waited") or _ms(r) for r in calls]
    hits = sum(r.get("from") == "plan" for r in choices)
    sources = Counter(r.get("source") for r in decisions)
    return dict(
        planner=dict(model=planner, calls=len(plans), errors=sum(bool(r.get("error")) for r in plans),
                     timeouts=sum("timeout" in str(r.get("error")).lower() for r in plans),
                     invalidations=None, latency_p50_ms=_percentile(latencies),
                     latency_p95_ms=_percentile(latencies, .95), queue_wait_p50_ms=None,
                     tokens_in=None, tokens_out=None, cost_usd=sum(r.get("cost_usd") or 0 for r in plans),
                     triggers=dict(Counter(r["why"] for r in plans if r.get("why")))),
        arbiter_situation=dict(total=len(decisions), plan_hits=hits, llm_calls=len(calls),
                               arbiter_preempts=sources["arbiter"],
                               plan_hit_rate_pct=_pct(hits, len(choices)),
                               llm_wait_p50_ms=_percentile(waits), llm_wait_p95_ms=_percentile(waits, .95),
                               sure_p50=_percentile(r.get("sure") for r in calls),
                               tokens_in=sum(r.get("tokens") or 0 for r in calls),
                               cost_usd=sum(r.get("cost_usd") or 0 for r in calls),
                               overtaken=sum(not r.get("stood_s") for r in overtaken)),
        overrides=dict(reflex_slices=sources["reflex"], onward_steps=sources["onward"],
                       skill_steps=sum(r.get("actor") == "skill" for r in steps),
                       vision_replans=sources["vision"], fallbacks=sources["fallback"]))


def _decision(row, choice, mind):
    action = row.get("action") or choice.get("action") or {}
    return dict(turn=_turn(row), at=row.get("at") or choice.get("at"), t_ms=row.get("t_ms"),
                why=row.get("why") or choice.get("text"), layer=row.get("source") or "decision",
                model=row.get("model") or (mind if choice.get("tokens") else None),
                latency_ms=_ms(choice) or _ms(row), gap_frames=row.get("gap_frames"),
                carry_dropped=row.get("carry_dropped"), sure=choice.get("sure", row.get("sure")),
                action=action, action_label=choice.get("text") or action.get("type"),
                outcome=row.get("outcome"), frames_run=row.get("frames_run"))


def _timestamp(stamp):
    try:
        return datetime.fromisoformat(stamp).timestamp()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


@lru_cache(maxsize=32)
def _sample(d, status, mode, signatures, turns):
    """Before a handover we can recover a sample, never unrecorded whole-session timings."""
    st = status.value
    choices, plans, decisions, overtaken = [
        _recent(d / "situation" / f"{name}.jsonl", sig) if sig[1] else []
        for name, sig in zip(_DECISION_LOGS, signatures, strict=True)]
    rows = _turn_rows(*turns) if turns else []
    if not (choices or plans or decisions or rows):
        return None
    mind, _, planner = str(st.get("model") or "").partition(" + ")
    planner = st.get("planner_model") or planner or None
    by_turn = {_turn(r): r for r in choices}
    recent = [_decision(r, by_turn.get(_turn(r), {}), mind) for r in (decisions or choices)[-20:]]
    last = recent[-1] if recent else {}
    latest = plans[-1] if plans else {}
    plan = latest.get("plan") or {}
    tasks = plan.get("steps") or []
    live = dict(health="sampled", active_layer=last.get("layer"), active_mind=mind, planner_model=planner,
                intent=last.get("why"), goal=st.get("goal"), errand=plan.get("strategy"),
                plan_epoch=latest.get("epoch"), plan_open=None, plan_total=len(tasks) or None,
                planner_inflight=None, planner_wait_ms=None, planner_trigger=latest.get("why"),
                last_dec_ms=last.get("latency_ms"), last_sure=last.get("sure"))
    updated = st.get("updated_at") or st.get("at")
    cutoff = (_timestamp(updated) or 0) - 60
    window = [r for r in choices if (_timestamp(r.get("at")) or cutoff) >= cutoff]
    first = _turn(window[0]) if window else st.get("turn") or 0
    now_ms = st.get("t_ms") or 0
    stood = [r for r in overtaken if (r.get("t_ms") or 0) >= now_ms - 60000]
    loop = _loop(rows)
    loop["stand_by_s"] = sum(r.get("stood_s") or 0 for r in stood)
    span = round(loop["total_frames"] / 60, 2)
    layers = _layers(window, [r for r in plans if _turn(r) >= first],
                     [r for r in decisions if _turn(r) >= first], stood, planner, rows[-loop["steps"]:])
    session_loop = {key: None for key in loop}
    session_loop["steps"] = st.get("records")
    session_layers = {k: dict.fromkeys(v) for k, v in layers.items()}
    session_layers["planner"].update(model=planner, triggers={})
    return dict(schema="decision-stats/1", updated_at=updated, decision_mode=mode, live=live,
                window_60s=dict(span_s=span, loop=loop, layers=layers),
                session=dict(span_s=st.get("wall_s"), loop=session_loop, layers=session_layers),
                recent_decisions=recent)


def _stats(d, st, mode, sig, turns, status_sig):
    if sig[0][1]:
        snapshot = store.read_json_cached(d / "decision_stats.json")
        if isinstance(snapshot, dict) and snapshot.get("schema") == "decision-stats/1":
            return snapshot
    if not any(size for _, size in sig[1:]) and "rt-play" not in (mode, st.get("driver")):
        return None
    try:
        return _sample(d, _Same(st, status_sig), mode, sig[1:], turns)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None  # incompatible legacy records must not break the session page


def _card_health(stats):
    live = stats.get("live") or {}
    loop = (stats.get("window_60s") or {}).get("loop") or {}
    fields = ("health", "active_layer", "active_mind", "intent", "goal", "plan_open", "plan_total",
              "planner_inflight", "last_dec_ms")
    return dict({k: live.get(k) for k in fields}, duty_cycle_60s_pct=loop.get("duty_cycle_pct"),
                gap_60s_pct=loop.get("gap_pct"), step_cadence_ms=loop.get("cadence_p50_ms"),
                think_60s_pct=loop.get("think_pause_pct"), carry_drops_60s=loop.get("carry_drops"))


def _health(d, st, mode, status_sig):
    path = _local_file(d.parent, d.name, "turns.tail.jsonl")
    stats = _stats(d, st, mode, _stats_sig(d), (path, _sig(path)) if path else None, status_sig)
    return _card_health(stats) if stats else None


def register_ai_routes(app: FastAPI, artifacts_root: Path, *, max_total_games: int = 12,
                       master: Path | None = None) -> None:
    root = (artifacts_root / "ai_sessions").resolve()
    db_path = artifacts_root / "db" / "vibqa.sqlite"
    thumbs = _ThumbCache(_THUMB_CACHE_MAX)
    slots_cache: dict[str, Any] = {"at": 0.0, "value": None}
    list_cache: dict[str, Any] = {"at": 0.0, "key": None, "value": None}
    lock = threading.Lock()
    index = store.SessionIndex(root)
    app.state.ai_index = index
    calls = ledger.Reader(root / ledger.NAME)
    busy_with = doings.Doings(root)
    replay = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai-watch")
    live_turns = lru_cache(maxsize=16)(lambda path: _LiveTurns())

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
        if _status_path(d) is None:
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
                st_sig = (
                    _status_sig(d),
                    _sig(d / "events.jsonl"),
                    _sig(d / "situation" / "decisions.jsonl"),
                    _sig(d / "flight_log" / "decisions.jsonl"),
                    _sig(d / "incidents"),
                )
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
                    card.update(live_state.video_state(artifacts_root, d.name, _current_status(d) or {}))
                card["decisions"] = calls.of(d.name)
                if card["active"] and not card["decision_health"]:
                    card["decision_health"] = _health(
                        d, _current_status(d) or {}, card["decision_mode"], st_sig[0])
                sig.append((
                    d.name, st_sig, _sig(d / "result.json"), card["active"], card["level"],
                    card["character_name"], card["location"],
                    card["vitals"], card["frame"], card.get("video"), card.get("recording"),
                    card["decisions"], card["decision_health"],
                ))
            hit = {"active": active, "recent": done, "_sig": sig}
            with lock:
                list_cache.update(at=now, key=recent, value=hit)
        sl = slots()
        body = {"active": hit["active"], "recent": hit["recent"], "slots": sl}
        tag = _etag(hit["_sig"], sl.get("in_use"), sl.get("processes"), sl.get("sweep_reserved"))
        return _json(request, body, tag)

    @app.get("/api/ai/find")
    def ai_find(q: str = Query("", max_length=96)) -> dict[str, Any]:
        """Finished sessions by the words in their names and labels, however old. The list above has the
        newest 24 of three thousand, so last week's back-pedal fights were nowhere to be found (AI-554)."""
        cards = [_card(d) for d in matching(index.everything(), q)[:FOUND]]
        return {"recent": [{**card, "decisions": calls.of(card["session_id"])} for card in cards
                           if card and not card["active"]]}

    from vibqa.web import ai_map
    from vibqa.web.ai_hall import hall, history
    from vibqa.web.ai_reports import Report
    from vibqa.web.ai_soak import SoakReport
    from vibqa.web.build_stability import build_report, stability

    heroes = Report(root, "hall", lambda *args: history(*args, master=master))
    heroes.warm()
    hall_cache: OrderedDict[tuple[Any, ...], tuple[str, bytes]] = OrderedDict()
    hall_cache_lock = threading.Lock()
    cfg = getattr(app.state, "cfg", None)
    exits = Report(root, "stability-exits-kept", lambda *args: stability(*args, cfg=cfg))

    engines = SoakReport(root)

    @app.get("/api/ai/soak")
    def ai_soak(request: Request) -> Response:
        body = engines.snapshot()
        return _json(request, body, _etag(body))

    @app.get("/api/ai/hall")
    def ai_hall(request: Request) -> Response:
        data, status = heroes.snapshot()
        if data is None or status.get("error"):
            body = dict(status=status, report=None)
            return _json(request, body, _etag(body))
        params = dict(request.query_params)
        map_bounds = ai_map.bounds(master)
        cache_key = (
            id(data),
            status.get("updated"),
            map_bounds is not None,
            tuple(sorted((k, v) for k, v in params.items() if v)),
        )
        with hall_cache_lock:
            cached = hall_cache.get(cache_key)
            if cached is not None:
                hall_cache.move_to_end(cache_key)
        if cached is None:
            report = hall(data, params)
            report["map"] = map_bounds
            clean_status = {"updated": status["updated"]} if "updated" in status else {}
            payload = json.dumps(
                {"status": clean_status, "report": report},
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
            tag = '"' + hashlib.blake2s(payload, digest_size=10).hexdigest() + '"'
            cached = (tag, payload)
            with hall_cache_lock:
                hall_cache[cache_key] = cached
                hall_cache.move_to_end(cache_key)
                while len(hall_cache) > 32:
                    hall_cache.popitem(last=False)
        tag, payload = cached
        headers = {"ETag": tag, "Cache-Control": "no-cache"}
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304, headers=headers)
        return Response(content=payload, media_type="application/json", headers=headers)

    @app.get("/api/ai/hall/cyrodiil.jpg")
    def cyrodiil() -> Response:
        image = ai_map.backdrop(master, root.parent / "db")
        if not image:
            raise HTTPException(404, "Cyrodiil map unavailable")
        return Response(image, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/builds/{build_id}/stability")
    def build_stability(request: Request, build_id: int) -> Response:
        data, status = exits.snapshot()
        body = dict(status=status, report=build_report(data, db_path, build_id) if data is not None else None)
        return _json(request, body, _etag(body))

    @app.get("/api/ai/sessions/{sid}/lifetime")
    def ai_lifetime(request: Request, sid: str) -> Response:
        from vibqa.web.ai_lifetime import lifetime

        body = lifetime(session_dir(sid))
        return _json(request, body, _etag(sid, body))

    @app.get("/api/ai/sessions/{sid}")
    def ai_session(request: Request, sid: str, since: int = -1, limit: int = 60) -> Response:
        d = session_dir(sid)
        limit = max(1, min(400, int(limit)))
        status_sig = _status_sig(d)
        event_sig = _sig(d / "events.jsonl")
        st = _current_status(d)
        card = _card(d, details=True, status=st)
        if card is None:
            raise HTTPException(404, "Session not found")
        man = store.read_json_cached(d / "manifest.json") or {}
        res = store.read_json_cached(d / "result.json")
        snapshot = (man.get("options") or {}).get("breadcrumbs")
        batch = None
        if isinstance(snapshot, dict):
            batch = {"sha256": snapshot.get("sha256"),
                     "available": sum(1 for e in snapshot.get("entries", []) if e.get("status") != "retired")}
        review_path = _local_file(root, sid, "breadcrumbs_review.json")
        review_sig = _sig(review_path) if review_path else None
        since = int(since)
        mo = _model_obs(d, st)
        node = card.pop("_node")
        save = _local_file(root, "_nodes", node["node_id"], "save.ess") if node else None
        autosave = _local_file(root, sid, "saves", "autosave.ess")
        ckpt_sig = (st.get("checkpoint_id"), node.get("node_id"), node.get("save_sha256"),
                    _sig(save) if save else None, _sig(autosave) if autosave else None)
        plan = card.pop("_plan")
        sit_sig = tuple(_sig(d / "situation" / name) for name in (
            "beliefs.jsonl", "decisions.jsonl", "forecasts.jsonl", "reflex.jsonl",
            "anomalies.jsonl", "meta.json"))
        stats_sig = _stats_sig(d)
        mt, size = _sig(d / "flight_log" / "telemetry_10hz.jsonl")
        rt_sig = (
            (mt // 1_000_000_000, int(size > 0)),
            _sig(d / "flight_log" / "decisions.jsonl"),
            _sig(d / "incidents"),
        )
        turns_sig = (path, _sig(path)) if (path := _turn_path(d)) else None
        refresh = None
        published = turns_sig, event_sig
        view = None
        if card["active"]:
            card.update(live_state.video_state(artifacts_root, sid, st))
            if turns_sig and path.name == "turns.tail.jsonl" and turns_sig[1][1] > watch.TAIL:
                view = live_turns(path)
                prior = view.published
                if prior is None or prior.turns[1][1] > turns_sig[1][1]:
                    view.build(turns_sig, _Same(mo, event_sig), master)
                    prior = view.published
                published, observed = prior[:2], prior.observed
                if published != (turns_sig, event_sig):
                    refresh = BackgroundTask(view.schedule, replay, turns_sig, _Same(mo, event_sig), master)
        card["decisions"] = calls.of(sid)
        recordings = live_state.recordings(artifacts_root, sid)
        incidents_sig = _incidents_sig(root, sid)
        timeline = f"/api/ai/sessions/{sid}/timeline.html" if (d / "timeline.html").is_file() else None
        tag = _etag(
            sid, status_sig, event_sig, _sig(d / "result.json"), review_sig, sit_sig,
            _sig(d / "manifest.json"), rt_sig, stats_sig, card["active"], incidents_sig,
            turns_sig, published, timeline, ckpt_sig, plan,
            card["vitals"], card["frame"],
            card.get("video"), card.get("recording"), recordings, since, limit, card["decisions"]
        )
        if request.headers.get("if-none-match") == tag:
            response = _json(request, {}, tag)
            response.background = refresh
            return response
        _add_save_header(card, d, st, node, mo)
        if card["active"]:
            card["now"] = _now(d)
        character = _character(root, node)
        if character:
            card["level"] = character["level"]
        wear = character.pop("_wear", {}) if character else {}
        made = character.pop("_made", None) if character else None
        incidents = _incidents_list(root, sid)
        review = store.read_json_cached(review_path) if review_path else None
        turns_sig, _ = published
        events = []
        if since < 0 or _turn(store.last_event(d)) > since:
            events = store.tail_events(d, since=since - 1 if since >= 0 else since, limit=limit + 1)
        kept = _pictures(d)
        seen = None  # what the model saw before the turn: the observation after the previous one
        for ev in events:
            after = ev.pop("model_obs", None)  # shown once, in the observation panel
            if target := _action_target(ev.get("action"), seen):
                ev["target"] = target
            seen = after
            if "guidance" not in ev and isinstance(after, dict) and after.get("walkthrough"):
                # Legacy events only contain the post-action observation. Never label it as delivered.
                ev["after_hint"] = after["walkthrough"]
            ev["frame_url"] = (
                _frame_url(sid, ev.get("frame"), 160, version=st.get("pid_started")) if kept else None
            )
        # The one before the first is only there for its observation.
        events = [ev for ev in events if _turn(ev) > since][-limit:]
        rt_snap = _rt_snapshot_cached(d, rt_sig)
        if view is None:
            observed = _observe(turns_sig, _Same(mo, event_sig), master, d.parent)
        situation, now_seen = _situation_now(d, sit_sig, observed)
        stats = _stats(d, st, card["decision_mode"], stats_sig, turns_sig, status_sig)
        if stats and not card["decision_health"]:
            card["decision_health"] = _card_health(stats)
        mo = {**mo, **now_seen}
        body = {
            "session": card,
            "recordings": recordings,
            "decision_mode": card["decision_mode"],
            "decision_stats": stats,
            "equipment": (_live_equipment_cached(str(path), turns_sig[1], tuple(wear.items()), made)
                          if turns_sig else None),
            "situation": situation,
            "rt": rt_snap,
            "incidents": incidents,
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
                    "visited_cells",
                    "top_menu",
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
            "timeline_url": timeline,
        }
        response = _json(request, body, tag)
        response.background = refresh
        return response

    frame_wait_sem = asyncio.Semaphore(3)

    @app.get("/api/ai/sessions/{sid}/frames/{name}")
    async def ai_frame(sid: str, name: str, w: int | None = None) -> Response:
        if not re.fullmatch(r"t[0-9]{4,6}\.(?:png|webp)", name):
            raise HTTPException(404, "Frame not found")
        p = await _awaited(await asyncio.to_thread(session_dir, sid), name, frame_wait_sem)
        if p is None:
            raise HTTPException(404, "Frame not found")
        return await asyncio.to_thread(frame_response, p, w)

    def frame_response(p: Path, w: int | None) -> Response:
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

    @app.get("/api/ai/sessions/{sid}/incidents/{inc_id}/{filename}")
    def ai_incident_file(
        sid: str,
        inc_id: str,
        filename: str,
        download: bool = False,
    ) -> FileResponse:
        if not _INCIDENT_ID_RE.fullmatch(inc_id) or filename not in _INCIDENT_FILES:
            raise HTTPException(404, "Incident artifact not found")
        session_dir(sid)
        p = _local_file(root, sid, "incidents", inc_id, filename)
        if p is None:
            raise HTTPException(404, "Incident artifact not found")
        media_type, default_attach = _INCIDENT_FILES[filename]
        dl_name = f"{sid}_{inc_id}_{filename}" if (download or default_attach) else None
        return FileResponse(
            p,
            media_type=media_type,
            filename=dl_name,
            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"},
        )

    @app.get("/api/ai/usage")
    def ai_usage(request: Request) -> Response:
        """Every call of a decision model, also those of no session (AI-549)."""
        body = calls.summary()
        body = {**body, "doing": busy_with.summary(calls.changed_choices())}
        return _json(request, body, _etag(body))

    @app.get("/api/ai/slots")
    def ai_slots() -> dict[str, Any]:
        return slots()
