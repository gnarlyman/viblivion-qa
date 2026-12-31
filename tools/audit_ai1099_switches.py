"""Reproduce the historical AI-1099 departure review. No simulator or model needed."""

import argparse
import hashlib
import json
from collections import Counter, deque
from itertools import islice
from pathlib import Path

# Six consecutive sessions per career, capped at the original scan even if still growing.
_PREFIXES = {
    "batch1_good": (200, [119, 20, 46, 27, 18, 5]),
    "batch1_knight": (195, [98, 44, 161, 24, 18, 43]),
    "batch1_neutral": (198, [1, 0, 2, 83, 10, 46]),
    "vanilla_new_evil": (40, [4, 40, 7, 19, 59, 54]),
    "vanilla_new_good": (36, [2, 16, 5, 25, 1, 4]),
    "vanilla_new_knight": (26, [98, 6, 6, 57, 16, 36]),
}
_DIGEST = "42bde468eebed1f273c6fac34b7936bda1d8103663001a791938adf8a2c1f998"

# Manual annotations by session and request turn, applicable only to this corpus.
_REVIEW = """\
batch1_good_200/219 F Peaceful interrogation exhausted twice. Avoid harm.
batch1_good_200/227 F Deadly darts warrant retreat.
batch1_good_200/462 F Repeatedly shut gates and burden justify resupply.
batch1_good_200/490 U Sleep for training gives no reason to drop the interrogation.
batch1_good_200/531 F Charm exhausted the peaceful topics.
batch1_good_200/538 F Agarmir still home after waiting. Defer entry.
batch1_good_200/587 F Second timing attempt failed.
batch1_good_200/621 F Prisoner exhausted ordinary dialogue.
batch1_good_200/693 F House barred even after alternate approach.
batch1_good_200/727 F Charm and topics exhausted.
batch1_good_200/792 F Repeated shut gate and target given up.
batch1_good_201/13 U The ambush requires defense, not a new quest.
batch1_good_201/45 U One failed puzzle chest route leaves alternatives.
batch1_good_201/88 F Prisoner refused after Charm.
batch1_good_205/41 U Pay the bounty and return. No link to Battlehorn.
batch1_good_205/54 F Nilphas does not stock the forge.
batch1_knight_195/512 U Selling does not justify leaving Swampy Cave.
batch1_knight_195/578 U Multiple arrivals do not exhaust the troll search.
batch1_knight_196/98 F Two empty conversations. Avoid harm.
batch1_knight_196/172 F No peaceful topics remain.
batch1_knight_196/185 F Forge book reported in inventory. Verify ownership.
batch1_knight_196/210 F Interrogation has no remaining topics.
batch1_knight_196/222 F Forge not for sale.
batch1_knight_197/135 F Captive explicitly refuses.
batch1_knight_197/159 F Neither supplier stocks the required wines.
batch1_knight_197/237 F Captive refuses peaceful questioning.
batch1_knight_197/360 F Charm left no peaceful topic.
batch1_knight_197/479 F Repeated questioning exhausted.
batch1_knight_197/550 F Planner reports no lawful wine source. Verify stock.
batch1_knight_197/611 U New guild trip without a fresh interrogation blocker.
batch1_knight_197/655 F Third wine supplier checked.
batch1_knight_197/700 F Oreyn and prisoner exhausted.
batch1_knight_197/791 F Charm failed. Seek a lawful alternative.
batch1_knight_197/854 F No progress after Charm.
batch1_knight_197/866 F Receipt held and forge unavailable.
batch1_knight_198/52 F Explicit refusal justifies cooling off.
batch1_knight_199/14 F Fish quest supplies Water Breathing for training.
batch1_knight_199/19 F Aelwin retired. Return to training.
batch1_knight_200/11 F Underwater danger. Swim to shore.
batch1_knight_200/30 F Captive exhausted. Avoid harm.
batch1_knight_200/43 U Earlier evidence says Aelwin retired. No new lead.
batch1_knight_200/46 F Stage 100 and no more topics.
batch1_knight_200/55 F Missing sustained Water Breathing after search.
batch1_knight_200/154 F Failed wait and missing breathing prerequisite.
batch1_knight_200/224 F Locked private door. Respect lawful profile.
batch1_knight_200/271 F Repeatedly locked private door.
batch1_neutral_201/256 F Eye displayed and curator has no further business.
batch1_neutral_201/298 U Fight the Hunger locally. Leveling is unrelated.
batch1_neutral_201/322 F No living nearby Gnarl reported. Verify before leaving.
batch1_neutral_201/354 F Lady is a related subgoal after Thadon.
batch1_neutral_201/357 F Stage 130 scene silent after activation and listening. Known stall.
batch1_neutral_201/393 F Bark behind a private lock is not a living target.
batch1_neutral_202/30 F Display complete and curator exhausted.
batch1_neutral_203/40 U No proven blocker for switching to brewing.
batch1_neutral_203/114 U Health loss warrants recovery. Search still open.
batch1_neutral_203/124 F Return to the hunt already identified as underway.
batch1_neutral_203/147 U Quiet search gives no evidence of exhaustion.
batch1_neutral_203/203 F Dangerous shaman. Retreat to recover.
batch1_neutral_203/229 F Eye displayed. No further business.
batch1_neutral_203/284 U Hostile interruption alone cannot end the hunt.
vanilla_new_evil_044/256 U Inner route blocked at 21:59. Check crawlspace access.
vanilla_new_evil_044/307 U Wrong container at 22:23. Already outside at takeover.
vanilla_new_evil_044/373 U Gave up one target at 22:41. Already outside at takeover.
vanilla_new_evil_044/448 U Repeated one route at 20:56. Recheck inner door.
vanilla_new_evil_045/480 F Hard lock and missing picks.
vanilla_new_evil_045/509 U One supplier lacks picks. Armor shopping is unrelated.
vanilla_new_good_037/18 F Trapped beyond the gate. Sigil Stone enables escape.
vanilla_new_good_039/15 F Missed meeting after repeated attempts. Retry later.
vanilla_new_good_039/112 U Kept the book and survived combat. No proven blocker.
vanilla_new_good_041/35 F Garrus absent across two visits.
vanilla_new_knight_026/243 U One letter route failed. Training can wait.
vanilla_new_knight_026/265 U Same inaccessible target. Alternate lawful entry unproven.
vanilla_new_knight_026/405 U Gave up on one target without exhausting approaches.
vanilla_new_knight_026/746 U One supplier lacked ectoplasm. Selling is unrelated.
vanilla_new_knight_029/407 F Repeated failed approach. Avoid violent confrontation.
vanilla_new_knight_031/115 U No new proof that every lawful route is closed.
vanilla_new_knight_031/201 F Repeated attempts exhausted peaceful retrieval for now.
vanilla_new_knight_031/274 U Lift moving at takeover. Practice weapon in town is unrelated.
"""


def rows(path):
    with path.open("rb") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def corpus(root):
    plans = {}
    for career, (first, counts) in _PREFIXES.items():
        for number, count in enumerate(counts, first):
            sid = f"{career}_{number:03}"
            plans[sid] = list(islice(rows(root / sid / "situation/plans.jsonl"), count))
    if hashlib.sha256(json.dumps(plans, sort_keys=True).encode()).hexdigest() != _DIGEST:
        raise ValueError("Source plans differ from the reviewed prefixes. Refusing to apply labels.")
    return plans


def review_flags(previous, plan):
    """Broad screen only. A flagged trip may still serve the same expedition."""
    if not previous:
        return []
    flags = []
    quest = (plan.get("quest") or "").strip()
    if quest.casefold() != previous.casefold():
        flags.append("changed" if quest else "omitted")
    if plan.get("goal") not in (None, "", "quests", "guilds"):
        flags.append("chore")
    if any(s.get("action", {}).get("type") in ("fast_travel", "stash") for s in plan["steps"]):
        flags.append("travel")
    return flags


def scan(plans):
    totals = Counter()
    changes, chores, trips = [], [], []
    for sid, records in plans.items():
        replies = [r for r in records if isinstance(r.get("plan"), dict) and r["plan"].get("steps")]
        previous = ""
        for i, r in enumerate(replies):
            totals["proposed"] += 1
            if i + 1 < len(replies) and replies[i + 1]["why"].startswith("you changed quests"):
                totals["inferred_refusals"] += 1
                continue
            totals["accepted"] += 1
            plan = r["plan"]
            quest = (plan.get("quest") or "").strip()
            entry = dict(
                session=sid,
                turn=r["turn"],
                takeover=r["taken_over"],
                before=previous,
                after=quest,
                goal=plan.get("goal"),
                trigger=r["why"],
                flags=review_flags(previous, plan),
                steps=[s["action"].get("type") for s in plan["steps"] if s.get("action")],
            )
            if quest and plan.get("goal") not in (None, "", "quests", "guilds"):
                chores.append(entry)
            if previous and previous.casefold() != quest.casefold():
                if r["why"].startswith("the journal"):
                    totals["journal"] += 1
                else:
                    totals["changed" if quest else "omitted"] += 1
                    changes.append(entry)
            if "travel" in entry["flags"] and previous.casefold() == quest.casefold():
                trips.append(entry)
            previous = quest
    return totals, changes, chores, trips


def annotate(root, changes):
    notes = {}
    for line in _REVIEW.splitlines():
        key, tag, note = line.split(" ", 2)
        notes[key] = ({"F": "fair", "U": "unfair"}[tag], note)
    # One forward scan per session. Never cite events after the takeover.
    for sid in dict.fromkeys(row["session"] for row in changes):
        events = rows(root / sid / "events.jsonl")
        event = next(events, None)
        recent = deque(maxlen=6)
        for row in (r for r in changes if r["session"] == sid):
            row["verdict"], row["note"] = notes.pop(f"{sid}/{row['turn']}")
            while event and event["model_turn"] < row["takeover"]:
                recent.append([event["model_turn"], event["outcome"]])
                event = next(events, None)
            row["prior"] = list(recent)
        events.close()
    if notes:
        raise ValueError(f"Missing departures {list(notes)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions_root", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    plans = corpus(args.sessions_root)
    totals, changes, chores, trips = scan(plans)
    annotate(args.sessions_root, changes)
    totals.update(row["verdict"] for row in changes)
    report = dict(
        sha256=_DIGEST,
        prefixes={k: len(v) for k, v in plans.items()},
        totals=totals,
        departures=changes,
        labelled_chores=chores,
        same_quest_trip_candidates=trips,
    )
    intro = f"""# AI-1099 historical departure review

Across {len(plans)} sessions, {totals["fair"]} of {len(changes)} departures look fair and
{totals["unfair"]} require a challenge. These are manual judgments about the old pilot.
They do not measure the new policy or prove a route was traversable.

The planner logged proposals before admission. Of {totals["proposed"]} replies with steps,
we infer {totals["inferred_refusals"]} refusals from the next reply's "you changed quests"
trigger and {totals["accepted"]} takeovers. Count case-insensitive quest changes within sessions,
excluding {totals["journal"]} journal-triggered changes. {totals["omitted"]} omit the quest and
{totals["changed"]} name another one. Separately, {len(chores)} plans name a quest but choose
a goal outside quests or guilds.
We also flag {len(trips)} same-label fast travel or stash proposals for review.
These screens can overlap and cannot establish whether a destination is local.

Fair includes a supported pause for safety, timing, missing prerequisites, lawful refusal,
or a continuation under a different label. Unfair means insufficient grounds to switch
at takeover. A failed approach or a fight alone does not exhaust a site. Verify planner
claims against world state before granting a future departure. Repeated refusals with
unchanged evidence can still warrant the bounded surrender escape.

The JSON records the frozen plan prefixes, request and takeover turns, prior outcomes,
and the separate chore list. Review ambiguous cases against the archived observations.

| Session / request | From | To | Judgment | Evidence or missing check |
|---|---|---|---|---|
"""
    lines = [
        f"| {r['session']} / {r['turn']} | {r['before']} | {r['after'] or '-'} "
        f"| {r['verdict']} | {r['note']} |"
        for r in changes
    ]
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.out / "report.md").write_text(intro + "\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(totals))


if __name__ == "__main__":
    main()
