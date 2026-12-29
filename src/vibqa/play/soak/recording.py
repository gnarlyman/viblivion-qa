"""Reporting inputs in journal order. Flight telemetry cannot verify an intent's effect."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from vibqa.play import journal

from .chapters import SEAL, STREAMS, read_chapter


def _chapters(folder: Path):
    if (folder / SEAL).is_file():
        yield folder
    elif (folder / "chapters").is_dir():
        dirs = (p for p in (folder / "chapters").iterdir() if p.name.isdecimal())
        for chapter in sorted(dirs, key=lambda p: int(p.name)):
            if (chapter / SEAL).is_file():
                yield chapter


def has_turns(folder: Path) -> bool:
    return journal.kept(folder / "turns.jsonl") or next(_chapters(folder), None) is not None


def has_flight(folder: Path) -> bool:
    return any(
        journal.kept(folder / "flight_log" / name) for name in ("decisions.jsonl", "telemetry_10hz.jsonl")
    )


def available(folder: Path) -> bool:
    return has_turns(folder) or has_flight(folder)


def legacy(path: Path) -> Iterator[dict]:
    """Some archived sessions contain a final valid object without a newline."""
    if journal.kept(path):
        with journal.open_lines(path) as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row


def rows(folder: Path, stream: str = "turns", *, at: int | None = None) -> Iterator[dict]:
    if stream not in STREAMS:
        raise ValueError("unknown journal stream")
    if folder.parent.name == "chapters" and not (folder / SEAL).is_file():
        raise ValueError(f"Unsealed chapter {folder.name}")
    if not (folder / SEAL).is_file():
        for row in legacy(folder / f"{stream}.jsonl"):
            if at is None or row.get("turn") == at:
                yield row
    for chapter in _chapters(folder):
        yield from read_chapter(chapter, stream, at=at)


def flight_decisions(folder: Path):
    yield from legacy(folder / "flight_log/decisions.jsonl")


def _samples(folder: Path):
    for sample in legacy(folder / "flight_log/telemetry_10hz.jsonl"):
        if sample.get("target_ref"):
            sample["target"] = {"ref": sample["target_ref"]}
        yield sample


def _time(row):
    try:
        return datetime.fromisoformat(row["at"]).timestamp()
    except (KeyError, TypeError, ValueError, OSError, OverflowError):
        return None


def flight_turns(folder: Path) -> Iterator[dict]:
    """Match decisions to surrounding samples once. Preserve the recorder's one-based IDs."""
    samples = _samples(folder)
    before, after = {}, next(samples, None)
    pending = previous = None
    for row in flight_decisions(folder):
        if row.get("role") != "decision":
            continue
        if not isinstance(row.get("turn"), int) or not isinstance(row.get("intent"), dict):
            raise ValueError("Malformed flight decision")
        frame = row.get("world_frame")
        while (
            after
            and isinstance(frame, int)
            and (not isinstance(after.get("world_frame"), int) or after["world_frame"] <= frame)
        ):
            before, after = after, next(samples, None)
        start = _time(row)
        if pending:
            if start is not None and previous is not None:
                pending["wall"] = {"run_s": max(0, start - previous)}
            yield pending
        action = dict(row["intent"])
        action.setdefault("type", action.get("intent", "unknown"))
        pending = dict(
            turn=row["turn"],
            actor="model",
            before=before if isinstance(frame, int) else {},
            after=(after or {}) if isinstance(frame, int) else {},
            action=action,
            result={"stop_reason": "unverified_flight_sample"},
            sampled=True,
        )
        previous = start
    if pending:
        last = after or before
        for sample in samples:
            last = sample
        end = _time(last)
        if end is not None and previous is not None:
            pending["wall"] = {"run_s": max(0, end - previous)}
        yield pending


def turns(folder: Path, *, observations=False) -> Iterator[dict]:
    if has_turns(folder):
        yield from rows(folder)
    elif observations:
        # Read all samples, including changes between decisions and the terminal sample.
        for n, sample in enumerate(_samples(folder)):
            yield {"turn": n, "actor": "telemetry", "after": sample}
    else:
        yield from flight_turns(folder)
