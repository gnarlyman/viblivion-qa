# S-57: `TESSaveLoadGame::LoadGame` Calls `pFile->Seek` Instead of `pNewFile->Seek` on `!InitObject`

| Field | Value |
|---|---|
| **ID** | `S-57` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `TESSaveLoadGame::LoadGame(BSFile* pFile, const char* apFileName, bool abLogStats)`, `PrepForLoadSave(pFile, apFileName, ACTION_LOAD)` (`src/TESShared/TESSaveLoadGame.cpp:1347, 2590-2597`) allocates and opens a separate `BSFile* pNewFile`, leaving `pFile` either `nullptr` (`Quickload`, console `load`, OBSE `LoadGameEx`) or an unopened `SaveGameFile*` (`LoadgameMenu`, `MainMenu`). When resetting a non-created (`< 0xFF000000`) form causes `InitObject(pform, iresetobject, true)` to delete `pform` and return `false`, line 1768 calls `pFile->Seek(header.iSize, NiFile::ms_iSeekCur)` instead of `pNewFile->Seek(...)`, faulting with `0xC0000005` when `pFile == nullptr` or failing to advance `pNewFile` past `header.iSize` payload bytes when `pFile != nullptr` (while `continue` also skips `m_cCurrentVersion = m_cMinorVersion` at `:1827`).

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESSaveLoadGame.cpp:2209` / `src/TESShared/TESScriptFunctions.cpp:1006`):** `Quickload` or console `load` calls `LoadGame(0, name, false)` with `pFile == nullptr`.
- **T1 (`src/TESShared/TESSaveLoadGame.cpp:1347, 2590-2597`):** `PrepForLoadSave` opens and returns `pNewFile`; `pFile` stays `nullptr`.
- **T2 (`src/TESShared/TESSaveLoadGame.cpp:1740-1765`):** A non-`0xFF` `MobileObject` with low-12-bit `curFlags` cleared by `header.iFlags` enters `ResetObject` -> `InitItem` -> `InitObject(pform, iresetobject, true)`.
- **T3 (`src/TESShared/TESSaveLoadGame.cpp:5457-5461`, `src/Oblivion/Magic/MagicProjectile.cpp:95-100`):** `InitObject` creates a `LowProcess` and calls `ChangeProcessLevel()`, which deletes `this` and returns `false`.
- **T4 (`src/TESShared/TESSaveLoadGame.cpp:1768`):** `pFile->Seek(header.iSize, NiFile::ms_iSeekCur)` dereferences `nullptr` (`0xC0000005`) or seeks the unopened menu `SaveGameFile*` and desynchronizes `pNewFile`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` placing a non-`0xFF` `MagicProjectile` (`0x01000800`) in an unloaded interior cell.
- **Steps:** `coc TestingHall` -> `prid 01000800` -> `setpos z 10` -> `save base_proj` -> `setscale 1.25` -> `pcb` -> `load base_proj`.
- **Oracle:** Confirm `0xC0000005` at `TESSaveLoadGame.cpp:1768` after `InitObject deleted form 01000800` warning (vs clean completion if falsified).

## Proposed Fix & Ripple Surface
- Replace `pFile->Seek(header.iSize, NiFile::ms_iSeekCur)` at `TESSaveLoadGame.cpp:1768` with `pNewFile->Seek(header.iSize, NiFile::ms_iSeekCur)` and restore `m_cCurrentVersion = m_cMinorVersion` before `continue`.
- Check sibling skip branches in `LoadGame` (`:1478, :1607, :1674, :1730`) and `!InitObject` handling in `RevertCurrentChanges` (`:6456+`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1a-01` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
