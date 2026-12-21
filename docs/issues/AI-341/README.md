# AI-341: travel to a bedroll inside a tent stalled on the tent wall

- **Domain:** AI Play Issue (`AI-*`), skills / bed approach (`vision.py` `_bed_from_sides`).
- **Session:** Haiku `20261219_204852_2f5b`, build 323, bandit camp near Fort Nikel (cell `00007BA0`). `stop_reason: stalled` at model turn 84.

## What happened

- Haiku wanted to sleep to take a pending level-up. `travel` to the survey's Bedroll stopped 91 units away (straight-line arrival) and the bed aim ended `arrived_no_target`.
- The final frame shows the crosshair on tent cloth: the pick hit `STAT 0000C1AB` (the tent) every time. The bedroll is inside the tent, and the player stood on its closed side.
- Haiku repeated travel/look/move to the same bed eight times from the same spot until the stall guard ended the run.

- **Second case (same session pair):** DeepSeek `20261219_204852_b420` stood 2 units from a Grayrock Cave bedroll. Every pick hit a dead creature (`CREA 00088356`) lying on it. It looked around ten times until the stall guard ended the run.

## Fix (harness)

- `vision._bed_from_sides`: when the bed aim misses and the crosshair is on solid scenery (`STAT`, `TREE`, `ACTI`, `DOOR`) or a dead actor lying on the bed, walk to points 90 units around the bed (nearest first) and aim again from each. It stops on danger.
- If every side fails, the result carries a hint naming the blocker and saying to pick another bed or sleep elsewhere.
- Tests: `tests/test_play_bed.py::test_bed_inside_a_tent_is_aimed_at_from_its_other_sides` `::test_a_body_lying_on_the_bed_counts_as_a_blocker` and `::test_bed_blocked_from_every_side_says_so`.
