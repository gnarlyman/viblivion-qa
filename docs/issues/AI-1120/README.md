# A good plan is thrown away because a locked door "opened" or a "lift" moves

**Class:** AI play (harness), `rt_play/pilot.py`. Reported by the user on 2026-12-31 (`vanilla_new_knight_036`).

## What happens
Mograsha had to see Count Hassildor, who is behind a locked door. The new plan was right: ask Hal-Liurz to fetch
him, `listen`, then ask him (turn 163). It was dropped with `stale_premise_dropped: door_opened`. The old plan
stayed, and Mograsha walked to the locked door three more times (turns 165, 168, 175) until the Count came out.

## Cause
1. **`_stale_premise_cleared`, "door_opened":** `skills.locked_target(obs)` only knows the door under the
   crosshair. When she turns to anybody, it is None, and `if "locked" in why` takes that for an opened door.
2. **`_lift_in_transit`:** `lifts.in_transit` does not exist, so the fallback always decides: 120 units up or down
   in the same cell are a "lift". Stairs are enough. It dropped the next plan too (turn 178).

Of 15 dropped plans in all careers, 6 are "door_opened" and 6 "lift_in_transit".

## Fix wanted
1. "door_opened" only when that very door (`_asked_locked_ref`) shows an open state, or she is through it.
2. No lift without a lift: delete the fallback by height.
