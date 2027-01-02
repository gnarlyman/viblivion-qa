# Shivering Isles overland straight-line walk (`vanilla_new_knight_074`)

- **Domain:** AI Play Issue (`viblivion-qa`)
- **Session:** `vanilla_new_knight_074` (`mt=84..102`, `seq=5154..6389`, `2027-01-02T17:14-17:18Z`)
- **Symptom:** After leaving Bliss (`City Gate to New Sheoth`, `mt=82`) into Realm of Sheogorath (`SEWorld` `0x00009F18`) heading ~69,000 units SW to Xedilian (`[12632, -35778, 680]`), Mograsha walked in a straight line off a ~2,900u cliff (`HP: 407 -> 145.2`) and stayed off-grid for several minutes before crossing back near the road at `seq=6390`.

## Root Causes
1. **Upland pond `in_a_lake()` false positive (`src/vibqa/play/nav/near.py`):** While swimming in a mountain pond (`0x0000D2D5` / `0x0000D2D1`, water level `3000.0`, `z=2897.5`), `in_a_lake()` compared Xedilian's elevation (`680.0`) against the current cell's water (`3000.0 + 60.0`) instead of the goal cell square's water (`0.0` at `(3, -9)`), discarding the connected 204-node `SEWorld` road route and returning `Near([])`.
2. **`ground` hardcoded to Tamriel `0x3C` + missing off-grid road rejoin (`src/vibqa/play/ground.py`, `src/vibqa/play/nav/near.py`):** `_over_land()` skipped `SEWorld` (`0x00009F18`) despite `session.ground` already caching all 4,021 `SEWorld` `LAND` cells, and had no short terrain ramp (`_to_paths`) back onto roads `900..3500u` away.
3. **Empty-`points` `footing.ahead()` bypass (`src/vibqa/play/nav/walker.py`):** `Walker.points` excludes `self.goal`, so when `self.points == []`, `Walker.advance()` called `footing.ahead(..., [])`, skipping proactive `solid.surfaces` obstacle avoidance until colliding and grinding to a halt.

## Fix Plan
- Add `SHIVERING_ISLES = 0x9F18` and `WORLDS = frozenset({WORLD, SHIVERING_ISLES})` in `ground.py`.
- Check goal-square `water_at` and intervening dry-land `ground.height` in `near.in_a_lake`.
- Use `ground.WORLDS` and add `_to_paths` (`<= 3500u`) in `near._over_land`.
- Pass `_ahead_targets(pos, self.points, self.goal)` to `footing.ahead` in `Walker.advance`.

## Resolution (`#610`, `2e9835ea`)
- Merged: https://github.com/gnarlyman/viblivion-qa/pull/610 (`2e9835ea`)
- Verification: `ruff check src tests` clean; `pytest -q` 287 passed, 4 skipped (11 targeted files including `test_play_architecture_guard` and `test_play_move_safety`).
- Cached `SEWorld` replay on Mograsha's recorded positions to Xedilian `[12632, -35778, 680]`:
  - `seq=5154` (`0x0000D2D5`, pond water `3000.0`): `in_a_lake=False`, `201` road waypoints (`26.7 ms`)
  - `seq=5223` (`0x0000D2D1`, pond water `3000.0`): `in_a_lake=False`, `201` road waypoints (`20.1 ms`)
  - `mt=99` (`0x0000D297`, `987u` off-grid): `in_a_lake=False`, `193` waypoints (`6` heightfield ramp + `187` road nodes; `_to_paths` `23.6 ms` cold / `15.3 ms` warm, full `near.path` `14.9-16.1 ms` warm)
- Live running sessions left untouched; careers pick up `#610` on next start.
