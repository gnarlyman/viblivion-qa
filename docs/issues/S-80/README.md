# S-80: `TESFile::NextGroup`, `GetNextForm`, and `NextChunk` Unsigned 32-Bit Offset Wraparound Infinite Loop

| Field | Value |
|---|---|
| **ID** | `S-80` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-178`](../G-178/README.md)** (confirmed startup hang in `vib_run_13851`, Build `#355`, 77-byte `W6S80ZeroGrup.esm`, `frames_run=0`, `35.82 s` timeout) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
With `BS_ASSERT_LINE` compiled out (`((void)0)` in `src/BSShared/BSAssert.h:20`), three `TESFile` stream-advance routines perform unchecked 32-bit unsigned length arithmetic on plugin headers:
1. `TESFile::NextGroup` (`src/TESShared/TESFile.cpp:1469`) executes `m_currentform.length -= 0x14` without checking `length >= 0x14`; for `length == 0`, it wraps to `0xFFFFFFEC`, and `GetNextForm` (`:758`) adds `0xFFFFFFEC + 0x14 == 0`, re-seeking to the same `GRUP` forever.
2. `TESFile::GetNextForm` (`src/TESShared/TESFile.cpp:758`) wraps `m_fileoffset += m_currentform.length + 0x14` to `+ 0` (or backwards) when `length >= 0xFFFFFFEC`.
3. `TESFile::NextChunk` (`src/TESShared/TESFile.cpp:1384`) wraps `m_formoffset += m_actualChunkSize + 6` to `+ 0` (or backwards) when `'XXXX'` sets `m_actualChunkSize >= 0xFFFFFFFA`, hanging `LoadTESInfo` at startup even on disabled `.esp` files in `Data/`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESDataHandler.cpp:641-647`):** `ConstructObjectList` hits a skipped `GRUP` (`groupType = 9`, `length = 0`) and calls `file->NextGroup()`.
- **T1 (`src/TESShared/TESFile.cpp:1468-1470`):** `NextGroup()` sets `form = 0`, wraps `length = 0xFFFFFFEC`, and calls `GetNextForm()`.
- **T2 (`src/TESShared/TESFile.cpp:758-768`):** `GetNextForm()` advances `m_fileoffset` by `0` and seeks back to the identical `GRUP` header.
- **T3 (`src/TESShared/TESDataHandler.cpp:641-647`):** Loop spins forever at 100% single-core CPU.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Place a 60-byte `ZeroGrup.esp` (`TES4` + `GRUP` with `length = 0, groupType = 9`) in `Data/`, enable in `Plugins.txt`, and launch `Oblivion64.exe` under a 15s timeout.
- Confirm 100% single-core startup hang before main menu (and repeat with disabled `BadChunk.esp` containing `'XXXX'`=`0xFFFFFFFA` in `TES4`).

## Proposed Fix & Ripple Surface
- Guard `NextGroup` with `if (m_currentform.length < 0x14) { memset(&m_currentform, 0, sizeof(FORM)); return false; }`.
- Use `uint64_t` addition (or strict `newOffset <= oldOffset` / `newOffset >= limit` checks) in `TESFile::GetNextForm` and `TESFile::NextChunk`.
- Verify callers `ConstructObjectList`, `GetExtCellDataFromFileByEditorID` (`:4006`), `LoadTESInfo`, and `FindForm` terminate cleanly when `false` is returned.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-07` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
