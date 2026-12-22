# S-1: UInt16 GetSaveSize wraparound causes undersized CreateBuffer heap overflow in SaveGame

| Field | Value |
| --- | --- |
| **ID** | `S-1` |
| **Domain** | Game Issue (`viblivion`) / Save / Buffer Arithmetic (Vanilla defect) |
| **Rule / Severity** | `PB-004` / **`CRITICAL`** |
| **Audit Unit / Packet** | `AU-1C-1b` / `PKT-extradata-03` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`NONE`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/TESShared/ExtraDataList.cpp:485-491,675-717; src/TESShared/TESObjectREFR.cpp:4580-4599; src/TESShared/TESSaveLoadGame.cpp:1018-1035`
- ExtraDataList::GetSaveSize, TESObjectREFR::GetSaveSize, and TESSaveLoadGame.cpp:1018 accumulate change-record byte counts in UInt16 isize. When serialized state N >= 65,536 B, CreateBuffer(N % 65536) under-allocates (or writes a 0-byte record dropping state if N % 65536 == 0) while pform->SaveGame writes all N bytes past the heap block.

## Chronological Witness (`T0..Tk`)

- T0: Container/Actor/Player accumulates N >= 65,536 B of InventoryChanges + ExtraDataList state (e.g. ~5,000 damaged items or ~500 unstacked scripted items with locals, or large EXTRA_SAVEDMOVEMENTDATA).
- T1: TESSaveLoadGame.cpp:1018-1019 wraps UInt16 isize = N % 65536 (e.g. 65,600 -> 64) and writes length 64.
- T2: CreateBuffer(64) allocates 64 B; pform->SaveGame writes 65,600 B sequentially -> heap buffer overflow (0xC0000005 under --guard-heap 1).

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Launch Oblivion64.exe --guard-heap 1; populate one chest/player with >= 65,536 B of unstacked modified/scripted items (or minimal .esp fixture) and run `save` -> immediate write AV past CreateBuffer.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Compute GetSaveSize and CreateBuffer sizes in UInt32/size_t across TESForm/TESObjectREFR/InventoryChanges/ExtraDataList/TESSaveLoadGame; reject or extend records > 0xFFFF without overflowing heap.
- `HORIZONTAL_SIBLING` `src/TESShared/InventoryChanges.cpp:3748` — InventoryChanges::GetSaveSize shares UInt16 ceiling.
- `SINK_CALLSITE_SIBLING` `src/TESShared/TESSaveLoadGame.cpp:5873` — Secondary UInt16 GetSaveSize allocation site.
