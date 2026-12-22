# S-79: `TESDataHandler::GetExtCellDataFromFileByEditorID` Double-Remaps `WRLD` FormID and Overflows `GetChunkSize() + 1`

| Field | Value |
|---|---|
| **ID** | `S-79` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-006`, `PB-004` (`MOD_LIMITS`, `BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESDataHandler::GetExtCellDataFromFileByEditorID` (`src/TESShared/TESDataHandler.cpp:3984-4058`) has two defects:
1. **Double-remap of `WRLD` FormID (`:4024-4029`, addressed in open PR `#71`):** `TESFile::ReadFormHeader` (`src/TESShared/TESFile.cpp:800-835`) already remaps `m_currentform.iFormID` bits 31..24 from local master index to resolved global compile index. `GetExtCellDataFromFileByEditorID` passes `(iformID >> 24) + 1` back into `pfile->GetIndexFile(...)`, misinterpreting the global compile index as a 1-based local master slot and breaking `coc <ExteriorCellEdid>` / `sStartingCell` for exterior cells in mod-added worldspaces.
2. **32-bit `GetChunkSize() + 1` wraparound & unchecked allocation (`:4036-4039`, still present in PR `#71`):** `UInt32 uiSize = pfile->GetChunkSize() + 1` wraps `0xFFFFFFFF` (`'XXXX'` extended `EDID`) to `0`, passes an unchecked `g_formHeap.AllocateMemory(uiSize, 1)` return value to `memset`, and calls `pfile->GetChunkData(pfileID, 0)` into a 0-byte buffer.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/PlayerCharacter.cpp:6683`):** `coc AuditExtCell` calls `GetExtCellDataFromFileByEditorID` with `[00: Oblivion.esm, 01: Dummy.esp, 02: CustomWorld.esm, 03: Patch.esp]`.
- **T1 (`src/TESShared/TESFile.cpp:803-820`):** `ReadFormHeader` remaps `Patch.esp`'s `WRLD` `0x01001000` -> `0x02001000`.
- **T2 (`src/TESShared/TESDataHandler.cpp:4025-4029`):** `pfile->GetIndexFile(3)` returns `nullptr`, falls back to `Patch.esp` (`0x03`), and looks up `0x03001000` (`nullptr`), failing `coc`.
- **T3 (`src/TESShared/TESDataHandler.cpp:4036-4039`):** On an `'XXXX'`=`0xFFFFFFFF` `EDID` subrecord, `uiSize` wraps to `0` and `GetChunkData(pfileID, 0)` overflows the 0-byte heap allocation.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe` with the 4-plugin load order (`01: Dummy.esp`, `02: CustomWorld.esm`, `03: Patch.esp`) and execute `coc AuditExtCell` (`@repro`), comparing against control without `Dummy.esp`.
- Launch `Oblivion64.exe --guard-heap 1` with a minimal `.esp` containing `'XXXX'`=`0xFFFFFFFF` + `'EDID'` in a `WRLD` `CELL` and execute `coc TriggerUnloadedScan` to observe deterministic `0xC0000005` page-heap fault.

## Proposed Fix & Ripple Surface
- Use `pFORM->iFormID` directly without re-indexing `GetIndexFile` (as in PR `#71`), and guard `GetChunkSize()` against `0xFFFFFFFF` / unrealistic `EDID` lengths (`chunkSize < MAX_PATH` or `uint64_t` overflow check + null-check `pfileID` and pass bounded buffer size to `GetChunkData`).
- Audit sibling raw-file `iFormID` readers and `Main.cpp:5070, 5922` (`sStartingCell`) callers.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-06` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
