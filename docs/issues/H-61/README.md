# ~~H-61: Retail Oracle — `dismiss_modal` Injects Retail-Only Clicks into Gameplay (`s_quest_stages`)~~

| Field | Value |
|---|---|
| **ID** | `H-61` |
| **Domain** | Harness / QA |
| **Category / Title** | Retail Oracle — `dismiss_modal` Injects Retail-Only Clicks into Gameplay (`s_quest_stages`) |
| **Status** | ~~**FIXED in `1f699d1`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w10, re-checked: R#2136 `input.log` has mouse `-400,400` x3, move `320,-167`, click, move `0,-20`, click from frame 3558 (repeating), while `state.log` is mode 1 at 3441/3500/3558/3600/3688. `scenarios/save_checkpoints.json:21` sets `dismiss_modal` for `s_quest_stages` only; `retail_oracle.py:206-226` then injects 4 rounds of "move to corner + left-click" into Retail (input.log frames 3558–3688) while Retail is already in gameplay (mode 1 from 3441), turning the camera and swinging the weapon; viblivion never gets them. End-save yaw 213.41° vs 256.78°. Fix: drop `dismiss_modal` for this scenario, or only inject when a menu is open. **Fix (2026-12-08):** `dismiss_modal` removed from `s_quest_stages` in `save_checkpoints.json`. The Retail capture fingerprint now also records a hash of save checkpoints that change Retail input (mid-run saves, `dismiss_modal`, disabled end save), so editing them makes the golden stale; scenarios with only the plain end save keep their old fingerprint (test in `tests/test_golden_retry.py`). New golden pending. **Validated (build 53):** `R#2136`'s old fingerprint is stale; `V#2944` vs the new golden scored 96.05 (was 94.42).
