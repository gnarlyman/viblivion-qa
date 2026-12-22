# S-85: `ItemChange::GetSaveSize` & `InventoryChanges::GetSaveSize` `UInt16` Wrap Heap Overflow + `SaveGame` `UInt16 icount` Desync (Companion to `S-1`)

| Field | Value |
|---|---|
| **ID** | `S-85` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ItemChange::GetSaveSize()` (`src/TESShared/InventoryChanges.cpp:3027-3037`) and `InventoryChanges::GetSaveSize()` (`3736-3752`) accumulate and return byte counts in `UInt16`, wrapping modulo `65,536` whenever a single item stack's `pExtraObjectList` or a container's `pListofChanges` reaches `>= 65,536` bytes—even when every individual `ExtraDataList::GetSaveSize()` (`S-1`) is `< 200` bytes. `TESObjectREFR::GetSaveSize` (`TESObjectREFR.cpp:4585`) passes the wrapped size to `TESSaveLoadGame::CreateBuffer(isize)`, and `InventoryChanges::SaveGame()` (`2788-2804`) writes the full `>= 65,536`-byte payload past the heap slab. Separately, `InventoryChanges::SaveGame()` (`2790-2808`) writes all `pListofChanges` items while storing `*pcount = (UInt16)icount`, desynchronizing `LoadGame()` (`2818`) if `>= 65,536` `ItemChange` entries exist.

## Chronological Witness (`T0..Tk`)
- **T0 (`InventoryChanges.cpp:3033`):** Single `ItemChange` holds ~450 unmerged scripted `ExtraDataList*` nodes (`> 65,535` bytes total; `< 200` bytes each).
- **T1 (`InventoryChanges.cpp:3027,3736`):** `ItemChange::GetSaveSize()` and `InventoryChanges::GetSaveSize()` wrap `UInt16 isize` modulo `65,536`.
- **T2 (`TESObjectREFR.cpp:4585,4607` -> `InventoryChanges.cpp:2799`):** `CreateBuffer` allocates the wrapped size; `ItemChange::SaveGame()` overflows the heap slab.
- **T3 (`InventoryChanges.cpp:2808,2818`):** At `>= 65,536` `ItemChange` entries, `*pcount = (UInt16)icount` wraps while all entries are written, breaking `LoadGame()` framing.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` with one scripted misc item holding 20 `double` locals.
- **Steps:** `player.additem <ScriptedItemID> 450` then `save repro_au1b1_02`.
- **Oracle:** Immediate `0xC0000005` heap OOB write AV in `SaveGameData` during `save` vs clean save/load round-trip.

## Proposed Fix & Ripple Surface
- Must be fixed atomically with `S-1`: widen `ItemChange::GetSaveSize()` and `InventoryChanges::GetSaveSize()` to `UInt32` alongside `ExtraDataList::GetSaveSize`, `TESObjectREFR::GetSaveSize`, and `TESSaveLoadGame::CreateBuffer`, and cap `InventoryChanges::SaveGame` iteration at `0xFFFF` entries so `*pcount` always equals the number of serialized `ItemChange` records.

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-02` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Cross-Reference:** Companion issue to [`S-1`](../S-1/README.md) (`ExtraDataList::GetSaveSize` `UInt16` wraparound); must be fixed atomically with `S-1`.
