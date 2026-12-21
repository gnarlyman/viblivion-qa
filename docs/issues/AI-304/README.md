# AI-304: one trap off the route stopped travel over and over

- **Domain:** AI Play / hazards (`src/vibqa/play/hazards.py::approaching`)
- **Status:** Harness fix in place; verified live (see the tracker row).
- **Seen in:** DeepSeek v15dc `20261219_094034_3f8e`, build 135. Outside Skingrad at night it ended `stalled` at t361.

## What happened

- `travel` to the Skingrad gate returned `hazard_near` 9 times in a row for `ActivatorFlameNode2` (`0000345B`, a trap spell with a player trigger), 415 units away at bearing -55. Each call moved about 0.04 units net.
- `approaching` yields whenever the player crosses into a trap's warning radius (proximity + 125). Unstuck and replan moves rocked the player out of and back into that radius, so every call stopped again.

## Fix

- `approaching` remembers each trap it has warned about, with the player's position at the time. It skips that trap until the player has been 1500 units (`HAZARD_REWARN_DIST`) from that spot, then warns again on the next approach. `possible_hazards` still lists the trap every turn.

## Verification

- `tests/test_play_vision.py::test_one_trap_warns_once_until_the_player_has_been_well_away`.
- `tests/test_play_world.py::test_routed_walk_skirts_contact_trigger_but_stops_for_a_direct_approach` now treats each check as a fresh approach.
- Full suite: 2656 passed; ruff clean.
