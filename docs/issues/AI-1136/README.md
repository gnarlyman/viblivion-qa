# A plan's step still runs after what it was for has come about

**Domain:** Harness / AI play (`rt_play/pilot.py`, owner: agy).
**Found by:** passive watch, `batch1_knight_209` (Urzara), turns 795 to 797, 2027-01-01 01:31 UTC.

- Turn 795, `listen {"endure": true}` beside Tooth-in-the-Sea: the trial of breath was passed after three game hours ("You have passed your test. Well done.").
- The plan had a second step: `listen endure`, "Continue the uninterrupted trial if the first interval times out". It ran all the same, for up to six more minutes under water, with nothing left to wait for.

**Cause:** steps have no condition that the code can read. "If the first one times out" is only text in `why`.
**Idea:** when a step brings quest news that ends its quest, or ends its stage, the later steps of the plan for that quest are asked for anew instead of being run.

Cost here: about six minutes. Not fixed.

## Fixed (2026-12-31, PR #440, `d9664229`)

- Added `Plan.quest` (parsed in `read_plan`, canonically bound in `_take_plan`, persisted in `plan_state.jsonl` via `_keep_state`/`_go_on`).
- Added `_plan_quest_moved` and `_retire_obsolete_steps` in `src/vibqa/rt_play/pilot.py` (invoked in `consult` and `_moves`): once the plan's quest completes or its journal entry moves, remaining open steps not protected by `_sent_on()` are marked `"superseded"` (distinct from `"done"`, so `_catch_up` does not skip matching steps in the replacement plan) and logged to `since_plan`.
- Unrelated background quest updates leave the plan's steps open; `_sent_on()` urgent combat destinations (e.g., Great Gate) remain open with `past_enemies=True`.
- Cleared stale `Focus` in `_strays` when a reply drops a finished quest, excluded `"superseded"` steps from `_moves()` survey retention, and omitted superseded-only strategy / `"superseded"` entries from `brief()`.
- Verified: 351 targeted tests, ruff clean, replay-gate 32/32 + 4/4, `_CHECKED_BY` overlap 0, full 8-shard suite (8,784 passed, 6 skipped; 1 `test_live_video.py` contention flake passed 31/31 standalone), and 57 passed on `main` (`d9664229`).
