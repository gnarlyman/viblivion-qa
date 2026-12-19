# AI-5: AI play walks timed out and got stuck on the way to doors (Go Fish return trip)

_Formerly H-194._

- **Domain:** Harness / QA Runner (AI play skills: `src/vibqa/play/skills.py`, `navgrid.py`, `esm_names.py`, `drivers.py`)
- **Status:** FIXED (merged in PR #13 `3dcde72`; follow-up below uncommitted). Live checks: X3_walk1/2, X3_run1, X3_v3full1/2 (scripted bot), S5_full_r1 (Sonnet).
- **Design review:** Fable, 2026-12-14 (diagnosis and ranked design; items 1–4 and 9 built, plus the Run key).

## Symptom

Go Fish passed with the scripted bot (X3_bot8, X3_bot9) and with Sonnet (S4_full_r1, 165 turns, $2.07), but the walk back to Aelwin's house was slow and fragile. The return trip took 5 `go_to {marker}` calls, about 1,100 skill steps and 10,600 frames: two `timeout`s, fumbling the garden gate, then `stuck` 577 units from the door at (220, 62401). That was the same spot in every run, on the far side of the house.

## Causes (Fable's diagnosis, checked against X3_bot8/9 turns)

1. **Wrong goal.** The walk aimed at the door's own position, which is inside the wall, along a cheap straight leg off the pathgrid (`OFF_GRID_FACTOR` 2). That leg went round the back of the house.
2. **Planned once.** No pathgrid node lay within 900 units of the lake, so the route was the bare goal and was never refreshed once the player came ashore.
3. **Sliding was not seen as blocked.** Steps of 4–12 units along a fence passed the "20 units over 5 steps" test (273 of 1,077 steps).
4. **Corner cutting.** The walker aimed at the next node from wherever it stood, into fences beside the gate.
5. **The character walked.** Holding Run is 2.8× faster.

## Fix

- **Door approach points** (`esm_names` index v5, `door_approach`). For each load door, the destination of its paired door's teleport record (XTEL) is where the game sets the player down coming out: walkable, just in front of the door. 4,396 of 4,397 doors have one. For Door to Weye it is (564.5, 62924.6), and the game placed the player at (563, 62936). A door marker walks there, then on to the door.
- **Replanning** when the route is empty and the graph comes in range (every 3 s of steps), and on coming ashore.
- **Edge following** (`edge_aim`): aim 150 units along the current route edge.
- **Speed-based block detection:** 3 steps below 40% of the recent free speed.
- **Expensive land legs off the graph:** a goal within 300 units of a node prices the off-graph leg at 6×. A block on an off-graph leg bans the node it left from.
- **Run held** with forward on every walk step (`VIBQA_PLAY_HOLD_RUN=0` walks).
- **Progress budget:** a marker walk ends `timeout` after 20 s without getting 50 units closer, or at 120 s, instead of at a flat 40 s.
- **Attack: futile swings.** 4 swings that neither hurt the target nor move the player count as blocked and trigger a detour. X3_walk_full1 swung for 90 turns at static `00119F43` in front of a fish stranded on the shore.
- **Bot: retry cap.** A skipped fish gets at most 2 second chances (`FORGIVE`).

## Evidence

| Run | From | Return trip to the door | Whole session |
|---|---|---|---|
| X3_node2 (before) | 12-scale node | 4 walks: timeout, timeout, stuck, at_door; 8,573 frames | 9 turns, 145 s |
| X3_appr1/2 (approach point only) | 12-scale node | 3 walks: timeout, stuck, at_door; 6,745 frames | 8 turns, 111 s |
| X3_walk1/2 (walker v2) | 12-scale node | 1 walk, at_door, 1,700 frames, 0 unstuck | 6 turns, 41 s |
| X3_run1 (+ Run) | 12-scale node | 1 walk, at_door, 612 frames | 6 turns, 23 s |
| X3_v3full1/2 (all fixes) | seed save | 1 walk each, at_door, 976 and 977 frames | passed, 105 turns, 160 s; no walk `stuck` or `timeout` |
| X3_bot9 (before) | seed save | 5 walks | passed, 141 turns, 523 s |
| S4_full_r1, Sonnet (before) | seed save | timeouts, then stuck twice | passed, 165 turns, $2.07, 991 s |
| S5_full_r1, Sonnet (all fixes) | seed save | 1 walk, at_door | passed, 123 turns, $1.46, 607 s; 44 `go_to`s, none `stuck` or `timeout`; 5 attack timeouts on moving fish |

### Repeatability check on the archived Go Fish bot runs

Both build 135 sessions completed the quest with the same 105 bot decisions. Their physical inputs and timing diverged during combat. The return walk still reached the door on the first attempt in both sessions. The cause of the combat variation is unverified.

To check, read `E:\ViblivionQA\ai_sessions\<id>\turns.jsonl` in `turn` order with `store.load_turns`. Compare the bot's `action` on rows with a `model_turn`, then compare rows with a `compiled` input by zero-based `seq`. The manifests match on build (`5a9f1a0`), seed (`weye_fish.ess`), shim hash and play settings.

| Evidence | X3_v3full1 | X3_v3full2 |
| --- | --- | --- |
| Physical turns | 940 | 928 |
| First differing `after` state at sequence 810, world frame 15910 | [Frame 811](x3_v3full1_t0811.png) | [Frame 811](x3_v3full2_t0811.png) |
| Position of fish `FF000922` at that hold | (1274.90, 55308.18, -21.05) | (1271.92, 55320.86, -19.60) |
| First differing input at sequence 811, mouse delta | (-1, 0) | (87, -10) |
| Final world frame | 18123 | 17928 |

At sequence 810 the compiled inputs and delivery counts still matched. Only `after.pos` and `after.nearby` differed. The raw observations establish the position change. Both screenshots show the same target label. A comparison of bot decisions alone would miss this divergence.

### Walker tests in `tests/test_play_v3.py`

- Approach goal (control: without approach points the plan targets the door).
- Edge aim.
- Sliding detection.
- Land-leg pricing.
- Futile swings (control: unlimited swings never detour).
- Bot retry cap (control: 36 attacks without the cap).

Final reward frame of the first passing run: [x3_bot8_reward.png](x3_bot8_reward.png).

## Follow-up (15 December 2026, uncommitted)

- **Interior pathgrids, now built.** `navgrid` keeps one graph per interior cell, with floors apart (`NAV_VERSION` 2). `go_to {ref}` indoors walks it, and `go_to {marker}` indoors no longer uses Tamriel's graph by mistake. Tests are in `tests/test_play_navgrid_interior.py`.
- **`go_to {ref}` outdoors was still a straight walk.** It routed only for markers. In 2 of 3 Sonnet runs of the second goal, A Venerable Vintage (`V1_sonnet_r1`, `r2`), the walk from a Weye house to the inn door ended `stuck` (25 steps, 3 unstuck) before a retry arrived.
  - Fix: for a ref on land beyond 500 units, `go_to {ref}` now walks the pathgrid to the door's exit point.
  - Result: `V2_sonnet_r1..r3` arrived first time (14 steps, 0 unstuck).
  - Go Fish is unchanged: the `X4_bot1` bot passed in 106 turns.
  - Test: `test_go_to_outdoors_far_ref_routes_round_a_wall`. Control: without routing, the walk ends `stuck`.
- **Go Fish pass rate on the final walker.** Sonnet passed 4 of 5 runs (`S5_full_r1` and `S6_full_r1`, `r2`, `r4`). The fifth, `S6_full_r3`, was a search failure, not a pathing one (AI-7).

## Not built (Fable's remaining items)

- Gates as pathgrid edge attributes.
- Persisted per-cell blocks and crossings (`navmem`).
- Slope costs.
- Varying the step size.
