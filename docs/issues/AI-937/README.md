# {ID} · Corridor and staircase 180-degree turnaround loops in dry interior cells

**Class:** AI Play / nav. **Fixed by #236 (`c847605c`).**

## Seen
`batch1_neutral_132` (Veyra, Build #407, Xedilian). Repeated 180-degree reversals along simple corridor stairs (`seq=4863..4865`, `4867..4892`, `4682..4698`, `4731..4742`, `4745..4776`) while walking to targets.

## Root causes
1. **Dry interior `CELL` sentinel `XCLW` corrupting `solid.Surfaces`/`_Net`:** All 3 Xedilian cells (`0x0001033A`, `0x00010341`, `0x0001036C`) have `DATA & 0x02 == 0` (no water) with sentinel `XCLW = -2147483648.0`. Across `Oblivion.esm` + active DLCs, 171 dry interior cells carried sentinel/stale `XCLW` values. `footing._afloat` passed that into `solid.Surfaces`, overflowing `_Net`'s `column * 1e6 + z` sort key and producing bogus ceiling/abyss paths.
2. **High-speed (`HOLD_RUN=1`) overshoot-reversal loops:** `motor.waypoint_passed` lacked straight-corridor pass-through tolerance when `dz > 90`; `Walker._pace` ran full speed into tight waypoints; `climb.step_ahead` fired on descending stairs (`pos[2] - was[2] < 8.0`); `climb._land` turned 180 degrees back toward `top` after straight hops overshot it; `footing._reach` sprinted inside `90u` while computing walk-speed frame counts.

## Fix (#236, `c847605c`)
- `src/vibqa/play/world.py` (`_VERSION = 42`): require `CELL` `DATA` bit `0x02` (`Has Water`) and finite `|water| < 5e5`.
- `src/vibqa/play/solid.py`: clamp `Surfaces` `afloat` outside `_APART / 2` to `-np.inf`.
- `src/vibqa/play/nav/motor.py`, `src/vibqa/play/nav/walker.py`: gentle corridor pass-through (`cos_turn >= 0.5`) and walk-pace slowdown within `105u` of tight waypoints.
- `src/vibqa/play/climb.py`: flat, forward guard in `step_ahead` and skip backward settle walks past `top` in `_land` for straight jumps (`side is None` in `climb.up` and `climb.onto`).
- `src/vibqa/play/footing.py`: walk (`run=down or far > 90.0`) inside `90u` in `_reach`.

## Verification
- Pre-warmed `esm_world_917afa6b9c0c89d624ebd913_v42.json.gz` (`11,666,034` B) and `walks_917afa6b9c0c89d624ebd913_v2_42_4_5_2_4.npz` (`2,394,958` B).
- All 3 Xedilian cells now return `water() = None`.
- `ruff` clean, `554` pytest passed, `vibqa play replay-gate` `32/32 + 4/4` controls.
