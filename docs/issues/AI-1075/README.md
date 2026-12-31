**AI Play Issue** (death analysis, no code change). `vanilla_new_good_023`, model turns 243-247 (records 7777-7976), Howling Cave Lower Galleries, 2026-12-31 06:40 MST. Brienne: health 265 -> 0.

## What happened
1. Turn 243, `gather` (Wisp Stalks): the first enemy (`FF0024F3`) came into clear view 1,182 units off at record 7796. The walk went on for 12 more steps into the hall and ended `hostile_near` with four enemies within 1,000 units (six by the next record).
2. Turn 244, `wear` Glass Longsword (weapon in hand nearly out of charge). The decision model gave "new plan needed" 0.87.
3. Before turn 245 was carried out 146 frames passed (record 7817 -> 7818). The nearest enemy came from 730 to 260 units. The chosen cover spot was taken by then (`no_option`).
4. Turn 246, run back to the door 132 m away, past them all: an enemy 55 units off stood in the way, three `unstuck` moves, 256 -> 206 health.
5. From record 7828 she was staggered (`body.act` 8). Each further unblocked blow of the five started a new stagger, so no input landed. It let go once, after the potions (7899), and took hold again until she was dead.

## Ruled out, with numbers
- **Fight fixed on a far target:** no. The plan named `0001EC0A` (1,000 units off, not in view), but `duel_trace.jsonl` shows the fight on `0001EC08`, facing whoever was nearest.
- **"Only stepping back":** no. `duel_recover` is what the fight does while she is staggered.
- **A stagger that never ends (engine):** no sign of it. 2,892 staggers in 150 traces: mostly 16-27 records long; the long ones (up to 112) go with 3-11 further blows.
- **Running for the door as such:** 18 such runs in 150 sessions. In the other 17 health at the end of the run was at most 46 lower than at its start.
- **"Do not pick a plant within `HOSTILE_NEAR` of an enemy in view":** tried on 214 recorded `gather` calls of 40 sessions. 28 had an enemy in clear view; the rule fires in 2 of them and not in this one. Not built.

## Open
- An optional walk goes on with an enemy in clear view. Of the 28 calls, 2 were followed by a heavy loss (this one, and `vanilla_new_evil_021` turn 35: 181 -> 15 within the next turns, cause not looked into).
- Time passes for her while the next move is decided with enemies closing in (146 frames here).
