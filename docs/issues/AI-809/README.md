**Type:** AI Play Issue (`AI-*`), harness code. Not a game issue and not caused by build 393.
**Status:** open, cause confirmed in code. Found on 2026-12-27 in the career `batch1_good` (Elara), session `batch1_good_041`, build 393 (`qa-live-rc1`), Realm of Oblivion.

## Seen

She was stuck on a ledge (`-6968, 4172, 1564`) with 110 to 153 of 369 health. A Storm Atronach (`FF002C2A`) and a Dremora Kynmarcher (`FF002C79`) were after her, about 970 to 1,400 units away with no walking route to her.

- Turns 12, 16 and 19 to 23: `heal` ended `unsafe` seven times. From turn 19 to 23 she did not move at all.
- She kept losing health there in steps of 5 and 15, for example 137.5, 132.5, 117.5 in two consecutive steps. Magicka went from 81 to 1 for a net gain of about nothing.
- All that time the card said: "Use heal now, **which works**. Then walk on, out of their sight and range". The planner repeated it as "Restore the missing 259 health while the pursuing Daedra cannot reach you".
- At turn 24 `drink` answered `not_needed` and sent her back to `heal`, at 32 percent health.

At turn 26 she walked on by herself and healed on the way.

## Cause

`foes.view` gives this advice when every fighter is `apart` (`no_way`, `stands_off`, `behind_a_gate`). That says only that nobody can walk to her. Whoever shoots or casts still hits, and `heal` ends with `unsafe` whenever she has lost health. The text does not look at the last heal or at recent damage, although the same card has both (`recent_damage_hp` 15 to 40, `last.result.outcome` `unsafe`).

Not proven: which of the two hit her. The health loss itself is in `turns.jsonl` (seq 909, 925, 926).

## Suggested fix

When she lost health since the last look, or the last `heal` ended `unsafe` with everybody `apart`, say "they hit you from afar: get out of their sight first, then heal", and do not offer `heal` again on the same spot.

**Code:** `src/vibqa/play/foes.py` (`view`), `src/vibqa/play/care.py` (`heal`, `no_heal_now`).
**Related:** [AI-421](../AI-421/README.md), [AI-679](../AI-679/README.md).
