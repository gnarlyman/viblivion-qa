# Smooth turning drops out midair/jumping, on sloped corridors/detours, climb hops, and <600u combat ticks

- **Domain:** AI Play Issue (`viblivion-qa`)
- **Session:** `vanilla_new_knight_074` (`19,995` turns across `chapters/000001..000011` + `turns.tail.jsonl`)
- **Symptom:** Player camera looks smooth on flat open ground, but snaps on frame `0` whenever jumping/falling slightly, walking sloped indoor corridors/detours/slow approaches, climbing, or tracking enemies inside `600u` combat ticks.

## Empirical Breakdown
1. **Midair / slight falls (`self.aloft` in `Walker._pace`, `walker.py:361`):** `200 / 273` (`73.3%`) of remaining walk frame-0 snaps in the last 5 chapters (`455` turns `>= 2 deg` across session). `leaps.along()` jumps every `100` frames on open roads for Acrobatics/Speed, and downhill bumps/stairs briefly set `fall_time > 0`. Conflating flow `grace` (`6..18`) with `smooth=True` forced `smooth=False` every midair step.
2. **Tight corridors / stairs / detours / slow / edge_recent / submerged (`73 / 273`, `26.7%`):** Disabled `smooth=True` even for turns-in-place (`> 45 deg`, zero drift) and micro-ramps (`3-4` frames). Also `edges._LAST_INTERVENED_SEQ` keyed by `id(session)` could leak across reused Python object IDs.
3. **Climb hops (`climb.py:149, 224`):** `16 / 22` (`72.7%`) snapped (`_land` omitted `smooth=True`, `_hop` used `skills._mouse_lines`).
4. **Duel ticks `< 600u` (`duel.py:2410-2416` + 8 route-aim sites):** `1,346` single-frame snaps because smoothing only ran when `tick == FAR_TICK` (`>= 600u`, `< 25 deg`).

## Fix Plan
- Decouple `can_flow_grace` from `smooth=True` in `Walker._pace`, adding `tight` and `air` modes to `motor.walk_step`.
- Move `edges.last_intervened_seq` onto `world_memory(session).edge_backs[_SEQ_KEY]` (preserved across cache clears).
- Smooth `climb._land` (`smooth=True, air=True`) and `climb._hop` (`smooth_mouse_lines`).
- Add `duel._duel_mouse_lines` to spread combat tracking across `TICK=4` (`2` frames when `urgent_aim`) / `6` frames on `FAR_TICK` without changing `tick` length.

## Resolution (`#614`, `9610b916`)
- Merged: https://github.com/gnarlyman/viblivion-qa/pull/614 (`9610b916`)
- Verification: `ruff check src tests` clean; `pytest -q` (15 files: smooth turning, walker, edges, climb, arena/footing, architecture guard, move safety, walk world, and all duel suites): `715 passed in 12.22s`.
- Triggered safe checkpoint handover on `vanilla_new_knight_074` (`vibqa play handover vanilla_new_knight`); other five careers left untouched to pick up `#614` on next start.
