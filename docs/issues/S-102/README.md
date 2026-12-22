# S-102: `TESObjectCELL::RunScripts(bIgnore3D=true)` Pre-Fetched `BSSimpleList` Node UAF on Startup & `LoadGame`

| Field | Value |
|---|---|
| **ID** | `S-102` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESObjectCELL::RunScripts(bool bIgnore3D, bool bIgnoreActors)` (`src/TESShared/TESObjectCELL.cpp:788-838`) pre-fetches `pList = pList->m_pkNext` at line 801 before executing `pref->RunScript()` at line 828 under same-thread-reentrant `CellRefLockEnter()`. When a script executes `MoveTo` (`TESScriptFunctions.cpp:2148, 11782`) or `Activate` (`:11637`), `TESScriptRunManager.cpp:570-571` sets `m_bStopObjectScriptExecution = true` (`bInvalidatesCellList == true`) so `pref->RunScript()` returns `true` (`bInvalidateCellList`). However, `TESDataHandler::RunAllPersistentRefScripts()` (`TESDataHandler.cpp:2849-2868`)—invoked on startup by `FixAllScriptIDs()` (`TESDataHandler.cpp:2740`) and on every save load by `TESSaveLoadGame::ReconstructAllObjects()` (`TESSaveLoadGame.cpp:5404`)—calls `pCell->RunScripts(true, true)`. Because `bIgnore3D == true`, line 828's `if ((pref->RunScript() && !bIgnore3D) || poldparent != pPlayer->GetParentCell())` ignores `bInvalidateCellList == true` and continues iterating `while (pList)` after `RemoveReference` -> `listReferences.Remove` (`ModifierList.cpp:864-871`) has already `delete`d `pList`, causing an immediate UAF at line 800.

## Chronological Witness (`T0..Tk`)
- **T0 (Fixture):** Interior cell `TestCellA` contains two persistent non-actor scripted refs (`refA1`, `refA2`; `head = First`, `head.m_pkNext = node1`) whose script runs `MoveTo TestCellBMarker` when `myArmUAF == 1`.
- **T1 (`TESSaveLoadGame.cpp:5403-5404`):** `LoadGame` zeros `pPlayer` parent cell and calls `pDataHandler->RunAllPersistentRefScripts()`.
- **T2 (`TESDataHandler.cpp:2855` -> `TESObjectCELL.cpp:800-801`):** `TestCellA->RunScripts(true, true)` reads `pref = First` and caches `pList = node1`.
- **T3 (`TESObjectCELL.cpp:828` -> `ModifierList.cpp:864-865`):** `First->RunScript()` executes `MoveTo TestCellBMarker`; `RemoveReference(First)` -> `RemoveHead()` copies `Second` into `head` and executes `delete node1` (`node1 == pList`).
- **T4 (`TESObjectCELL.cpp:828, 834, 800`):** `!bIgnore3D` is `false`, skipping `break`; next iteration dereferences freed `pList->m_item` (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags & Fixture:** `--guard-heap 1` + minimal `.esp` with `GLOBAL myArmUAF = 0`, `TestCellBMarker`, and two persistent `ACTI` refs in `TestCellA` running `if (myArmUAF == 1) -> MoveTo TestCellBMarker` in `GameMode` and `MenuMode`.
- **Repro Steps:** `coc TestingHall` -> `save baseline_ok` -> `load baseline_ok` (control) -> `set myArmUAF to 1` -> `save uaf_arm` -> `load uaf_arm`.
- **Confirming vs Falsifying Oracle:** Confirmed if `load baseline_ok` passes and `load uaf_arm` faults with `0xC0000005` in `TESObjectCELL::RunScripts`; falsified if `load uaf_arm` completes cleanly.

## Proposed Fix & Ripple Surface
- Do **not** simply drop `&& !bIgnore3D` from the `break` (which would skip remaining persistent ref scripts in the cell during startup/load); instead, snapshot cell `TESObjectREFR*`/FormIDs (or restart/resync the `listReferences` walk past already-visited refs when `pref->RunScript()` returns `true` under `bIgnore3D == true`), eliminating raw node retention across `RunScript()`.

- **Audit Unit / Packet:** `AU-1B-3` / `PKT-au1b3-04` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
