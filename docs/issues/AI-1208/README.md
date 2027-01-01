# A quest's spell for use on others is refused ("Stark Reality")

**Domain:** AI play (`cast`, `quest_uses`). Incidents #646 and #647, `batch1_neutral_222`, Castle Leyawiin, quest "Sanguine", 2027-01-01.

## What happened

Veyra was let in to the dinner and sat among all five guests. `cast` refused the spell of the quest four times: "No open quest gave her a spell called Stark Reality". They wasted two hours of game time, Ghost Walk and a scroll.

## Cause

1. The spell was not known as a quest's gift. Gifts were read from stages and from talk, but the statue's own script gives this one, in the same breath as the stage. Namira's Shroud and Hermaeus Mora's Soul Trap are given the same way.
2. A spell for others was known only when its script names one person. These three work on whomever they hit.

## Fix

- `quest_uses._gifts` also reads the scripts of things. In the game's data exactly these three spells are new, and none is lost.
- `cast` takes an optional `ref`: on whom. Without one it is the person the quest's marker points at.
- A spell with a wide area (Stark Reality: 300 feet) is cast over the people's heads, at the wall behind them.

## Why over their heads

The engine's area effect (`MagicCaster::FindExplosionLOS`) reaches only those whom a free line joins with the point of impact. Tried in the real game, from the save `batch1_neutral_222_t09482`:

| Cast at | Bounty (80 a head) | Quest |
|---|---|---|
| Vlarimil Orius (nearest to the table) | 80 | 2 of 5 counted, stuck at stage 25 (`lab_stark1`, `lab_stark2`) |
| The Countess | 160 | failed (stage 105) after paying the fine (`lab_stark3`) |
| over their heads | 320 | all 5, **stage 30: "I have succeeded in casting the Stark Reality spell"** (`lab_stark4`) |

## Worth knowing

- A guard comes at once. Going to jail is fine once all five are hit: the quest went on in the cell. Paying the fine takes her out of the castle and can fail the quest.
- The quest takes all belongings. They are in the chest at the shrine.

## Open

- Not seen in a career yet. The planner (`rt_play`) is not told about `ref`; the refusal and the quest's hint say it.
- Hermaeus Mora's quest: whom to trap is for the character to say, and its alignment.

## `rt_play` Companion Update (`gnarlyman/viblivion-qa#514`)

- Merged [gnarlyman/viblivion-qa#514](https://github.com/gnarlyman/viblivion-qa/pull/514) (`518e0157`):
  - `src/vibqa/rt_play/minds.py`: Documented optional `cast {"item", "ref"}` in `PLANNER`, advised `strategy` to choose going to jail rather than paying the fine when casting a quest spell triggers an immediate guard arrest, and added `(("item", "ref"), ("cast",))` to `SHAPES` for strict-schema planners (`closed_plan()` / `CodexCliDriver`).
  - `src/vibqa/rt_play/pilot.py`: Forwarded `result["hint"]` in `_hear` for any non-`"cast"` outcome, and stopped treating `cast` outcome `"gone"` as a transient `INTERRUPTED` `step.cut` in `_judge` so the planner wakes immediately with the hint in `since_plan`.
  - `tests/test_rt_play_commitment.py`: Added `test_ai1208_cast_optional_ref_schema_planner_guidance_and_gone_hint`.
- Verified: `pytest -q tests/test_rt_play*.py` (`504 passed, 1 warning in 8.77s`), `ruff check src/vibqa/rt_play tests/test_rt_play_commitment.py` (`All checks passed!`).
