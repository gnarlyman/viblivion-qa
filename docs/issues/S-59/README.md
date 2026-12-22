# S-59: `TESSaveLoadGame::SaveGame` & `UnloadForm` `UInt16` Size Addition Wraparound (~64 KB Heap Overflow)

| Field | Value |
|---|---|
| **ID** | `S-59` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In both `TESSaveLoadGame::SaveGame` (`src/TESShared/TESSaveLoadGame.cpp:1018-1033`) and `TESSaveLoadGame::UnloadForm` (`:5873-5908`), `pform->GetSaveSize(flags)` and `GetInitialDataSaveSize(pform, flags)` (up to `0x2C` = 44 bytes) are summed in `UInt16` precision without overflow checks. Even when `pform->GetSaveSize(flags)` returns a valid, unwrapped `UInt16` in `[65492..65535]` (distinct from `S-1`), adding `GetInitialDataSaveSize` wraps `isize` modulo 65,536 to `[0..43]`, causing `CreateBuffer` to allocate a `1..47`-byte heap block into which `SaveInitialData` + `pform->SaveGame` immediately overwrite ~64 KB of heap memory (or silently drop the entire record when `isize == 0` in `SaveGame`).

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESSaveLoadGame.cpp:3284-3288`):** Spawned (`flags & 2`, `+0x24`) or moved (`flags & 0x8000000C`, `+0x2C`) container/actor reaches unwrapped `GetSaveSize(flags) == 0xFFE6` (65,510 bytes).
- **T1 (`src/TESShared/TESSaveLoadGame.cpp:1018-1019` / `5873-5874`):** `UInt16 isize = 0xFFE6; isize += 0x24;` wraps to `0x000A` (10 bytes).
- **T2 (`src/TESShared/TESSaveLoadGame.cpp:1027` / `5902`):** `CreateBuffer(10)` (or `CreateBuffer(14)` in `UnloadForm`) allocates a 10/14-byte heap slab.
- **T3 (`src/TESShared/TESSaveLoadGame.cpp:1028-1029, 540-546`):** `SaveInitialData` + `pform->SaveGame` write 65,546 bytes into the 10-byte slab (`0xC0000005` under `--guard-heap 1`) and write truncated `isize` to `.ess`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + `@repro` batch / minimal `.esp` populating a `PlaceAtMe` chest to `GetSaveSize` in `[65500..65535]`.
- **Steps:** `coc TestingHall` -> `player.placeatme <ChestID> 1` -> populate chest into `[65500..65535]` byte range -> `save wrap_overflow` (and `coc AnvilBay` + `pcb` for `UnloadForm`).
- **Oracle:** Confirm `0xC0000005` page-heap overflow in `TESSaveLoadGame::SaveGameData` (vs clean overflow guard / no OOB write if falsified).

## Proposed Fix & Ripple Surface
- Widen `isize` computation in `TESSaveLoadGame::SaveGame` (`:1018-1033`) and `UnloadForm` (`:5873-5908`) to `UInt32`, guard `> 0xFFFF` cleanly (or support widened buffer headers in `UnloadForm` + `ReportSaveLimit` / versioned extension in `SaveGame`), and enforce slab-end bounds in `CreateBuffer` / `SaveGameData` (`:540-546`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1a-03` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Merged Packet:** Consolidated with `PKT-au1a1b-01` (`UnloadForm:5873` + `SaveGame:1018` `UInt16 isize += GetInitialDataSaveSize` wraparound; both sites share the same root cause).
