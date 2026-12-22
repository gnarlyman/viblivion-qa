# S-184: `UInt16` overflow in `ProcessLists::GetSaveSize` causes ~64 KB heap buffer overflow in `ProcessLists::SaveGame`

| Field | Value |
|---|---|
| **ID** | `S-184` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ProcessLists::GetSaveSize()` (`src/Oblivion/AI/ProcessLists.cpp:1254-1268`) accumulates the serialized byte size of `GlobalCrimeListArray[0..5]` in a `UInt16` and returns `UInt16` to `SAVE_GLOBAL_SECTION` (`src/TESShared/TESSaveLoadGame.cpp:7201-7214, 7267`). Once accumulated crimes exceed `65,535` bytes (`16` header bytes + `39 + 4*witnesses` bytes per `Crime`), `isize` wraps modulo `65,536`, `CreateBuffer(isize)` allocates an undersized fixed slab, and `ProcessLists::SaveGame()` (`src/Oblivion/AI/ProcessLists.cpp:1632-1654`) writes the full un-clamped payload past the end of the heap buffer (or skips `SaveGame()` completely if `isize` wraps to `0`).

Additionally, `ProcessLists::SaveTempEffectsList()` (`src/Oblivion/AI/ProcessLists.cpp:2487-2515`) truncates its serialized count header `*pcount` to `UInt16` despite `GetTempEffectsListSaveSize()` (`:2460`) and `TESSaveLoadGame::SaveFinalData` (`src/TESShared/TESSaveLoadGame.cpp:5106-5126`) sizing and writing a `UInt32` buffer.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/ProcessLists.cpp:2631`):** `GlobalCrimeListArray[0..5]` accumulates `> 65,535` serialized bytes of `Crime*` records (e.g., `275` crimes witnessed by `50` NPCs = `65,741` bytes).
- **T1 (`src/Oblivion/AI/ProcessLists.cpp:1254-1268`):** `ProcessLists::GetSaveSize()` wraps `65,741` modulo `65,536` to `205` bytes.
- **T2 (`src/TESShared/TESSaveLoadGame.cpp:7209,7267`):** `SAVE_GLOBAL_SECTION` writes `205` as the section size and allocates `CreateBuffer(205)`.
- **T3 (`src/Oblivion/AI/ProcessLists.cpp:1632-1654`):** `ProcessLists::SaveGame()` writes `65,741` bytes into the `205`-byte heap slab (`0xC0000005` write AV under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a minimal `.esp` / `@repro` crime-accumulation loop generating `> 65,535` bytes of witnessed `Crime` records in `GlobalCrimeListArray`.
2. Run `save s_processlists_savesize_overflow`.
3. **Oracle:** Deterministic `0xC0000005` heap buffer overflow write AV inside `TESSaveLoadGame::SaveGameData` during `ProcessLists::SaveGame`.

## Proposed Fix & Ripple Surface
- Accumulate `ProcessLists::GetSaveSize()` in `UInt32`/`size_t` and clamp serialized crimes in `GetSaveSize()` / `SaveGame()` (and temp effects in `GetTempEffectsListSaveSize()` / `SaveTempEffectsList()`) so written bytes and `UInt16` counts match the `.ess` 16-bit section/count framing without overflowing `CreateBuffer(isize)`.
- Check `AlarmPackage::GetSaveSize` (`src/Oblivion/AI/AlarmPackage.cpp:520-529`) and remaining `SAVE_GLOBAL_SECTION` callers (`TESSaveLoadGame.cpp:7201`).

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c5pl-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
