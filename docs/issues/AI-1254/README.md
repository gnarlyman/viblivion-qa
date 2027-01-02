# Under water the same ceiling is pushed against twice

**AI Play Issue.** Seen in `batch1_knight_234`, steps 287 and 288 (Veyond Cave).

`surface` ended `ceiling` with the hint "Do not surface here again". The next step was `surface` at the same spot,
with 13 seconds of air left. Urzara then left by the trap door with about 10.

Six careers, sessions of the last ten days: `surface` ended `ceiling` 61 times. 34 times the next step was `surface`
again, 26 of those within 5 units of the same spot, and every one of the 26 ended at the ceiling again. A repeat takes
2.0 s (middle), 5.7 s at most.

## Fix
`skills.surface` keeps the spot of the ceiling. From there it answers at once, with the way out, and takes no air.
Elsewhere it swims up as before, and the spot is forgotten once her head is in the air.

## Open
`RtPilot._idle` still offers `surface` there (up to its own limit). With this it costs no air.

## State
Merged as [#564](https://github.com/gnarlyman/viblivion-qa/pull/564), not yet seen in a live career.
The place was the cell `0005B2AA`, reached by the trap door from "Veyond Sea of Darkness", not "Veyond Cave".
