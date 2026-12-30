**Class:** AI Play Issue (safety rule). `batch1_knight_165` (end) and `batch1_knight_166`, build 408, The Fringe.

## What happened
In the fight with the Gatekeeper Urzara stood at a rock and cast spells. Within 25 turns (24690-24715) the position rose from z 2021 to 2228 without a step, and ended 850 units above the floor. The game reported `char_state` in the air, `support` 0 and a `fall_time` that went on growing (25 s) on one and the same spot.

The safety rule took that for a long fall and chose `wait 250` each turn. Session 165 ended as stalled, and so did 166 from the save of that spot. The career then took an older save by itself and went on: about 10 minutes lost.

## Fix
`play/brain/arbiter.py` braces only while the position changes.

## Not known
Whether she could walk out of such a spot, and whether the original game pushes the player up into rocks in the same way.
