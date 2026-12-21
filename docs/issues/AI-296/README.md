# AI-296: retreats in a cave backed into walls and ended "blocked"

- **Domain:** AI Play / retreat (`src/vibqa/play/skills.py::retreat`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17bu, `20261219_074607_aa43`, model turns 118-176 (build 135, goal `kvatch_gear`). The run ended `dead`.

## What happened

- In Fallen Rock Cave, Haiku attacked a Zombie (80 health) with style `guarded`. It had no healing potions.
- The first exchange cost 32 HP for 37% of the zombie. The second brought it to 62 HP and `fight_odds` said "losing".
- It then retreated 13 times and tried to heal 9 times. Most retreats ended `blocked`: a retreat only walked straight back, and two stalled steps against a cave wall ended it. Heals stayed refused with the zombie in reach, and magicka ran out.
- It died at turn 176.

## Fix

- After a stalled step, `retreat` backs away diagonally (back plus left, then back plus right), still facing the foe. It reports `blocked` only after `RETREAT_STALLS` (4) stalled steps.
- A `blocked` retreat names the nearest door (`escape_door`: ref, name, distance), with a hint to go_to it and activate it. A load door ends the chase, and the player can heal on the other side.

## Verification

- `tests/test_play_vision.py::test_retreat_faces_reference_and_stops_at_obstacle`: 5 turns, all with Back held. The third adds Left and the fourth adds Right.
