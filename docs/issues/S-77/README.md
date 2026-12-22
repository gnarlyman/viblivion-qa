# S-77: `TESFile::LoadTESInfo` & `TESDataHandler::ConstructObject` Unclamped `_alloca(GetChunkSize())` Stack Overflow & Unterminated String OOB Read

| Field | Value |
|---|---|
| **ID** | `S-77` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
1. **Unclamped `_alloca(GetChunkSize())` (`0xC00000FD`):** `TESFile::LoadTESInfo()` (`case 'MANC'` `:1213`, `case 'MANS'` `:1227`) and `TESDataHandler::ConstructObject()` (`GMST` `:1472`, `MGEF` `:1482`) pass 32-bit `GetChunkSize()` (extensible to 4 GiB via `'XXXX'`, or cumulative across loop iterations) directly to `_alloca()`, overflowing the 1 MB Windows thread stack even for `CNAM`/`SNAM` where `GetChunkData` only reads `0x200` bytes.
2. **Missing NUL-Termination (`0xC0000005`):** When `m_actualChunkSize <= maxSize` or `maxSize == 0`, `GetChunkData` does not append `'\0'`. `LoadTESInfo` `case 'TSAM'` (`:1241-1242`, `FormHeap_Allocate(length)`) and `_alloca` string buffers feed unterminated buffers into `BSStringT::Set` (`strlen`), `TESFile::GenIndexTable` (`_stricmp`), `GameSettingCollection::ReadSetting`, and `EffectSettingCollection::GetEffectSetting` (`strlen`).

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESFile.cpp:654`):** `BuildFileList` runs `LoadTESInfo()` on every `.esp`/`.esm` in `Data\`.
- **T1 (`src/TESShared/TESFile.cpp:1213`):** `'XXXX'` (`0x200000`) + `'CNAM'` invokes `_alloca(0x200000)` -> `0xC00000FD` stack overflow.
- **T2 (`src/TESShared/TESFile.cpp:1241-1242,489`):** 12-byte non-NUL `'MAST'` allocates 12 bytes on FormHeap and faults in `GenIndexTable()` `_stricmp` under `--guard-heap 1` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Test Variant A (`'XXXX'` `0x200000` + `'CNAM'` `.esp` in `Data\`) for `0xC00000FD` and Variant B (12-byte unterminated `'MAST'` `.esp` under `Oblivion64.exe --guard-heap 1`) for `0xC0000005`.

## Proposed Fix & Ripple Surface
- Replace `_alloca(GetChunkSize())` in `LoadTESInfo` (`MANC`/`MANS`) with fixed `char buf[0x201]` zeroed/terminated at `[min(size, 0x200)] = 0`; allocate `length + 1` with explicit `master[length] = 0` for `TSAM`; use heap or capped stack buffers with `+ 1` NUL termination in `ConstructObject` (`GMST`/`MGEF`) and sibling `GetChunkData(..., 0)` string loaders.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-04` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
