"""Audit first hostile Caitiff encounters from recorded steps, without launching the game.

Run from the QA repo with .venv Python. Input is the AI sessions directory.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

CASTER = "00092D9A"
SUMMONS = {"000C8924", "000C8BC9", "000C8BCD", "000C8BCE", "0018BA22", "000C8BCB", "0018BA25"}
NEEDLES = tuple(b.encode() for b in SUMMONS | {CASTER})
FPS = 60


def encounters(path: Path):
    """Use physical after-observations. Model summaries can repeat the same step."""
    seen = set()
    spawns = {}
    history = defaultdict(list)
    stops = defaultdict(list)
    with (path / "turns.jsonl").open("rb") as turns:
        for line in turns:
            if b"hostile_near" not in line and not any(key in line for key in NEEDLES):
                continue
            t = json.loads(line)
            seq = t.get("seq")
            if seq is None:
                result = t.get("result") or {}
                go = result.get("go_to") or {}
                if go.get("outcome") == "hostile_near" and go.get("hostile"):
                    stops[go["hostile"]].append(t["turn"])
                continue
            obs = t.get("after") or {}
            if obs.get("world_frame") is None or not obs.get("pos"):
                continue
            live = [e for e in obs.get("nearby") or [] if e.get("pos") and e.get("dead") == 0]
            casters = [e for e in live if str(e.get("base"))[-8:] == CASTER and e.get("hostile") == 1]
            for e in casters:
                history[e["ref"][-8:]].append(
                    dict(
                        seq=seq,
                        turn=t["turn"],
                        wf=obs["world_frame"],
                        mp=e.get("mp"),
                        act=e.get("act"),
                        hp=e.get("hp"),
                        maxhp=e.get("hp_base"),
                        los=e.get("los"),
                        distance=math.dist(e["pos"], obs["pos"]),
                        dz=e["pos"][2] - obs["pos"][2],
                    )
                )
            for e in live:
                if str(e.get("base"))[-8:] not in SUMMONS or e["ref"] in seen:
                    continue
                seen.add(e["ref"])
                # No owner field. Require a unique nearby candidate on first appearance.
                near = [c for c in casters if math.dist(c["pos"], e["pos"]) <= 400]
                if len(near) == 1:
                    spawns.setdefault(near[0]["ref"][-8:], (seq, e["ref"][-8:], e["base"][-8:]))
    for ref, rows in history.items():
        if ref not in spawns:
            raise ValueError((path.name, ref, "unmatched first summon"))
        seq, summon, base = spawns[ref]
        first = rows[0]
        spawn = next(r for r in rows if r["seq"] == seq)
        before = [r for r in rows if r["wf"] < spawn["wf"]]
        releases = [
            b
            for a, b in pairwise(rows)
            if 0 <= spawn["wf"] - b["wf"] <= FPS
            and 0 < b["wf"] - a["wf"] <= FPS
            and a["mp"] is not None
            and b["mp"] is not None
            and a["mp"] - b["mp"] > 30
            and (a["act"] == 2 or b["act"] in (2, 3))
        ]
        release = releases[-1] if releases else None
        yield dict(
            session=path.name,
            caster=ref,
            alert=first["seq"],
            distance=first["distance"],
            first_summon=summon,
            base=base,
            spawn=seq,
            spawn_s=(spawn["wf"] - first["wf"]) / FPS,
            release_s=(release["wf"] - first["wf"]) / FPS if release else None,
            release_distance=release["distance"] if release else None,
            min_distance=min(r["distance"] for r in before),
            damaged=any(r["hp"] < r["maxhp"] - 0.5 for r in before),
            stopped=any(first["turn"] < turn < spawn["turn"] for turn in stops[ref]),
            unseen_same_level=first["los"] == 0
            and abs(first["dz"]) < 150
            and 700 < first["distance"] <= 1500,
        )


def main(root: Path):
    results = [r for n in range(58, 80) for r in encounters(root / f"sig_c{n}")]
    for r in results:
        print(json.dumps(r))
    print("sessions", len({r["session"] for r in results}), "encounters", len(results))
    print("summons", Counter(r["base"] for r in results))
    for field in ("distance", "spawn_s", "release_s", "release_distance", "min_distance"):
        values = [r[field] for r in results if r[field] is not None]
        print(field, len(values), min(values), statistics.median(values), max(values))
    for field in ("stopped", "unseen_same_level", "damaged"):
        print(field, sum(r[field] for r in results))
    for distance in (180, 300, 400):
        print("within", distance, sum(r["min_distance"] <= distance for r in results))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "E:/ViblivionQA/ai_sessions"))
