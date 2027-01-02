# While a foe is near and the plan is still being made, body searches that are refused at once are chosen again and again, and end the session as "stalled"

**AI play issue.** Found by `@claude-lead` from raw incident #827 (`vanilla_new_knight_070`, Mograsha, The Fringe, 2027-01-02 09:12 MST).

## Seen
- Steps 314 to 336: 23 times `loot` on one of five Skeleton bodies, each answered `hostile_near` in 0 frames. They took 7 seconds.
- The planner had been asked at step 312 and needed about 10 seconds. The options list held nothing but those bodies (`choices.jsonl`: 5 moves, later 1).
- The last ten steps fell into one and the same game frame (9 frames in all). `progress.observe` counts ten steps with no change as `stalled`, so the session ended.

## How often
- 90 newest sessions, 48,320 steps: 65 body searches refused at once, in 20 rows; the longest before this one had 5.
- 106 sessions of the six careers ended as "stalled". This is the only one in which the last ten steps took no game time, so the stall rule itself is right.

## Cause
`moves._thing` offers every body in view. `loot` refuses each one while a foe is within `HOSTILE_NEAR`, unless it is worth the risk. Only `loot` knew that.

## Fix
One owner: `loot.foe_forbids(session, ref)`. `loot` asks it, and `moves.unlootable_corpse_refs` is to ask it as well (`rt_play/moves.py`, `@agy-lead`'s file). With nothing to do the driver then waits for its plan.

## Also seen: the Gatekeeper stood on Mograsha's head
From turn 8,963 on the Gatekeeper (`000435B7`) was within 0 to 100 units of Mograsha on the flat and 130 to 195 units higher, for 4,987 frames (83 s) and over 600 units of ground. It did no harm (407 of 407 health all the time), but every walk ended `stuck` or `same_blocked_route`.
In 250 chapters of the newest sessions this happened 53 times for a moment; the next longest lasted 19 s. Nothing tells the character what holds it. Open point: say so in the walk's answer ("it stands on you"). Whether the original game allows it is not known.

- **`rt_play` side merged in `gnarlyman/viblivion-qa#608` (`11ce1f91`):** `src/vibqa/rt_play/moves.py` `unlootable_corpse_refs()` now checks `loot.foe_forbids(session, norm)` when present. Note: `#609` (`b3b11b80`) added `loot.foe_forbids` and fixed the `tests/test_play_move_safety.py` stand-in session for `_shm_fallback_due`.
