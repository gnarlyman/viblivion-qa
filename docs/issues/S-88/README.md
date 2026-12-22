# S-88: `InventoryChanges::RunScripts` Freed `ItemChange*` & List-Node UAF on Equal-Count `AddItem`+`RemoveItem` Script Swap

| Field | Value |
|---|---|
| **ID** | `S-88` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`InventoryChanges::RunScripts()` (`src/TESShared/InventoryChanges.cpp:2344-2399`) walks `pListofChanges` (`pInvList`) and `pitem->pExtraObjectList` (`pkFirst`) while running synchronous item scripts via `script->Run(pTempRef, pextra->GetScriptLocals(), pOwner, 0)` (`2376`), relying solely on list-length equality (`itempnumber == inumber` at `2380,2389` and `newExtraCount != oldExtraCount` at `2385`) to detect container mutations. Whenever a scripted item adds a new item (`AddItem`) and removes itself (`RemoveItem` / `RemoveMe`, freeing `pitem` and its `BSSimpleList` node at `6820-6822`) in the same `script->Run`, `pListofChanges->ItemsInList()` remains unchanged (`N + 1 - 1 == N`), causing line `2381` (`pitem->pExtraObjectList->ItemsInList()`) to immediately dereference freed `ItemChange* pitem` and line `2358` to read `m_pkNext` from the freed list node. Additionally, static `InventoryChanges::pTempRef` (`InventoryChanges.h:544`) has no re-entrancy guard.

## Chronological Witness (`T0..Tk`)
- **T0 (`InventoryChanges.cpp:2350`):** Player holds `1` scripted token `ItemA` (`iBase == 0, iNumber == 1`, `itempnumber = N`).
- **T1 (`InventoryChanges.cpp:2376`):** `RunScripts` calls `script->Run` on `pitem` (`ItemA`).
- **T2 (`InventoryChanges.cpp:6820-6822`):** Script runs `player.AddItem ItemB 1` (`N + 1`) and `player.RemoveItem ItemA 1` (`delete pitem`, unlinking/freeing `pInvList` node; length returns to `N`).
- **T3 (`InventoryChanges.cpp:2380-2381,2358`):** `itempnumber == inumber` (`N == N`) holds; line `2381` reads `pitem->pExtraObjectList` from freed memory (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` with scripted token `Au1b1SwapA` whose `GameMode` block runs `player.AddItem Au1b1SwapB 1` and `player.RemoveItem Au1b1SwapA 1`.
- **Steps:** `player.additem <Au1b1SwapAID> 1` and unpause one frame.
- **Oracle:** Deterministic `0xC0000005` page-heap read AV at `InventoryChanges::RunScripts` (`2381` or `2358`) vs clean token swap.

## Proposed Fix & Ripple Surface
- Track an explicit mutation generation counter on `InventoryChanges` (incremented on any `pListofChanges` / `pExtraObjectList` insert/remove) or snapshot `(TESBoundObject*, ExtraDataList*)` worklists and re-validate live membership before touching `pitem`/`pInvList`/`pkFirst` after `script->Run`, and use a stack-scoped/depth-guarded temporary `TESObjectREFR` instead of unguarded static `pTempRef` across `TESObjectREFR.cpp:1282` and `TESDataHandler.cpp:2942`.

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-05` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
