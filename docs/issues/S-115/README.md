## Classification
- **Domain:** Game Issue — Vanilla Terrain LOD / `GridCellArray` null-pointer dereference (`PB-012`: `RAW_PTR_LIFETIME`)
- **Severity:** MEDIUM
- **Upstream PR Relation:** NONE (distinct from S-44)

## Root Cause
`GridCellArray::Get(x, y)` (`GridCell.cpp:83-86`) returns `&pGridCellA[iDimension * aiX + aiY]`, which is always non-null; unoccupied grid slots are represented by `pgridcell->pCell == nullptr`. In `src/TESShared/TES.cpp:766-781`, `TES::UpdateCellLOD()` checks `if (pgridcell)` and immediately calls `pgridcell->pCell->GetLand()` without checking `pgridcell->pCell`. At the Main Menu (`Main.cpp:5044`, default empty `sStartingCell`), `tes->pWorldSpace` is `Tamriel`, `tes->GetInterior()` is `nullptr`, and all `pGridCellA` slots have `pCell == nullptr`. Toggling Distant Land via Video Options or console `tll` invokes `UpdateLODTerrain` -> `SelectMeshes` -> `tes->UpdateCellLOD()`, dereferencing `nullptr` at `TES.cpp:775`.

## Standalone Reproduction (`Oblivion64.exe`)
1. Launch `Oblivion64.exe` to the Main Menu (no save or mod needed).
2. Open console (`~`) and run `tll` twice (or toggle Video Options -> Distant Land off and back on).
3. Observe `0xC0000005` (`STATUS_ACCESS_VIOLATION`) at `src/TESShared/TES.cpp:775`.

## Ripple Targets
- `src/TESShared/TES.cpp:766-781` (`TES::UpdateCellLOD`)

- **Audit Unit / Packet:** `AU-1B-4-1` / `PKT-w71b41-07` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
- **Status:** **OPEN_REPRO_DEFERRED** — 1 attempt (`vib_run_6`, `s_startup_main_menu`, `exit=0`): `tll` twice did not reach `TQLS_LOADED`/`TQLS_TOBEFREED` in `TESTerrainLODQuad::SelectMeshes:537`.
