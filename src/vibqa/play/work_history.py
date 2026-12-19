"""Offline examples of elapsed work between verified journal changes. No progress transfers."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from vibqa.play import advancement, checkpoints, journal, quest_log, store
from vibqa.probe_saves import inventory_count

REFERENCE = Path(__file__).with_name("walkthroughs") / "work_history.json"


@dataclass
class Point:
    node: str
    digest: str
    decisions: int
    journal: quest_log.SavedJournal
    completed: set[str]
    stats: dict
    gold: int


def _latest(journal):
    entries = {}
    for form, stage, item in journal.entries:
        entries.setdefault(form, (stage, item))
    return entries


def intervals(points: list[Point], catalog: dict[int, quest_log.Quest]) -> list[dict]:
    """Group consecutive changes to a single quest. A different or ambiguous update ends a span."""
    titles = Counter(q.title.casefold() for q in catalog.values())
    spans = []
    last = None
    for start, end in zip(points, points[1:], strict=False):
        old, new = _latest(start.journal), _latest(end.journal)
        changed = [f for f in old.keys() | new.keys() if old.get(f) != new.get(f)]
        if not changed:
            continue
        form = changed[0]
        if (
            len(changed) != 1 or form not in new or form not in catalog
            or titles[catalog[form].title.casefold()] != 1
            or not quest_log._entry_text(catalog[form], *new[form])
            or (form in old and not quest_log._entry_text(catalog[form], *old[form]))
        ):
            last = None
            continue
        if last == form:
            spans[-1][2] = end
        else:
            spans.append([form, start, end])
        last = None if catalog[form].title in end.completed else form

    result = []
    following = {a.node: b for a, b in zip(points, points[1:], strict=False)}
    for form, start, end in spans:
        title = catalog[form].title
        a, b = start.stats, end.stats
        if (
            start.decisions >= end.decisions or not a.get("level") or a["level"] != b.get("level")
            or not a.get("class_id") or a["class_id"] != b.get("class_id")
            or title in start.completed
            or set(a.get("skills", {})) != set(advancement.SKILL_NAMES)
            or set(b.get("skills", {})) != set(advancement.SKILL_NAMES)
            or not all(type(x) is type(y) is int and 0 <= x <= y <= 100
                       for s, x in a["skills"].items() for y in (b["skills"][s],))
        ):
            continue
        # An inventory exchange may save before the queued completion banner
        # arrives. Preserve the original measurement and cite the next receipt.
        extra = following.get(end.node)
        confirmed = {}
        if (
            extra and extra.completed - end.completed == {title}
            and extra.journal.entries == end.journal.entries and extra.gold == end.gold
            and all(extra.stats.get(key) == b[key] for key in ("class_id", "level", "skills"))
        ):
            confirmed = {"confirmation_node": extra.node, "confirmation_sha256": extra.digest}
        result.append({
            "title": title, "level": a["level"], "class_id": a["class_id"],
            "start_node": start.node, "end_node": end.node,
            "start_sha256": start.digest, "end_sha256": end.digest,
            "already_in_log": form in _latest(start.journal),
            "completion_seen": title in end.completed or bool(confirmed), **confirmed,
            "decisions": end.decisions - start.decisions, "net_gold": end.gold - start.gold,
            "ranks": {k: b["skills"][k] - v for k, v in a["skills"].items() if b["skills"][k] > v},
        })
    return result


def _point(node, save, decisions, completed):
    journal = quest_log.snapshot(save, expected_sha256=node["save_sha256"])
    if journal is None:
        raise ValueError("unreadable journal")
    return Point(
        node["node_id"], node["save_sha256"], decisions, journal, set(completed),
        advancement.snapshot(save), inventory_count(save, "0000000F"),
    )


def mine(root: Path, sid: str, catalog: dict) -> list[dict]:
    from vibqa.play import continuation_audit, discovery

    if not store.SESSION_ID_RE.fullmatch(sid) or sid in (".", ".."):
        raise ValueError("invalid source")
    folder = root / sid
    manifest = checkpoints._read_json(folder / "manifest.json")
    goal, result, turns, origin = continuation_audit.load_attempt(folder, manifest)
    receipts = discovery._receipts(result, manifest, turns)
    continuation_audit.verify_verdict(root, manifest, goal, result, turns, receipts)
    parent = checkpoints.load(root, manifest["from_node"], verify=True)
    points = [_point(parent, Path(parent["save"]), 0, [])]
    cursor = decisions = 0
    completed = []
    for receipt in receipts:
        index = receipt["turn"]
        if not discovery._quicksave(turns[index]):
            raise ValueError("unverified save input")
        while index + 1 < len(turns) and discovery._neutral_wait(turns[index + 1]):
            index += 1
        save = discovery._verify_save(root, receipt, turns[index]["after"])
        for turn in turns[cursor:index + 1]:
            decisions += turn["actor"] == "model"
            if turn.get("seq") is not None:
                checkpoints.remember_completions(completed, turn["after"])
        points.append(_point(receipt, save, decisions, completed))
        cursor = index + 1
    return [
        {**row, "origin": origin, "git_sha": manifest["build"]["git_sha"]}
        for row in intervals(points, catalog)
    ]


def capture_review(root: Path, sid: str, catalog: dict) -> dict:
    """Archive audited candidates for human review; never update the reference.

    Call after result.json is published and the game has stopped. Audit failures are
    recorded with no examples. Missing results and output write errors propagate as
    OSError; existing reviews are never replaced.
    """
    if not store.SESSION_ID_RE.fullmatch(sid) or sid in (".", ".."):
        raise ValueError("invalid source")
    folder = root / sid
    if folder.resolve().parent != root.resolve():
        raise ValueError("source escapes session root")
    # Do not permanently reject a session whose game has not finished yet.
    (folder / "result.json").stat()
    report = {"session_id": sid, "audited": False, "examples": [], "diagnostics": []}
    try:
        rows = mine(root, sid, catalog)
    except (ImportError, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        report["diagnostics"].append({"type": type(exc).__name__, "message": str(exc)})
    else:
        report.update(audited=True, examples=rows)
    journal.write_once(folder / "work_review.json", report)
    return report


@cache
def reference() -> tuple[list[dict], dict]:
    if not REFERENCE.is_file():
        return [], {}
    raw = REFERENCE.read_bytes()
    return json.loads(raw)["examples"], {"file": REFERENCE.name, "sha256": hashlib.sha256(raw).hexdigest()}


def _examples() -> list[dict]:
    return reference()[0]


def examples(session, title: str) -> list[dict]:
    saved = getattr(session, "saved_stats", None) or {}
    sha = (getattr(session, "build", None) or {}).get("git_sha")
    if not sha or not saved.get("level") or not saved.get("class_id"):
        return []
    matches = [
        e for e in _examples() if e["title"] == title and e["git_sha"] == sha
        and e["class_id"] == saved["class_id"] and e["level"] == saved["level"]
    ]
    # Stable selection makes curated file ordering immaterial. Prefer one of each
    # outcome when possible; already_in_log remains visible for late-start spans.
    matches.sort(key=lambda e: json.dumps(e, sort_keys=True))
    completed = [e for e in matches if e["completion_seen"]]
    unfinished = [e for e in matches if not e["completion_seen"]]
    selected = [completed[0], unfinished[0]] if completed and unfinished else matches[:2]
    return [
        {k: e[k] for k in ("already_in_log", "completion_seen", "decisions", "net_gold", "ranks")}
        for e in selected
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--master", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("sessions", nargs="+")
    args = parser.parse_args()
    catalog = quest_log.catalog(args.master)
    if not catalog:
        parser.error("no quest records")
    rows = []
    for sid in dict.fromkeys(args.sessions):
        mined = mine(args.root, sid, catalog)
        print(sid, len(mined), flush=True)
        rows.extend(mined)
    data = {"master_sha256": hashlib.sha256(args.master.read_bytes()).hexdigest(), "examples": rows}
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    main()
