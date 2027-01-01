# Reuse cached Surfaces heightmap in footing.ahead to eliminate 350-450 ms waypoint walk stutters

## Classification
**Harness / QA Issue (`viblivion-qa`)**

## Evidence (`vanilla_new_knight_056`)
- `footing.ahead()` (called every step from `Walker.advance`) invokes `_surfaces(session, {**obs, "pos": middle}, far * share / 2 + ROOM, keep=False)` at each new pathgrid waypoint (`~36` steps / `450-650` units).
- Because `keep=False` bypasses `world_memory(session).ground_map`, Python re-rasterizes 3D NIF + terrain heightmaps (`350-450 ms`, `gap_frames = 21..27 > kFlowGrace = 6` in `vib_sdl2_shim.cpp:4352`), causing the shim to release carried `W + Shift` keys and dead-stop at every waypoint.

## Planned Fix
- In `src/vibqa/play/footing.py:ahead()`, check whether `world_memory(session).ground_map` already covers `(middle, need)` for the same space/cell, lava level, and Z band (`abs(dz) < 500.0`). Reuse it directly when covered; otherwise build with `max(REACH[0], need)` and `keep=True` so one `1000`-unit `Surfaces` map covers consecutive waypoints.
