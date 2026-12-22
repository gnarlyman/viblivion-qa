# S-101: `TESObjectCELL::GetSaveSize` / `SaveGame` Asymmetry (`CHANGE_CELL_FULLNAME` `UInt8` Truncation & Null `pCellGrid` Deref)

| Field | Value |
|---|---|
| **ID** | `S-101` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-003` (`SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-180`](../G-180/README.md)** (confirmed binary `.ess` `CELL` truncation `b'\x04AAAA'` + 256 B tail in `vib_run_13850`, Build `#355`, `s101_cell_fullname.ess`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESObjectCELL::GetSaveSize` and `TESObjectCELL::SaveGame` (`src/TESShared/TESObjectCELL.cpp:1741-1804`) violate save/load quartet symmetry in two reachable ways:
1. **`CHANGE_CELL_FULLNAME` byte-count drift & `.ess` heap leak:** `GetSaveSize` (`:1754-1758`) adds `1 + strlen(GetFullName())`, whereas `SaveGame` (`:1785-1792`) truncates `UInt8 clength = strlen(pfullname)` and writes `1 + clength` bytes. Because vanilla `Script::SetCellFullNameFunction` (`src/TESShared/TESScriptFunctions.cpp:7299-7310`) accepts `char pMessage[0x200]` (up to 511 bytes, and OBSE `SetNameEx` is unbounded), any cell name of `256..511` bytes leaves `m_pBuffer` `256` bytes short of `buffer + isize`, tripping `SaveGame() call did not properly fill buffer.` (`src/TESShared/TESSaveLoadGame.cpp:1031`), writing 256 bytes of uninitialized heap memory into `.ess`, truncating the saved name modulo 256, and leaving 256 unconsumed trailing bytes in the cell record.
2. **`CHANGE_CELL_PATHGRID_MODIFIED` null `pCellGrid` crash:** `TESPathGrid::EnableLinkedPoints` (`src/TESShared/TESPathGrid.cpp:912`) sets `CHANGE_CELL_PATHGRID_MODIFIED` (`0x1000000`), while `TESObjectCELL::UnLoadAllTempData` (`:1695-1696`) and `TESObjectCELL::LoadGame` (`:2314-2318`) delete `pCellGrid` and leave `pCellGrid = 0`. Unlike `TESObjectCELL::Revert` (`:1823`, which guards `&& pCellGrid`), `GetSaveSize` (`:1762`) and `SaveGame` (`:1802`) unconditionally dereference `pCellGrid`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESScriptFunctions.cpp:7299-7310`):** `SetCellFullName` sets a 260-byte cell name and `CHANGE_CELL_FULLNAME`.
- **T1 (`src/TESShared/TESObjectCELL.cpp:1754-1758`):** `GetSaveSize` reserves `1 + 260 = 261` bytes for `CHANGE_CELL_FULLNAME`.
- **T2 (`src/TESShared/TESObjectCELL.cpp:1788-1791`):** `SaveGame` computes `UInt8 clength = 4` and writes only `5` bytes.
- **T3 (`src/TESShared/TESSaveLoadGame.cpp:1030-1033`):** `SaveGame` trips the buffer-fill assert and writes 256 uninitialized heap bytes into `.ess`.
- **T4 (`src/TESShared/TESObjectCELL.cpp:2314-2318` -> `:1762`):** On an unloaded cell with `CHANGE_CELL_PATHGRID_MODIFIED` (`pCellGrid == 0`) re-dirtied by another cell change, `save` calls `pCellGrid->GetSaveSize()` on `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe` with `--guard-heap 1`, set a 260-char cell name via `SetCellFullName Anvil "<260-'A' string>"` (`@repro` or 1-script `.esp`), and run `save s_cell_fullname_desync`.
2. Verify `SaveGame() call did not properly fill buffer.` and inspect `s_cell_fullname_desync.ess` via `savescan`.
3. Also disable a pathgrid-linked ref, unload the cell (`coc` + `pcb`), re-dirty the unloaded cell via `SetCellFullName`, and `save` to confirm the `0xC0000005` null deref at `TESObjectCELL.cpp:1762`.

## Proposed Fix & Ripple Surface
- Clamp serialized `CHANGE_CELL_FULLNAME` length identically in both `GetSaveSize` and `SaveGame` (`std::min<size_t>(strlen(pfullname), 0xFF)`), and audit all sibling `TESFullName` `GetSaveSize`/`SaveGame` pairs (`TESActorBase`, `TESForm`).
- Guard `pCellGrid` in `TESObjectCELL::GetSaveSize` / `SaveGame` and preserve/clear `CHANGE_CELL_PATHGRID_MODIFIED` consistently across `UnLoadAllTempData` and `LoadGame` (`TESObjectCELL.cpp:2309-2319`).

- **Audit Unit / Packet:** `AU-1B-3` / `PKT-au1b3-03` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
