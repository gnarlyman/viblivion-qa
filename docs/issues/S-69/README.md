# S-69: `CleanUpExpiredData` Corrupts `0x800000` Oblivion-Plane Location Slot with Raw `FormID` and Underflows `UInt16 bufferHeader.iSize`

| Field | Value |
|---|---|
| **ID** | `S-69` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004`, `PB-003` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `TESSaveLoadGame::CleanUpExpiredData` (`src/TESShared/TESSaveLoadGame.cpp:7791, 7852-7890`), stripping `CHANGE_REFR_HAVOK_MOVE` (`0x8`) from an expired-cell buffered reference violates two invariants:
1. **100% Vanilla Oblivion-Gate Save/Purge Corruption:** Every Havok-moved non-created reference in an Oblivion plane has `CHANGE_REFR_OBLIVION_FLAG` (`0x800000`), so `iflags` is at least `0x800008` (`!= 8`), always entering the buffer-rewrite branch (`7856`). Line `7791` already decoded `ilocationID = GetNumericIDFromArray(ilocationID)` to a raw `FormID`, yet line `7878` writes `UInt32 uiRef = ilocationID;` directly into the 4-byte `0x800000` slot instead of `AddNumericIDToArray(ilocationID)` (contrary to `SaveInitialData:6674-6676`). When the Oblivion gate later closes, `PurgeSavedDataForLocation:8652-8654` treats that raw non-`0xFF` `FormID` as an index into `m_pNumericIDArray`, failing to purge the Oblivion record (or matching a wrong location).
2. **`UInt16` Underflow & Double-Wrap 65 KB Heap Overflow:** Line `7870` subtracts `bufferHeader.iSize -= uiSkip` (`0x1C` or `0x2C`) in `UInt16` without checking `bufferHeader.iSize >= uiSkip`. If `iSize == 0x18` with `0x800000` set, `iSize` underflows to `65532` (`ioldbufferSizeToCopy = 65532`), line `7873` (`+= 4`) wraps a second time to `0`, `CreateBuffer(4)` allocates 4 bytes, and line `7881` copies `65,532` bytes out of bounds.

## Chronological Witness (`T0..Tk`)
- `T0` (`TESSaveLoadGame.cpp:6667-6681`): Oblivion-plane ref with `0x800008` unloads into `m_pChanges` with `ReferenceData.iLocationID` stored as an `m_pNumericIDArray` index.
- `T1` (`TESSaveLoadGame.cpp:7791`): After cell expiry (`>72h`), `SaveGame` -> `CleanUpExpiredData` decodes `ilocationID` to a raw `FormID`.
- `T2` (`TESSaveLoadGame.cpp:7870-7881`): Unchecked `bufferHeader.iSize -= uiSkip` executes and `uiRef = ilocationID` writes the raw `FormID` into the `0x800000` slot.
- `T3` (`TESSaveLoadGame.cpp:8646-8654`): Closing the Oblivion gate calls `PurgeSavedDataForLocation`, which indexes `m_pNumericIDArray` with the raw `FormID` and leaves the corrupted change record unpurged.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, `coc OblivionRD001`, move any non-created physics object, `coc AnvilDockGate`, wait `>72` in-game hours, and `save pkt06_expired`; trigger Oblivion plane closure/reset and `save pkt06_postpurge`; verify raw `FormID` in `0x800000` slot and unpurged record via `savescan` / `ess_diff.py`.
2. Load a `.ess` fixture with `flags = 0x800008`, `iSize = 0x18` under `--guard-heap 1` and run `save` -> deterministic `0xC0000005` in `CleanUpExpiredData:7881`.

## Proposed Fix & Ripple Surface
Encode `UInt32 uiRef = AddNumericIDToArray(ilocationID);` (or preserve the pre-decoded index) at `TESSaveLoadGame.cpp:7878`, and guard `if (bufferHeader.iSize < uiSkip)` before `bufferHeader.iSize -= uiSkip` at line `7870` (widening arithmetic to `UInt32` to prevent `+= 4` wraparound).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-06` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
