# A switch that shows from one side only is given up, and with it the only way out

**Class:** Harness / QA issue (AI play). Raw incidents #798, #800.

## What happened
Urzara (`batch1_knight_241`, steps 636 to the end, more than 150 steps) did not get out of Xavara (cell `00078CAE`). Each way ends at the Hidden door `00078F0C`. The game answered "Push Button 00079055 opens it, on this side: go_to that ref and activate it", and the walk to that button answered "Unreachable this session. Drop it from your plan". The session ended "stalled".

## Cause
The button is on the **west** face of a pier. She looked for it from (4492,497) and from (4513,652), 20 to 40 units too far east on the south and the north side of it. After a look in vain a walk goes round the thing once, to the nearest path point on "another side". Nothing asked from where the thing can be seen.

## Measured
The collision data of the rooms tells it. 303 recorded looks that found a thing with a body: it shows from there by the data in all 303. 191 that found a small loose thing: in 187.

## Fix (planned)
- The way round leads to a place on the paths from which the thing shows (`play/nav/sight.py`), with the old rule as the fallback.
- The text at the gate no longer sends her to a switch that is given up.

## Fixed by #602 (`b746eda7`), merged 2027-01-02
Lab `lab_xav5` from `batch1_knight_241_t28708` (build 407): from (4508,652), where the old code ended `arrived_no_target` (`lab_xav4`), the new one goes round by 37 units and has the button under the crosshair. Pressed, the Hidden door opens, and the walk to the way out of Xavara arrives.

Not yet seen in a live career.

## Seen live, 2027-01-02
`batch1_knight_245`, step 4, turns 366 to 372: in vain from (4501,497), the way round to (4480,478), the button under the crosshair, pressed within the same walk. Urzara left Xavara and was in Skingrad at step 12.
