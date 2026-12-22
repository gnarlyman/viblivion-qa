# AI-362: Refused at the Sigil Stone, the run oscillates between the stone and a missing attacker

**Domain:** AI Play / goal navigation (`src/vibqa/play/attackers.py` reminder and refusal; guide route)
**Status:** ~~The guide cannot route back to the missing attacker.~~ [Verified in `sig_c58` with the optional return guide](navigation.md#live-check-in-group-16), trial `a02fdf5f9b2b`. Default behavior remains open.
**Found in:** `sig_c50` (group 13). The run ended `max_active_ms` at full health after 504 model turns and 19 kills.

After the group 21 freeze, the same flag also exposes [a persistent objective and the last recorded location, HP and age](navigation.md#persistent-last-sightings-after-the-group-21-freeze). [Group 22's first live sightings](navigation.md#group-22-prompt-check) matched all three driver prompts.

## What happened

1. Model turns 1–148 followed the winning route of c36 and c38 cell by cell. Both of those reached Sigillum Sanguis (`1D4D5`) at turn 142–146 and took the stone by turn 159–167.
2. Scamp `FF00205C` (base `0002D802`) entered the attacker ledger outside (`aimed_cast`, first cell `00021082`).
   - Two duels against it timed out: model turns 14 and 48, cells `21079` and `21078`.
   - It stood 300–900 above the knight and 1,300–9,000 away, mostly out of sight.
   - The last observation of the Scamp was at log turn 22592 in exterior `00021072` at `[3197, 19652, 2103]`, with 70 of 80 HP.
3. At model turn 186 the knight stood at the Sigil Stone at 176/176 ([c50_at_stone_refused.png](c50_at_stone_refused.png)). `finish_refusal` answered: *"1 enemy that attacked you is still alive: Scamp (FF00205C) last seen in Plane of Oblivion."*
4. Model turns 186–503 cycled `1D4D5 → 1D0C8 → 1D4D5 / 85E4F` about 10 times.
   - Typical cycle: turn 195 reached the Runed Portal down toward the exterior. At turn 196 the model reversed: *"The Sigillum Sanguis door is uphill from here. The targeted Runed Portal leads down, away from the Sigil Stone."*
   - The player returned to the exterior via the high bridge. The Scamp appeared in the nearby list 2,281 units below the player and remained out of view.

See [the return route and replay checks](navigation.md) for the opt-in planner and the remaining live test.

## Why

The model gets two goals that conflict:

- The guide route and `travel` always lead to the Sigil Stone.
- The attacker reminder says to go back to the Scamp's last area.

Each new observation re-centers the guide on the stone. The backtracking intention lasts only a few turns, so the run never reaches the place where the Scamp was last seen.

## Proposed direction (for discussion)

- After a `finish_refusal`, route toward the outstanding attacker:
  - point the guide or `travel` target at its last-known cell and position until it is seen dead, or until a set search budget runs out;
  - expose that target as a single explicit navigation objective.
- Before leaving an area with a ledger attacker that keeps out of reach, use a ranged option (bolt) or a lure.
- The rule stays: every enemy that attacked must die. This issue is about reaching the enemy, not relaxing the rule.

Out of scope here: c33 killed the same `FF00205C` (61.0 dealt for 35.8 lost).
