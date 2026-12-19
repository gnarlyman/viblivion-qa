# AI-254: Checkpoints saved while the player is jumping or moving

_Formerly H-449._

**Classification:** Harness / QA Runner & Scripts / AI play checkpoints.
**Status:** Open, low impact.

Found by the AI-play save audit (2026-12-18).

- **16 nodes** have a `node.json` position more than 32 units from the position stored in the save, and 8 of those are more than 64 units off.
- **187 more** differ by 8-32 units, mostly a vertical 8.7.

## Examples

- `20261218_043247_7fb8_t00921`: jumps at turns 919 and 920, then a harness save at 921. The save is 71.7 units higher.
- `L5_terra_20_t00414`: falling after an unstuck step, 67 units.
- `20261216_203801_63bf_t00213`: moving and dropping in the Imperial Prison, 154 units.

## Cause

- `why_not_quiet` (`src/vibqa/play/checkpoints.py`) doesn't test for airborne or moving.
- `commit()` records the position after the save wait, not when the save was taken.

## Impact

Reloads are unaffected: the reload check compares against the position stored in the save. Saves taken mid-air may still resume the player mid-fall.
