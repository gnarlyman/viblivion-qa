# ~~AI-255: Travel to a loose item behind a wall reports `arrived`~~

_Formerly H-451._

**Classification:** Harness / QA Runner & Scripts / AI play navigation.
**Status:** ~~Fixed in harness (uncommitted, 2026-12-18).~~

## What happened

Haiku session `20261218_081705_6416` (v16s, build 135) stopped as `stalled` at turn 583, in the Chorrol Fighters Guild basement (cell `0001C93F`). It wanted the basement Repair Hammer for Armorer practice:

- The survey listed the hammer 40-87 units away. It was not in the shim's `nearby` list, so `vision.approach` fell back to a plain position `skills.travel`.
- `travel` ends `arrived` once the straight-line xy distance is within `ARRIVE_DIST` (110). Six `travel option 0` calls in a row returned `arrived` with `steps: 0`.
- The model then nudged with short `move` and `look` turns. The last frame (`frames/t3089.png`) shows a wooden beam and stone wall under the crosshair. The same-action stall check ended the session.

## Fix

`vision.approach` (`src/vibqa/play/vision.py`) now handles travel to a loose item's own position (no door leg). The item is any `P.ITEM_TYPES` record, whether live or a world-data placement. If travel ends `arrived` but the item is still not in `nearby`, the outcome is now `not_reachable_here`. Its hint says the item is behind a wall or in another room, or someone already took it, and that walking closer here will not reach it. Places, furniture and items the game lists as nearby are unchanged.

The first version checked `not hit["static"]`. The hammer came from `world.search` (ESM placement, `static: true`), so v16t (`20261218_093406_4b7f`) hit the same loop. It returned `arrived` with 0 steps six times and stalled at turn 25. The check now keys on the record type instead.

Test: `tests/test_play_vision.py::test_loose_item_behind_a_wall_is_not_reported_as_arrived`.

## Verified live

Haiku v16u (`20261218_094009_7f89`, same start node `20261218_081705_6416_t03416`). Travel to the hammer returned `not_reachable_here` at records 59 and 139, with the hint. The model surveyed a path, found none, and switched to the Heavy Armor skill book. Then it talked to Modryn Oreyn and advanced Unfinished Business, without stalling.
