# H-158: Grass Placement Differs Retail vs viblivion and Between viblivion Runs

| Field | Value |
|---|---|
| **ID** | `H-158` |
| **Domain** | Non-Issue (game) / Harness limitation, G-43 family |
| **Category / Title** | Grass Placement Differs Retail vs viblivion and Between viblivion Runs |
| **Status** | **OPEN — script mitigation proposed** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Measured: `s_door_exit` f1693–f1893 no grass on Retail, dense grass on viblivion (extends H-47(b); same in both passes, 84.59 / 84.58); Weye rock grass strip ~300–2,900 px per shot in `s_actor_script_cmds` and `s_script_actor_queries`; `s_world_weather_cmds` f9479/f9064 fern clumps on Retail only, and f9992 differs in all three runs (Retail–viblivion 5.67, V5591–V5651 5.54), which is why its passes differ (96.94 / 97.11). From code: `TESTerrainLODManager::CreateGrass` (`TESTerrainLODManager.cpp:1204-1345`) places and jitters each blade with the global CRT `rand()` on the main thread (`GlobalFunc.cpp:1120-1128`, `:1303-1313`); only colour and angle are reseeded per blade (`SkyShaderProperty.cpp:137`); which chunks get built depends on camera position/direction when the update fires (`PlayerCharacter.cpp:10902-10904`; culling `TESTerrainLODManager.cpp:748-780`). No game fix expected; mitigation: `tg` (grass off) before grass-facing shots (`s_world_weather_cmds` diff ~+1.3 headline). **Addendum (2026-12-08):** `s_world_weather_cmds` now types `tg` after the re-pinned `fw` (9921) before the 9992 shot. f9992 63–67 → 99.87 / 99.74; headline 96.94 / 97.11 → 98.54 / 98.65 (R#5801 vs V#5829, V#5838). Grass stays off to the end. `s_door_exit` f1693–f1893 still have grass; next step: `tg` after its load. **`s_door_exit` fixed (2026-12-08):** `tg` typed in a new console block after the exterior load (open 1270, text 1294, Enter 1320, close 1332); later events +60, exit 1860. f1693–f1893 (now f1753–f1953) 84.6–94.0 → 98.8–99.7; headline 97.32 / 97.32 → **99.60 / 99.42** (R#6011 vs V#6026, V#6036). No grass on either engine, and the stray "Weye" label is gone. `tg` typed in the interior before the door does nothing (no console output, grass still drawn; R#5974 / V#5988): type it after reaching the exterior.
