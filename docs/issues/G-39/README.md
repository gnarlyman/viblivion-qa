# ~~G-39: Rendering — Grass Density/Type Differs Near Shores and at OldBridge (`s_cell_tour`, `s_wave3_underwater_stealth_mounted`)~~

| Field | Value |
|---|---|
| **ID** | `G-39` |
| **Domain** | Game Issue (candidate) |
| **Category / Title** | Rendering — Grass Density/Type Differs Near Shores and at OldBridge (`s_cell_tour`, `s_wave3_underwater_stealth_mounted`) |
| **Status** | ~~**MERGED ON `main` (PR #82 (`8a476f2`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w6: OldBridgeExterior `f2550`–`f2680`: Retail dense short grass with red flowers, viblivion (V#2070, V#2196, V#2679; builds 16 and 37) ferns and sparse grass, fern positions varying per run. Worker w3: wave3 phase 3 `f07017`–`f07247`, Retail bare dirt at the waterline, viblivion dense grass to the waterline (V#2830, V#2808, V#2169). w3 disassembled Retail `CreateGrass` (`0x004EA8A0`) and its water test matches `TESTerrainLODManager.cpp:1276-1301`, so not that test. Candidates: `TESObjectLAND::CalculateGrasParams` grass-type order/cap (`TESLand.cpp:1184-1316`), ini `[Grass]` values, Retail grass streaming under `sched`. Same family as H-47(b). **More evidence (worker w26):** `s_console_world_cmds`, crest left of the boulder at `WeyeExterior`: green-pixel count at f1603 is 3179 on Retail and 2830–2838 on every viblivion run from build 16 to 53 (`workers\w26\cw_grass.png`). Simple repro spot: `coc WeyeExterior`, default facing. **Update:** root cause traced as G-73 (grass block placed at the vertex +256, not centred on it).
