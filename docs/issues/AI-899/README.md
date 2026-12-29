# {ID} — Heals at half health while the foe heals itself, and the fight never ends

**Domain:** AI Play Issue (combat, `src/vibqa/play/duel.py`), not a game issue.

## What was seen
`batch1_neutral_109` (Veyra) against Mankar Camoran, the attack that ended at turn 7834: 2,008 steps, 11,388 frames, outcome `timeout`.

- Veyra stood between 200 and 280 of 488 health all the time, cast 27 heals and struck 44 times.
- Mankar went between 44 and 146 health and got back 910 in all.

## Cause
The duel heals below 60 percent of health and at every window below 50 percent. That is right for a foe that only loses. One that heals itself gains by every heal of ours.

## Fix
Once the foe has got back half of its own health, heals wait until 35 percent of ours, and the time goes to blows. Raised from the dead does not count as healed (Mankar raises his children). Test: `test_no_heal_at_half_health_for_a_foe_that_heals_itself`.

The empty weapon was the other half of this fight: AI-898.
