# S-90: `TESDataHandler::pBarterContainer` Raw `ExtraDataList*` Aliasing & Unscrubbed `ExtraOriginalReference` UAF / Double-Free

| Field | Value |
|---|---|
| **ID** | `S-90` |
| **Domain** | Game Issue (`viblivion`) / `UI / Menu / Input` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESDataHandler::CreateBarterContainer` (`src/TESShared/TESDataHandler.cpp:2927-2950`) populates `pBarterContainer` via `InventoryChanges::CreateCopyofList` (`src/TESShared/InventoryChanges.cpp:2472-2595`) and `TESObjectCELL::FillBarterContainer` (`TESObjectCELL.cpp:5233-5249`), aliasing live merchant `ExtraDataList*` pointers without cloning and storing raw `TESObjectREFR*` pointers in `ExtraOriginalReference`. Three lifetime hazards and one count bug result:
1. `ClearAllChangeItems()` (`InventoryChanges.cpp:4723-4766`) and `RemoveItemBarterContainer()` (`TESDataHandler.cpp:4295-4345`) only check `pref` and `pPlayer` before `delete pextra;`, freeing `ExtraDataList*` still owned by any 3rd container.
2. Neither `~TESObjectREFR`, `pcb`, nor `Revert`/`LoadGame` clears `pBarterContainer` or scrubs `ExtraOriginalReference`, leaving `pref->HasContainer()` (`4716`) to dereference freed `TESObjectREFR*`.
3. `TESDataHandler::~TESDataHandler()` (`TESDataHandler.cpp:730`) executes `delete pBarterContainer` -> `~InventoryChanges` -> `DeleteAllExtra()` (`556`), double-freeing aliased `ExtraDataList*` if non-empty at teardown.
4. `CreateCopyofList` (`2585`) calls `pNewExtra->SetCount(preturnitem->iNumber)` while `preturnitem->iNumber` is still `0` (assigned at `2589`).

## Chronological Witness (`T0..Tk`)
- **T0 (`TESDataHandler.cpp:2935`, `InventoryChanges.cpp:2515,2572`):** Opening barter aliases merchant `ExtraDataList* E0` into `pBarterContainer` with `ExtraOriginalReference(apRef)`.
- **T1 (Console / `MenuMode 1008` script while barter is open):** `<MerchantRef>.RemoveAllItems <ThirdContainerRef>` moves `E0` into `<ThirdContainerRef>` (or `coc` + `pcb` frees temporary `0xFFxxxxxx` `pref`).
- **T2 (`InventoryChanges.cpp:4716,4766`):** Closing barter runs `ClearAllChangeItems()`, which either dereferences freed `pref` (`4716`) or fails to find `E0` in `pref`/`pPlayer` and runs `delete E0` (`4766`).
- **T3 (`SaveGame` / container open):** Traversing `<ThirdContainerRef>`'s `InventoryChanges` dereferences freed `E0` (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, `coc ICMarketDistrictAFightingChance`, sell Rohssan (`0001C194`) a damaged weapon so she holds a non-default `ExtraDataList*`, close barter, and re-open Barter with Rohssan.
2. While Barter `ContainerMenu` is open, run console `0001C194.RemoveAllItems <ThirdContainerRefID>` to a nearby container.
3. Exit Barter `ContainerMenu` and run `save barter_alias_uaf`.
- **Confirming Oracle:** Immediate `0xC0000005` UAF in `ClearAllChangeItems` or `InventoryChanges::GetSaveSize`/`SaveGame`.
- **Falsifying Oracle:** Zero `--guard-heap 1` faults across menu close, container open, `save`/`load`, and mid-barter `qqq` across 10/10 runs.

## Proposed Fix & Ripple Surface
- Fix `CreateCopyofList:2585` to pass `pitem->iNumber`; scrub/clear `pBarterContainer` on reference destruction, cell eviction/`Revert`, and `~TESDataHandler` (calling `ClearAllChangeItems()` before `delete pBarterContainer`), and avoid freeing `pextra` in `ClearAllChangeItems` / `RemoveItemBarterContainer` when `pextra` is aliased or clone `ExtraDataList` copies cleanly for `pBarterContainer`.

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-07` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
