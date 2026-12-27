"""Replay AI-360 on recorded duel decisions, using only their current and earlier observations."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from vibqa.config import load_config
from vibqa.play import journal, navgrid, retention, singleout, world
from vibqa.play.esm_names import load_index
from vibqa.play.session import sessions_root


def _trace(folder: Path) -> tuple[list[dict], dict]:
    duels = []
    ticks = {}
    current = {}
    with (folder / "duel_trace.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            tick = json.loads(line)
            if "end" in tick:
                current.update(result=tick["end"], requested=tick["ref"])
                duels.append(current)
                current = {}
                continue
            seq = tick["seq"]
            if seq in ticks:
                raise ValueError(f"{folder.name} duplicate seq {seq}")
            current.setdefault("lead", tick["opp"])
            n = current.get("ticks", 0)
            ticks[seq] = (current, n, tick)
            current["ticks"] = n + 1
    if current:
        current["result"] = "incomplete"
        duels.append(current)
    return duels, ticks


def _sample(s, row, tick, duel, n, watch, *, folder: Path):
    obs = row["before"]
    events = []
    if n == 0:
        events.append("start")
    if tick["k"] in ("kite", "kite_door") and tick["k"] not in duel:
        events.append(tick["k"])
    if row["seq"] in watch:
        events.append(f"seq_{row['seq']}")
    reaches = {tick["opp"]: (tick.get("reach") or [0, 175])[1]}
    foes = singleout.roster(s, obs, reaches)
    active = [r for r, a in sorted(foes.items(), key=lambda item: item[1]["gap"])
              if r != duel["lead"] and a["state"] in ("pursuing", "engaged")]
    if active and "partner" not in duel:
        events.append("partner")
    # A distant actor on another floor can start moving before the actual second
    # attacker. Preserve each onset so later analyses can match the relevant ref.
    first = duel.setdefault("pursuits", {})
    new = [r for r in active if r not in first]
    if events or new:
        decision = singleout.assess(s, obs, duel["lead"], foes)
        for a in decision["foes"].values():
            a["gap"] = round(a["gap"])
        event = dict(
            seq=row["seq"], turn=row["turn"], tick=n, frame=retention.resolve_frame(folder, row.get("frame")),
            actual=tick["k"], opponent=tick["opp"], partner=active[0] if active else None, **decision,
        )
        for name in events:
            duel[name] = event
        for ref in new:
            first[ref] = {**event, "partner": ref}


def _ordered(handle):
    """Menu wrappers may append an earlier step after the following skill steps."""
    expected = 0
    deferred = {}
    for line in handle:
        row = json.loads(line)
        seq = row.get("seq")
        if seq is None:
            continue
        if seq < expected or seq in deferred:
            raise ValueError(f"duplicate recorded step {seq}")
        deferred[seq] = row
        while expected in deferred:
            yield deferred.pop(expected)
            expected += 1
        if len(deferred) > 256:
            raise ValueError(f"missing recorded step {expected}")
    if deferred:
        raise ValueError(f"missing recorded step {expected}")


def replay(folder: Path, assets: dict, watch: set[int]) -> dict:
    duels, pending = _trace(folder)
    s = SimpleNamespace(**assets, turns=[], attempt=None)
    last_seq = -1
    with journal.open_lines(folder / "turns.jsonl") as handle:
        for row in _ordered(handle):
            last_seq = seq = row["seq"]
            if s.attempt != row.get("attempt", 0):
                s.attempt = row.get("attempt", 0)
                s.turns.clear()
            if seq in pending:
                duel, n, tick = pending.pop(seq)
                _sample(s, row, tick, duel, n, watch, folder=folder)
            if not pending:
                break
            # Retain a bounded history of walk segments, activation targets and actor samples.
            # No decision may use this step's after-observation until the step has executed.
            b, a = row.get("before") or {}, row.get("after") or {}
            compact = {k: b.get(k) for k in ("pos", "cell_id", "target", "world_frame", "fade_lock")}
            compact["nearby"] = [e for e in b.get("nearby") or () if e.get("ft") in (35, 36)]
            after = {k: a.get(k) for k in ("pos", "cell_id", "stop_reason")}
            s.turns.append(dict(attempt=s.attempt, actor=row.get("actor"), action=row.get("action"),
                                before=compact, after=after))
            if len(s.turns) > 2500:
                del s.turns[:500]
    # Stopped games can have a final decision logged just before the game step was cancelled.
    # Do not synthesize its observation or lose the preceding decisions.
    if list(pending) == [last_seq + 1] and duels[-1]["result"] == "incomplete":
        duels[-1]["missing_final_seq"] = last_seq + 1
    elif pending:
        raise ValueError(f"{folder.name} missing {len(pending)} recorded decisions")
    return {"duels": duels, "starts": Counter(d["start"]["state"] for d in duels if "start" in d),
            "partners": Counter(d["partner"]["state"] for d in duels if "partner" in d),
            "zero_ticks": sum("start" not in d for d in duels)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--watch", action="append", default=[], help="Extra snapshot, e.g. sig_c47:9028")
    args = parser.parse_args()
    watch = {}
    for item in args.watch:
        sid, seq = item.split(":")
        watch.setdefault(sid, set()).add(int(seq))
    cfg = load_config()
    esm, cache = cfg.game_dir / "Data/Oblivion.esm", sessions_root(cfg) / "_cache"
    idx = load_index(esm, cache)
    assets = dict(nav=navgrid.load(esm, cache), world=world.load(esm, cache),
                  names_index=idx, name_of=idx.name_of)
    sessions = {}
    for folder in args.folders:
        if folder.name in sessions:
            raise ValueError(f"duplicate session {folder.name}")
        info = replay(folder, assets, watch.get(folder.name, set()))
        sessions[folder.name] = info
        print(folder.name, len(info["duels"]), dict(info["starts"]), dict(info["partners"]), flush=True)
    args.out.write_text(json.dumps(sessions, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
