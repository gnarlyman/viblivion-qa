# S-95: Heap OOB Read & `AdvanceBuffer` Unsigned Underflow in `TESObjectREFR::LoadHavokData`

| Field | Value |
|---|---|
| **ID** | `S-95` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESObjectREFR::LoadGame` (`src/TESShared/TESObjectREFR.cpp:5367-5377`) queues any non-zero `UInt16 isize` into `TESSaveLoadGame::QueueHavokDataLoad` (`src/TESShared/TESSaveLoadGame.cpp:4252-4265`), which allocates `usSize + 2` bytes on `g_formHeap`. Neither `TESObjectREFR::LoadHavokData` (`7389-7429`) nor `LoadHavokDataPreVersion81` (`7703-7741`) validates `aiSaveSize` against the 3-byte (or 2-byte) header or the per-bone transform payload (`28–53` bytes/bone):
1. When `aiSaveSize < 3` (e.g. `1` or `2` from a truncated save or `UInt16` wrap past 64 KB), `LoadHavokData` reads 3 header bytes past the `usSize + 2` heap allocation and executes `pSaveLoadGame->AdvanceBuffer(aiSaveSize - 3)` (`7425`), wrapping negative `int` to `0xFFFFFFFE..0xFFFFFFFF` (`+4 GB`).
2. When `aiSaveSize >= 3` but smaller than `3 + sboneCount * boneEntryBytes` while `sboneCount == scurrentBoneCount`, `LoadHavokData` reads `28–53+` bytes per bone directly past the heap slab -> deterministic `0xC0000005` under `--guard-heap 1`.

## Chronological Witness (`T0..Tk`)
- **T0 (`TESObjectREFR.cpp:5370-5373`):** `LoadGame` reads `isize = 1` (or `isize = 3` with truncated bone payload) and calls `QueueHavokDataLoad(this, isize)`.
- **T1 (`TESSaveLoadGame.cpp:4260`):** `QueueHavokDataLoad` allocates `usSize + 2` bytes (`3` or `5` bytes) on `g_formHeap`.
- **T2 (`TESSaveLoadGame.cpp:4761-4763`):** `TESSaveLoadGame::LoadHavokData` reads `usSize` and calls `pref->LoadHavokData(usSize)`.
- **T3 (`TESObjectREFR.cpp:7403-7404, 7425`):** `LoadHavokData` over-reads `sboneCount` past the `3`-byte slab (and wraps `AdvanceBuffer(aiSaveSize - 3)` to `0xFFFFFFFE`), or for `isize = 3` with matching `sboneCount >= 1` over-reads `28–53+` bone bytes across the guard page -> `0xC0000005`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags & Fixture:** `Oblivion64.exe --guard-heap 1` + boundary `.ess` save fixture patching one `CHANGE_REFR_HAVOK_MOVE` sub-block to `isize = 3` (header intact, `sboneCount == scurrentBoneCount >= 1`, 0 bone bytes) and `isize = 1`.
- **Steps:** Load the boundary `.ess` fixture in `Oblivion64.exe --guard-heap 1`.
- **Oracle:** Confirm `0xC0000005` page-heap OOB read inside `TESObjectREFR::LoadHavokData` / `LoadHavokDataForCollisionObject`; falsified if short `aiSaveSize` blocks are rejected cleanly.

## Proposed Fix & Ripple Surface
Validate `aiSaveSize >= 3` at the top of `TESObjectREFR::LoadHavokData` (`>= 2` / `>= 1` in `LoadHavokDataPreVersion81`, advancing by `aiSaveSize` and returning early when short or `!pNode`), and track remaining byte budget across every per-bone read in `LoadHavokDataForCollisionObject` / `LoadHavokDataForCollisionObjectPreVersion81` so truncated records abort cleanly and consume exact `aiSaveSize` bytes.

- **Audit Unit / Packet:** `AU-1B-2` / `PKT-au1b2-02` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
