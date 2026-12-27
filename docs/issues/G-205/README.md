# G-205: Crash when the local map is drawn while the render thread works on the same scene

| Field | Value |
| --- | --- |
| **ID** | `G-205` |
| **Found by** | Scenario `s_mod_c_minimap_1080p` (MiniMap - Reboot), `V#14598`, 2026-12-25 15:50 (local time) |
| **Domain** | Game Issue (`viblivion`) / Rendering, map menu |
| **Build** | 368, `e84740fb87b3390d28dff08ac8a088111b85ac37` |
| **Fix** | [gnarlyman/viblivion#86](https://github.com/gnarlyman/viblivion/pull/86) with #74 (the PR stays open until it goes upstream) |
| **Status** | **FIXED.** Clean on build 374 (`V#14852`, `V#14853`). All four added calls of #86 are in the source of build 385 too, no run of the scenario there yet. |

Access violation (`0xC0000005`) at `Oblivion64.exe+0x58b1b4`, on entering a building:

```text
NiTArray<NiPointer<NiAVObject>>::Compact  NiNode.cpp:138
Tile::ReClipChildren                      Tile.cpp:801
Tile::UpdateTile                          Tile.cpp:4090
```

**Cause:** the main thread changed the scene for the map picture without waiting for the render thread. `RenderThreadTouch(RT_TOUCH_GENERAL)` was missing in `MapMenu::CreateLocalMap`, `MapMenu::UpdateWorldMap` and both `TESObjectCELL::Take*LocalMapPicture`.

**More:** section 2.2 of `docs/reports/mod_parity_physics_and_native_conflicts_2026-12-25.md`.

**Dump:** `F:\ViblivionQA\dumps\kept\vib_run_14598`
