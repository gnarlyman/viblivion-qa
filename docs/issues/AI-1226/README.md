**Classification:** AI Play / Harness Issue (`AI-*`). Not a `viblivion` game bug.

## Observed
1. **`vanilla_new_evil_102` (`t=2006`, `t=2245`, related to `AI-1219`):** `RtPilot._settle()` marked `cast "Open Average Lock"` `"done"` twice via `_in_vain()` even though `events.jsonl` never cast the spell (Veyrala was swimming underwater where ranged/open spells cannot be cast). Dependent steps ran as if the gate were unlocked, and the next plan wrote `"the previous spell failed"`.
2. **`vanilla_new_evil_099` (`turns 277-284`):** `RtPilot._moves()` filtered open `plan_1` (`go_to 00035A98`, Wood Door to Darkfathom Cave, 353u away in `nearby`) via `revisits.in_vain` (lacking `row.source == "plan"` guard), leaving Decision 2 with only unrelated quest options (`travel "Sins of the Father"`, `sure=0.297 < UNCLEAR` -> `"no move at hand stood out"`), dropping `"Whom Gods Annoy"`.

## Planned Fix (`src/vibqa/rt_play/pilot.py`)
- Add `"cast"` to `RESTS_ON` and `break` on non-first `_in_vain` `cast` steps in `_moves()`.
- In `_settle()`, fail uncastable `cast` steps via `_fails(x, why)` + `break` instead of marking `state = "done"`.
- In `_in_vain()`, report the underwater Open-spell refusal when swimming with a known/carried lock-opening spell ashore (preserving the 4-clause fallback message).
- In `_why_plan()`, wake immediately when a step has transitioned to `state == "failed"`.
- In `_moves()`, exempt `row.source == "plan"` from the ambient `revisits.in_vain` filter so reachable planned door steps are not silently dropped.
