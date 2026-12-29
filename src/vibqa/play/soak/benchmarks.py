"""Offline switchover checks. Extract once, then score candidates without a game or model service."""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from vibqa.play.protocol import SHIM_FPS
from vibqa.play.state import WorldSnapshot
from vibqa.play.store import SESSION_ID_RE

from . import recording

_ROLE = re.compile(r"worn|best\([^)]+\)|ghosts|practice|spare_part|consumable\(\d+\)|quest|sell|drop")


@dataclass(frozen=True)
class Assignment:
    form_id: str
    stack_index: int
    role: str


def saved_inventories(root: Path, nodes: Iterable[Path]) -> Iterator[WorldSnapshot]:
    """Resolve node directories against the exact save turn, scanning each session only once.

    Missing observations stay in the denominator. A save's per-form totals cannot recover stacks.
    """
    wanted = defaultdict(list)
    for folder in nodes:
        node = json.loads((folder / "node.json").read_bytes())
        if "possessions" in node:
            yield WorldSnapshot.from_obs(node)
        else:
            sid = node["session_id"]
            if not SESSION_ID_RE.fullmatch(sid) or sid.startswith("."):
                raise ValueError("invalid session id")
            wanted[sid].append(node["turn"])
    for sid, numbers in wanted.items():
        remaining = set(numbers)
        snapshots = {}
        for row in recording.rows(root / sid):
            if row.get("turn") in remaining:
                snapshots[row["turn"]] = WorldSnapshot.from_obs(row.get("after") or {})
                remaining.remove(row["turn"])
                if not remaining:
                    break
        for number in numbers:
            yield snapshots.get(number) or WorldSnapshot.from_obs({})


def inventory_gate(
    observations: Iterable[WorldSnapshot | dict],
    view: Callable[[WorldSnapshot], Iterable[Assignment]],
) -> dict:
    """Pass InventoryModel.view or a small adapter. Count violations independently per observation."""
    cases = stacks = incomplete = missing = extra = duplicate = conflicts = invalid = 0
    for obs in observations:
        state = obs if isinstance(obs, WorldSnapshot) else WorldSnapshot.from_obs(obs)
        cases += 1
        incomplete += int(state.stacks is None or not state.stacks_complete)
        if state.stacks is None:
            continue
        expected = {(s.form, s.index) for s in state.stacks}
        stacks += len(expected)
        roles = defaultdict(list)
        for item in view(state):
            if (
                type(item.stack_index) is not int
                or not isinstance(item.role, str)
                or not _ROLE.fullmatch(item.role)
            ):
                invalid += 1
                continue
            roles[item.form_id, item.stack_index].append(item.role)
        missing += len(expected - roles.keys())
        extra += len(roles.keys() - expected)
        duplicate += sum(len(r) > 1 for r in roles.values())
        conflicts += sum("sell" in r and "drop" in r for r in roles.values())
    return dict(
        passed=stacks > 0 and not any((incomplete, missing, extra, duplicate, conflicts, invalid)),
        observations=cases,
        stacks=stacks,
        incomplete=incomplete,
        missing=missing,
        extra=extra,
        duplicates=duplicate,
        sell_drop_conflicts=conflicts,
        invalid=invalid,
    )


@dataclass(frozen=True)
class Attack:
    before: dict
    ref: str
    killed: bool
    seconds: float | None


@dataclass(frozen=True)
class Prediction:
    ttk_s: float
    p_win: float


def _finite(n):
    return type(n) in (int, float) and math.isfinite(n)


def extract_attacks(records: Iterable[dict]) -> Iterator[Attack]:
    """Accept recorded turn rows and replay-gate cases. Wall time includes planner waits."""
    for row in records:
        inputs = row.get("inputs", row)
        action = inputs.get("action") or {}
        if action.get("type") != "attack" or row.get("sampled"):
            continue
        result = row.get("observed", row).get("result") or {}
        detail = result.get("go_to") or result
        outcome = detail.get("outcome") or result.get("stop_reason")
        if not outcome or not action.get("ref") or not inputs.get("before"):
            raise ValueError("attack missing pre-state, target or recorded outcome")
        frames = detail.get("frames")
        if frames is None:
            start = inputs["before"].get("world_frame")
            end = (inputs.get("after") or {}).get("world_frame")
            if _finite(start) and _finite(end):
                frames = end - start
        killed = outcome == "killed"
        seconds = frames / SHIM_FPS if killed and _finite(frames) and frames > 0 else None
        yield Attack(inputs["before"], action["ref"], killed, seconds)


def combat_gate(attacks: Iterable[Attack], predict: Callable[[dict, str], Prediction]) -> dict:
    """Give the candidate only pre-action evidence. Only timed kills can score a TTK hit.

    All attacks count toward the threshold. Compare observed win fractions across populated
    low (<.2), middle and high (>.8) buckets. One populated bucket provides no ordering evidence.
    """
    totals = [0, 0, 0]
    wins = [0, 0, 0]
    cases = timed = hits = invalid = kills = 0
    for attack in attacks:
        cases += 1
        kills += int(attack.killed)
        measurable = attack.killed and _finite(attack.seconds) and attack.seconds > 0
        timed += int(measurable)
        forecast = predict(attack.before, attack.ref)
        p, ttk = forecast.p_win, forecast.ttk_s
        if not _finite(p) or not 0 <= p <= 1 or not _finite(ttk) or ttk <= 0:
            invalid += 1
            continue
        bucket = 0 if p < 0.2 else 2 if p > 0.8 else 1
        totals[bucket] += 1
        wins[bucket] += int(attack.killed)
        if measurable and attack.seconds / 1.5 <= ttk <= attack.seconds * 1.5:
            hits += 1
    rates = [w / n if n else None for w, n in zip(wins, totals, strict=True)]
    observed = [r for r in rates if r is not None]
    monotonic = len(observed) >= 2 and observed == sorted(observed)
    return dict(
        passed=not invalid and kills > 0 and hits * 2 >= cases and monotonic,
        attacks=cases,
        kills=kills,
        timed=timed,
        within_factor=hits,
        ttk_fraction=hits / cases if cases else None,
        bucket_counts=totals,
        win_rates=rates,
        monotonic=monotonic,
        invalid=invalid,
    )
