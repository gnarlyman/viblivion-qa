"""Recorded Kvatch mage fights. Compare kites triggered by a summon alone with fights without a kite.

The input is the raw group 16–23 log archive. Run from the QA repo with .venv Python.
"""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter
from pathlib import Path

from vibqa.config import load_config
from vibqa.play.esm_names import load_index
from vibqa.play.navguide import SUMMON_S
from vibqa.play.session import sessions_root

MAGE = "00092D9A"
NAMES = ("scamp", "clannfear", "dremora", "sigil keeper", "daedroth", "atronach", "spider daedra")


def other_actors(obs, actor, names, known):
    # Match g23's _kite_others including recognized idle Daedra. Never infer awareness from act alone.
    for e in obs.get("nearby") or []:
        if e.get("ft") not in (35, 36) or e.get("dead") or not e.get("pos"):
            continue
        ref = e["ref"][-8:]
        if ref in ("00000014", actor) or math.dist(e["pos"], obs["pos"]) >= 2500:
            continue
        base = e["base"][-8:]
        if not e.get("hostile") and base not in known:
            name = (names.name_of(ref, base) or "").casefold()
            if not any(k in name for k in NAMES):
                continue
        yield base


def trace_groups(path: Path):
    ticks = []
    with (path / "duel_trace.jsonl").open("rb") as f:
        for line in f:
            if not line.endswith(b"\n"):
                continue
            row = json.loads(line)
            if "seq" in row:
                ticks.append(row)
            elif "end" in row:
                if ticks:
                    yield ticks, row
                ticks = []


def events(path, names):
    groups = list(trace_groups(path))
    wanted = {r["seq"]: end["ref"] for ticks, end in groups for r in ticks}
    obs = {}
    crossed = set()
    known = set()
    with (path / "turns.jsonl").open("rb") as f:
        for line in f:
            if not line.endswith(b"\n"):
                continue
            if b"92D9A" not in line and b"escape_door" not in line and b"duel_" not in line[:320]:
                continue
            t = json.loads(line)
            seq = t.get("seq")
            b, a = t.get("before") or {}, t.get("after") or {}
            if seq is None:
                continue
            if (t.get("action") or {}).get("kind") == "escape_door" and b.get("cell_id") != a.get("cell_id"):
                crossed.add(seq)
            if seq not in wanted or not b.get("pos"):
                continue
            ref = wanted[seq]
            actors = b.get("nearby") or []
            known.update(
                e["base"][-8:]
                for e in actors
                if e.get("hostile")
                and not e.get("dead")
                and e.get("base")
                and e.get("pos")
                and math.dist(b["pos"], e["pos"]) < 2500
            )
            mage = next(
                (
                    e
                    for e in actors
                    if e.get("ref", "").endswith(ref)
                    and e.get("base", "").endswith(MAGE)
                    and e.get("hostile")
                    and not e.get("dead")
                ),
                None,
            )
            if not mage:
                continue
            nxt = next((e for e in a.get("nearby") or [] if e.get("ref", "").endswith(ref)), None)
            adds = list(other_actors(b, ref, names, known))
            obs[seq] = dict(
                start=b["world_frame"],
                end=a["world_frame"],
                hp=mage["hp"],
                d=round(math.dist(mage["pos"], b["pos"])),
                dz=round(mage["pos"][2] - b["pos"][2]),
                los=mage.get("los"),
                cell=b["cell_id"][-5:],
                after=round(math.dist(nxt["pos"], a["pos"])) if nxt and nxt.get("pos") else None,
                damage=max(0, mage["hp"] - nxt["hp"]) if nxt and nxt.get("hp") is not None else 0,
                loss=max(0, b["hp"] - a["hp"]),
                others=adds,
                permanent=any(base not in SUMMON_S for base in adds),
            )
    for ticks, end in groups:
        rows = [(r, obs[r["seq"]]) for r in ticks if r["seq"] in obs]
        eligible = [(r, o) for r, o in rows if r["opp"] == end["ref"] and o["others"] and not o["permanent"]]
        if not eligible:
            continue
        # Before c70 kr was absent. Use the first executed kite step as a proxy in those groups.
        plan = next(((r, o) for r, o in rows if r.get("kr") or r["k"] in ("kite", "kite_door")), None)
        if plan and plan not in eligible:
            continue
        first, state = plan or eligible[0]
        moves = [o for r, o in rows if r["k"] == "kite"]
        lo, hi = ticks[0]["seq"], ticks[-1]["seq"]
        yield dict(
            session=path.name,
            caster=end["ref"],
            seq=first["seq"],
            cell=state["cell"],
            plan=bool(plan),
            caster_hp=state["hp"],
            d=state["d"],
            dz=state["dz"],
            los=state["los"],
            others=state["others"],
            permanent_elsewhere=any(o["permanent"] for _, o in rows),
            kite_ticks=len(moves),
            kite_loss=round(sum(o["loss"] for o in moves), 3),
            kite_dealt=round(sum(o["damage"] for o in moves), 3),
            last_distance=moves[-1]["after"] if moves else None,
            crossed=any(lo <= s <= hi + 3 for s in crossed),
            outcome=end["end"],
            loss=round(sum(o["loss"] for _, o in rows), 3),
            seconds=(rows[-1][1]["end"] - rows[0][1]["start"]) / 60,
            missing_ticks=len(ticks) - len(rows),
        )


def main():
    cfg = load_config()
    root = sessions_root(cfg)
    names = load_index(cfg.game_dir / "Data/Oblivion.esm", root / "_cache")
    records = [row for n in range(58, 83) for row in events(root / f"sig_c{n}", names)]
    for row in records:
        print(json.dumps(row))
    for plan in (True, False):
        subset = [r for r in records if r["plan"] == plan and not r["permanent_elsewhere"]]
        kills = [r for r in subset if r["outcome"] == "killed"]
        print("kite", plan, "outcomes", Counter(r["outcome"] for r in subset))
        if kills:
            print(
                "mean gross loss and elapsed seconds on kills",
                statistics.mean(x["loss"] for x in kills),
                statistics.mean(x["seconds"] for x in kills),
            )
    for close in (True, False):
        rows = [r for r in records if r["plan"] and (r["d"] <= 400) == close]
        print(
            "within 400",
            close,
            "starts",
            len(rows),
            "steps",
            sum(r["kite_ticks"] for r in rows),
            "kite loss",
            sum(r["kite_loss"] for r in rows),
            "dealt",
            sum(r["kite_dealt"] for r in rows),
        )


if __name__ == "__main__":
    main()
