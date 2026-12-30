**Class:** AI Play Issue (gates, search). `batch1_good_174`, build 408, Xedilian (`0001033A`). Not fixed.

## What happened
"Baiting the Trap", first observation room: once the switch has been used, the game opens gate `000405A2` before the pad `00011EF3`.
- The search (turn 133) still said of that pad "shut off by the Metal Gate, and no switch for it is known".
- It offered the pads `000405A3` (gate `000405A4`) and `00011EEB` (gate `000405A1`) as walks, though both gates are shut. Results: `timeout` at turn 315, `same_blocked_route` at turn 411.
- Elara went on by walking up to `000405A2`. Cost: about 400 turns, two minutes.

## To look at
- When the quest moves on, what is known of a gate that only a script opens should count as unknown, not as shut.
- `000405A1` and `000405A4` have no path points in the game data, only a place (`Gate.at`): a pad right behind such a gate should not be promised as a walk.
