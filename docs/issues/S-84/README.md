# S-84: `InventoryChanges::InitScripts` `SInt32`-to-`UInt32` `tmpcount` Underflow Spin

| Field | Value |
|---|---|
| **ID** | `S-84` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `COVERED_BY_OPEN_PR(#155)` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `InventoryChanges::InitScripts()` (`src/TESShared/InventoryChanges.cpp:1357-1465`), both Pass 1 (`1357-1389`, base `TESContainer` items) and Pass 2 (`1428-1453`, `pListofChanges` items) initialize signed `SInt32 tmpcount` to `abs(pcont->i_count)` / `abs(pchange->iNumber)`, decrement `tmpcount--` unconditionally for every unscripted `ExtraDataList*` in `pchange->pExtraObjectList` (`1386`, `1450`), and then loop via `for (UInt32 i = tmpcount; i; i--)` (`1389`, `1453`). Whenever `pchange->pExtraObjectList` holds more unscripted `ExtraDataList*` stacks than `tmpcount` (e.g., a container with `1` base item plus `>= 2` modified stacks loaded with a plugin adding an Object script to that item), `tmpcount` goes negative and wraps `UInt32 i` to `~4.29e9`, hanging/OOMing the process.

## Chronological Witness (`T0..Tk`)
- **T0 (`InventoryChanges.cpp:1357,1428`):** Container holds base count `1` of an item and `2` unscripted modified `ExtraDataList*` nodes (`ExtraHealth`/`ExtraOwnership`), loaded with a plugin attaching `pScript` to the base form.
- **T1 (`InventoryChanges.cpp:2832,1361`):** `LoadGame` -> `CleanUpBadData` -> `InitScripts()` enters `if (!pchange || !pchange->GetScript())` with `tmpcount = 1`.
- **T2 (`InventoryChanges.cpp:1371-1387`):** Existing-extras loop attaches `pScript` to both nodes and runs `tmpcount--` twice (`1 -> -1`).
- **T3 (`InventoryChanges.cpp:1389,1453`):** `for (UInt32 i = tmpcount; i; i--)` initializes `i = 0xFFFFFFFF`, spinning `4.29e9` allocations and `pScript->Run` calls.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` attaching a no-op Object script to a vanilla weapon (`0001C603`), capped with a 30s timeout.
- **Steps:** Save a container having `1` base copy and `2` distinct damaged copies of `0001C603` without the `.esp`; enable the `.esp` and load the save in `Oblivion64.exe`.
- **Oracle:** Process hangs/OOMs inside `InventoryChanges::InitScripts` (`1389`/`1453`) vs clean load in `< 10s`.

## Proposed Fix & Ripple Surface
- Guard loop bounds with signed `for (SInt32 i = tmpcount; i > 0; i--)` (and bounded count clamping as in open PR `#155`) in both Pass 1 (`1389`) and Pass 2 (`1453`), matching `CleanUpBadData` (`729,751`).

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-01` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
