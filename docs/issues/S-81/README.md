# S-81: `TESDataHandler::BuildFileList` Infinite Loop on Self-Referential or Cyclic `.esm` Masters

| Field | Value |
|---|---|
| **ID** | `S-81` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-006` (`MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#147, #148)_STILL_PRESENT` |
| **Status** | **PROMOTED -> [`G-179`](../G-179/README.md)** (confirmed startup hang in `vib_run_13849`, Build `#355`, unchecked disabled `W6S81SelfMaster.esm`, `frames_run=0`, `35.67 s` timeout; `OVERLAPS_OPEN_PR(#147, #148)_STILL_PRESENT`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESDataHandler::BuildFileList` (`src/TESShared/TESDataHandler.cpp:1028-1051`) topologically reorders all `.esm` files found in `Data/` by moving any master `pmaster` present in `pNode` (`pNode->IsInList(pmaster)`) to `pNode`'s head and holding `pNode` stationary whenever `bMoved == true`, with no self-master skip, visited set, or iteration bound.
- A single `.esm` listing itself in `MAST` or any cyclic `.esm` pair (`CycleA.esm` <-> `CycleB.esm`) sets `bMoved = true` on every pass and hangs `Oblivion64.exe` at 100% CPU.
- Because `BuildFileList` runs in `TES::TES` (`src/Oblivion/TES.cpp:4685`) on all files in `Data/` **before** `Plugins.txt` or `CompileFiles()` (`ApplyLoadOrder` in PR `#148`) runs, even **disabled** cyclic `.esm` files in `Data/` hang startup and bypass PR `#148`'s cycle detector.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/TES.cpp:4685`):** `TES::TES` calls `BuildFileList('Data\')` with disabled `CycleA.esm` <-> `CycleB.esm` in `Data/`.
- **T1 (`src/TESShared/TESDataHandler.cpp:1034-1046`):** At `pNode` (`CycleA.esm`), `IsInList(CycleB.esm)` is `true`; `CycleB.esm` is moved to `pNode` head and `bMoved = true` prevents advancing `pNode`.
- **T2 (`src/TESShared/TESDataHandler.cpp:1034-1050`):** Next pass sees `CycleB.esm` at `pNode`, moves `CycleA.esm` back to `pNode` head with `bMoved = true`, repeating infinitely.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Drop minimal `CycleA.esm` and `CycleB.esm` (or `SelfMaster.esm`) into `Data/`, leave them unchecked in `Plugins.txt`, and launch `Oblivion64.exe` with a 15s watchdog.
- Confirm deterministic 100% single-core startup hang prior to main menu.

## Proposed Fix & Ripple Surface
- Skip `pmaster == pfile` (`_stricmp` / pointer equality) and bound per-node promotions in `BuildFileList` (e.g., `uiMoves <= uiFileCount` or Kahn/DFS visited tracking matching PR `#148`'s `ApplyLoadOrder`), plus clean up `TESDataHandler.cpp:909` leaked `RemoveHead()` `TESFile*`.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-08` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
