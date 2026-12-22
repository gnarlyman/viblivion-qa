# S-ISSUE: `PlayerCharacter::PositionPlayer` null `apCell` dereference at entry (`:10639`) and post-`GetCellFromCellCoord` (`:10716`)

- **Classification:** Game Issue — Engine / `PlayerCharacter` Null-Pointer Dereference (`PB-012` / `RAW_PTR_LIFETIME`)
- **Severity:** HIGH | **PR Relation:** NONE

## Root Cause
1. `PlayerCharacter.cpp:10639` unconditionally calls `apCell->GetWorldSpace()` before five `if (apCell)` guards (`:10670+`), crashing if nullable-cell callers (`Main.cpp:2989`, `PlayerCharacter.cpp:8225`) pass `nullptr`.
2. `PlayerCharacter.cpp:10702-10703` streams exterior cells around `aPos` via `tes->LeaveInterior(&aPos)` (after optional `ClearAllCells`), then re-queries `apCell = ptargetworld->GetCellFromCellCoord(iparamcellx, iparamcelly)` using the original `apCell` coordinates rather than `aPos`. When `(iparamcellx, iparamcelly)` is not loaded in `pCellMap`, `GetCellFromCellCoord` (`TESWorldSpace.cpp:1759`) returns `nullptr`, and `:10716` `apCell->AddReference(this)` faults with `0xC0000005`.

## Standalone Repro (`Oblivion64.exe`, zero `.esp`)
1. Start `Oblivion64.exe` -> New Game (interior `ImperialDungeon01`) or exterior cell in a different worldspace.
2. Open console and run `player.PositionCell 200000 200000 0 0 <NamedExteriorCellEditorID>` where the target exterior cell's `(DataX, DataY)` is outside the 5x5 grid around `(200000, 200000)` (`(48, 48)`) and not resident in `pCellMap`.
3. Observe `0xC0000005` at `PlayerCharacter.cpp:10716`.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3b-05` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
