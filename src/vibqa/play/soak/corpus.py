"""Extract small offline benchmark inputs once per immutable recording. No driver or game imports."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import tempfile
import zlib
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from vibqa.play import journal
from vibqa.play.store import SESSION_ID_RE

from . import recording
from .chapters import read_chapter

CACHE = "play-benchmark-v1"
_NODE = re.compile(r"(.+)_t(\d+)$")


def atomic(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    file = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(file.name)
    try:
        with file:
            file.write(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _stamp(path):
    try:
        stat = os.stat(path)
        return stat.st_mtime_ns, stat.st_size
    except FileNotFoundError:
        return None


def _journal(path):
    return _stamp(path) or _stamp(path + ".xz")


def sources(root, recent=None):
    """Newest completed sessions with journals. Nodes use the checkpoint writer's <sid>_tNNNNN format."""
    sessions = []
    for d in os.scandir(root):
        if (
            d.name.startswith(("_", "."))
            or not SESSION_ID_RE.fullmatch(d.name)
            or not d.is_dir(follow_symlinks=False)
        ):
            continue
        end = _stamp(d.path + "/result.json")
        if not end:
            continue
        turns = _journal(d.path + "/turns.jsonl")
        chapters = []
        if os.path.isdir(d.path + "/chapters"):
            for c in recording._chapters(Path(d.path)):
                chapters.append((c.name, _stamp(c / "seal.json"), _journal(str(c / "turns.jsonl"))))
        if turns or chapters:
            sessions.append((end[0], d.name, turns, chapters))
    selected = sorted(sessions, reverse=True)[:recent]
    ids = {sid for _, sid, *_ in selected}
    nodes = defaultdict(list)
    if (root / "_nodes").is_dir():
        for d in os.scandir(root / "_nodes"):
            match = _NODE.fullmatch(d.name)
            if match and match[1] in ids and d.is_dir(follow_symlinks=False):
                stamp = _stamp(d.path + "/node.json")
                if stamp:
                    nodes[match[1]].append((d.name, stamp))
    for end, sid, turns, chapters in selected:
        base = str(root / sid / "situation") + "/"
        logs = (
            [_journal(base + name + ".jsonl") for name in ("decisions", "beliefs", "forecasts")]
            if os.path.isdir(base)
            else [None, None, None]
        )
        saves = sorted(nodes[sid])
        key = hashlib.sha256(repr((end, turns, chapters, logs, saves)).encode()).hexdigest()
        yield root, sid, key, [s[0] for s in saves]


def _rows(folder, saved):
    """Avoid decoding every large skill step in old runs. Fall back for noncanonical JSON."""
    path = folder / "turns.jsonl"
    if journal.kept(path):
        with journal.open_lines(path) as stream:
            for line in stream:
                if line.startswith(b'{"turn":'):
                    n = line[8 : line.find(b",", 8, 32)]
                    if n.isdigit() and int(n) not in saved and b'"actor":"skill"' in line[:100]:
                        continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row
    for chapter in recording._chapters(folder):
        yield from read_chapter(chapter)


def _pack(row):
    pack = row.get("possessions") or {}
    if not pack.get("items"):
        return None
    return {k: pack[k] for k in ("items", "items_complete", "stacks", "stacks_complete") if k in pack}


def _combat(folder, attacks):
    if not attacks:
        return
    decisions = {
        r["turn"]: r
        for r in recording.legacy(folder / "situation/decisions.jsonl")
        if (r.get("action") or {}).get("type") == "attack" and "turn" in r
    }
    for case in attacks:
        decision = decisions.get(case["model_turn"])
        if decision and decision["action"].get("ref") == case["ref"]:
            case["revision"] = decision.get("revision")
            case["sim_frame"] = decision.get("sim_frame")
    by_key = defaultdict(list)
    for case in attacks:
        if case.get("revision") is not None:
            by_key[case["revision"], case["sim_frame"]].append(case)
    if not by_key:
        return
    for name in ("beliefs", "forecasts"):
        for row in recording.legacy(folder / f"situation/{name}.jsonl"):
            for case in by_key.get((row.get("revision"), row.get("sim_frame")), ()):
                if name == "beliefs":
                    case["belief"] = {k: row.get(k) for k in ("revision", "sim_frame", "player", "hostiles")}
                else:
                    case["forecast"] = row.get("exchange")


def extract(source):
    root, sid, key, node_names = source
    folder = root / sid
    saved = {}
    for name in node_names:
        node = json.loads((root / "_nodes" / name / "node.json").read_bytes())
        if node.get("session_id") == sid and type(node.get("turn")) is int:
            stats = node.get("advancement") or {}
            saved[node["turn"]] = dict(
                node=name, stats={k: stats.get(k) for k in ("skills", "custom_class")}, pack=_pack(node)
            )
    attacks = []
    first = None
    for row in _rows(folder, saved):
        turn = row.get("turn")
        if first is None or turn in saved:
            pack = _pack(row.get("after") or {})
            if turn in saved:
                node = saved[turn]
                if node["pack"] is None:
                    node["pack"] = pack
            if first is None and pack and pack.get("items_complete") is True:
                first = dict(turn=turn, pack=pack)
        action = row.get("action") or {}
        if action.get("type") != "attack":
            continue
        result = row.get("result") or {}
        detail = result.get("go_to") or result
        frames = detail.get("frames")
        if frames is None:
            start = (row.get("before") or {}).get("world_frame")
            end = (row.get("after") or {}).get("world_frame")
            if type(start) is int and type(end) is int:
                frames = end - start
        attacks.append(
            dict(
                turn=turn,
                model_turn=row.get("model_turn"),
                ref=action.get("ref"),
                outcome=detail.get("outcome") or result.get("stop_reason"),
                frames=frames,
            )
        )
    packs = [dict(turn=t, **v) for t, v in saved.items() if v["pack"]]
    if first and first["turn"] not in saved:
        packs.append(first)
    _combat(folder, attacks)
    return dict(key=key, session=sid, nodes=len(node_names), inventories=packs, attacks=attacks)


def location(source):
    root, sid, *_ = source
    return root / "_cache" / CACHE / (sid + ".json.gz")


def read(source):
    try:
        data = json.loads(gzip.decompress(location(source).read_bytes()))
        if data["key"] == source[2] and data["session"] == source[1]:
            return data
    except (OSError, EOFError, ValueError, KeyError, TypeError, zlib.error):
        pass
    return None


def prepare(source):
    if read(source) is None:
        data = extract(source)
        atomic(
            location(source),
            gzip.compress(json.dumps(data, separators=(",", ":")).encode(), compresslevel=1, mtime=0),
        )


def populate(entries):
    if len(entries) < 8:
        for source in entries:
            prepare(source)
        return
    with ProcessPoolExecutor(max_workers=min(os.cpu_count() or 1, 6)) as pool:
        for _ in pool.map(prepare, entries, chunksize=4):
            pass
