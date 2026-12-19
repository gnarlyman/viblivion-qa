# AI-265: Guarded blocking shows no measurable damage reduction

_Formerly H-461._

- **Domain:** Harness / QA Runner & Scripts / AI play combat
- **Status:** Diagnosed. Harness fix in place (broken-gear note, no "turn and fight" after a lost fight); live check pending.
- **Sessions:** Haiku v17o `20261218_150939_772b`, v17p `20261218_150939_638e` and v17s
  `20261218_154446_bd7e`. All three died to Boar `FF00118E` (base `00097A17`, `hp_base` 100) near the
  Chorrol gate.

## Evidence (v17s t6, one guarded `attack`)

Per step (player HP, boar HP, inputs):

| Step | Player HP | Boar HP | Input |
| --- | --- | --- | --- |
| approach x8 | 144 | 29.3 | block held 10 frames + forward |
| block | 144 to 123.8 | 29.3 | `mouse_button 1` held frames 1-44 |
| swing | 123.8 | 29.3 | `mouse_button 0` tap |
| block | 123.8 to 101.2 | 29.3 | held frames 2-45 |
| approach x8, swing | 101.2 | 25.7 | |
| block | 101.2 to 81.0 | 25.7 | held frames 1-44 |
| approach x12, swing | 81.0 | 22.1 | |
| block | 81.0 to 60.8 | 22.1 | held frames 1-44 |

Every hit landed during a block hold, and every one cost 20-22 HP. Unblocked hits in v17p were
about 18 HP. The input mapping is correct: the shim maps button index 1 to `SDL_BUTTON_RIGHT`
(`tools/vib_shim/vib_sdl2_shim.cpp` `ScriptBtnToSdlBtn`), the block control. DeepSeek's practice
history credits "guarding in combat" with 2 Block ranks, and Block rises only on blocked hits, so
blocking does register at least sometimes.

## Hypotheses

1. The block step always follows a swing, when the creature counterattacks. A circling boar hits
   from the side, and a block covers only attacks from the front. The re-aim at the start of the
   step may not finish before the hit.
2. At Block 21 with a Fur Shield, the reduction may be small, and the boar's damage may vary hit to
   hit, which would hide it.
3. Player damage is about 3.6 HP per swing on a 100 HP boar (Steel Shortsword, Blade 42), so the
   exchange ratio is poor whatever happens with blocking.

## Findings (2026-12-18)

- **Blocking does engage.** The sandbox binds `Block=003801FF` (Left Alt or right mouse), and the boar
  was dead ahead (bearing 0-6 degrees) at every hit.
- **The Fur Shield broke mid-fight.** In v17r (`20261218_153832_0ffc`) t280-t288 the shield was worn,
  and each blocked boar hit cost 17.6-18.4 HP. During the fifth block (t288) the shield went from
  equipped to unequipped with no agent action: the 75-condition Fur Shield had reached 0% and fallen
  off. v17s started from that save and blocked with a bare Steel Shortsword (20-22 HP per hit). Nothing
  told the model the shield was gone.
- **The exchange is ordinary Oblivion math.** The sword was at 91% condition (131.6 of 144 at the
  v17s save). At Blade 42, about 3.5 HP per swing against a 100 HP boar is close to vanilla, and so
  is roughly 18 HP per hit through a 2-armor Fur Shield at Block 21. The character is weak in melee
  for level 5. Neither the game nor the input mapping is at fault.
- **The harness told it to fight.** After v17r's losing exchange, the `retreat_failing` hint still
  said "turn and fight it with attack style guarded", including against a creature the fight ledger
  had already marked as too strong.

## Changes

- `PlaySession._watch_fight` notes worn armor or weapons that go from equipped to unequipped during
  a fight, and reports `gear_broke` (the item names, what that means, and how to repair). A
  `broken_gear` reminder stays in the observation until the item is worn again or gone.
- The `retreat_failing` hint no longer recommends fighting back when the creature's kind is in
  `too_strong`. It says to drink a potion and run for a gate, a door, guards or deep water.
- Tests: `tests/test_play_retreat_chase.py` (v17r shield break, lost-fight retreat).

## Live check: v17t (`20261218_155507_5a55`)

- t45: guarded fight, 144 to 63 HP while the boar went 30% to 19%. `fight_odds` said losing, and the model broke off.
- t75: `retreat_failing` gave the new hint ("Do not turn and fight..."). It escaped at 24 HP and healed.
- t200: at full health it asked to attack the peaceful 19% boar and was refused (ledger: 81 HP per 11%).
- t219-t253: the boar turned hostile. Haiku fought (144 to 61 HP) and **killed it**, plus a second boar, `FF00118F`.
- `_known_too_strong` now weighs the creature's remaining health against the ledger rate (finish
  it if the expected cost is under 80% of current HP), so a nearly dead one is not refused.

## Still open

The guarded rhythm stands still for 46 frames after each swing, which is when the boar counters. A
controlled `@repro` (the same creature and save, guarded against unguarded against a backstep after
each swing) would show whether a different rhythm trades better. Until then, the fight ledger and
the `too_strong` refusal keep the agent off creatures it cannot beat.

## Next

A controlled `@repro` comparison: the same creature and save, guarded against unguarded, with
damage per hit and Block skill progress per run. It also needs the bearing to the attacker at
the moment of each hit.
