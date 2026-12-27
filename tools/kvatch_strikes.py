"""Export per-enemy Reach ledgers from completed Kvatch duel traces and raw turns."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from vibqa.play import journal
from vibqa.play import protocol as P

STRIKES = {"power", "bash", "punish", "lunge", "zap"}
SEQ = re.compile(rb'"seq"\s*:\s*(null|\d+)')


def booked(folder: Path) -> tuple[dict, Counter]:
    """Match the end record to each strike's target, which can change during a duel.

    The controller books the previous strike when the next opens, or when its
    accounting window expires. The final open strike can be absent at duel end.
    """
    counts = Counter()
    by_seq = {}
    actions = []
    solo = True
    ticks = 0
    with (folder / "duel_trace.jsonl").open(encoding="utf-8") as trace:
        for line in trace:
            tick = json.loads(line)
            if "end" not in tick:
                ticks += 1
                if tick["n_other"] != len(tick["others"]):
                    raise ValueError(f"{folder.name} seq {tick['seq']}: incomplete proximity data")
                if any(other[1] < 300 for other in tick["others"]):
                    solo = False
                if tick["k"] in STRIKES:
                    actions.append(tick)
                continue
            strikes = tick["strikes"]
            if len(actions) - len(strikes) not in (0, 1):
                raise ValueError(f"{folder.name}: misaligned {len(actions)} actions, {len(strikes)} strikes")
            counts["duels"] += 1
            counts["observed_duels"] += bool(ticks)
            counts["one_v_one_duels"] += bool(ticks and solo)
            counts["unbooked_final"] += len(actions) - len(strikes)
            for action, strike in zip(actions[:len(strikes)], strikes, strict=True):
                seq = action["seq"]
                kind = strike[0].split("_")[0]
                if {"tap": "punish", "spell": "zap"}.get(kind, kind) != action["k"] or seq in by_seq:
                    raise ValueError(f"{folder.name} seq {seq}: ambiguous strike")
                by_seq[seq] = action["opp"], strike, solo
                counts["strikes"] += 1
                counts["one_v_one_strikes"] += solo
                counts["retargeted"] += action["opp"] != tick["ref"]
            actions = []
            solo = True
            ticks = 0
    if ticks:
        raise ValueError(f"{folder.name}: unfinished duel")
    return by_seq, counts


def export(folders: list[Path]) -> dict:
    ledgers = {"all": {}, "one_v_one": {}}
    totals = Counter()
    sessions = {}
    for folder in folders:
        if folder.name in sessions:
            raise ValueError(f"duplicate session {folder.name}")
        pending, counts = booked(folder)
        with journal.open_lines(folder / "turns.jsonl") as turns:
            for line in turns:
                # Skip large unrelated observations. Verify the top-level sequence after parsing.
                match = SEQ.search(line, 0, 160)
                if match and (match[1] == b"null" or int(match[1]) not in pending):
                    continue
                turn = json.loads(line)
                seq = turn["seq"]
                if seq not in pending:
                    continue
                ref, (cls, dealt, lost), solo = pending.pop(seq)
                actors = [a for a in turn["before"]["nearby"]
                          if P.fmt_id(P.parse_hex_id(a.get("ref"))) == ref]
                if len(actors) != 1 or not actors[0].get("base"):
                    raise ValueError(f"{folder.name} seq {seq}: missing or ambiguous target {ref}")
                # Same raw key used by duel.Reach. Keep misses and zero-cost strikes.
                base = actors[0]["base"]
                for group in (("all", "one_v_one") if solo else ("all",)):
                    row = ledgers[group].setdefault(base, {}).setdefault(cls, [0, 0.0, 0.0])
                    row[0] += 1
                    row[1] = round(row[1] + dealt, 1)
                    row[2] = round(row[2] + lost, 1)
                if not pending:
                    break
        if pending:
            raise ValueError(f"{folder.name}: missing strike turns {sorted(pending)}")
        sessions[folder.name] = dict(counts)
        totals.update(counts)
    return {**ledgers, "meta": {
        "sessions": sessions, "totals": dict(totals), "fields": ["n", "dealt", "lost"],
        "one_v_one": "No trace tick in the entire duel has any other foe closer than 300 units.",
        "attribution": "Strike tick opp matched to turns.jsonl before.nearby by seq and ref.",
    }}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = export(args.folders)
    args.out.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(len(data["all"]), "bases,", data["meta"]["totals"])


if __name__ == "__main__":
    main()
