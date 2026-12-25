# AI-490: A door under water with no path to it

**Status: FIXED on 2026-12-24 in code and tests, seen in a replay.**

## Seen

The lower door to the Catacombs lies round a bend of a flooded tunnel. `shara_after_060` swam at the rock before it, and spent 80 decisions
there.

## Fix

Whoever comes in through a door is set down straight before it. That line is the way in: she swims to its far end first and then along it.

## Replay

`tunnel_lab_1`: through the tunnel and the door at the first try. `skills.py` (`LANE`). Tests: `tests/test_play_door_approach.py`.
